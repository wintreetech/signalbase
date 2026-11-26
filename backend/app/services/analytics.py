from collections import defaultdict
from datetime import date, datetime, time, timedelta

from fastapi import HTTPException
from sqlalchemy import select

from app.analytics.scoring import UNRANKED, VERSION, group, owned, rates
from app.models import Brand, Citation, Competitor, Entity, Prompt, Response, Usage
from app.utils.records import serialize, timestamp

RESPONSE_FIELDS = ("id", "job_id", "prompt_id", "platform", "method", "provider", "model", "country", "language",
                   "web_search", "prompt_text", "topic_name", "status", "answer", "citation_status",
                   "provider_time", "scoring_version", "error", "created_at")
ENTITY_FIELDS = ("id", "entity_key", "name", "domain", "kind", "evidence", "position", "recommended", "compared",
                 "mentions", "sentiment")


def date_range(start, end):
    try:
        begin = date.fromisoformat(start) if start else None
        finish = date.fromisoformat(end) if end else None
        if begin and finish and begin > finish:
            raise ValueError
        return datetime.combine(begin, time.min) if begin else None, (
            datetime.combine(finish + timedelta(days=1), time.min) if finish else None)
    except (ValueError, OverflowError):
        raise HTTPException(422, "Use an ordered date range in YYYY-MM-DD format.") from None


def response_query(project_id, method=None, platform=None, start=None, end=None, country=None, language=None):
    begin, finish = date_range(start, end)
    statement = select(Response).where(Response.project_id == project_id)
    for column, value in [(Response.method, method), (Response.platform, platform), (Response.country, country),
                          (Response.language, language)]:
        if value:
            statement = statement.where(column == value)
    if begin:
        statement = statement.where(Response.created_at >= begin)
    if finish:
        statement = statement.where(Response.created_at < finish)
    return statement


def response_rows(db, rows):
    ids = [row.id for row in rows]
    mentions, citations = defaultdict(dict), defaultdict(list)
    for start in range(0, len(ids), 500):
        chunk = ids[start:start + 500]
        for item in db.scalars(select(Entity).where(Entity.response_id.in_(chunk))):
            mentions[item.response_id][item.entity_key] = serialize(item, *ENTITY_FIELDS)
        for item in db.scalars(select(Citation).where(Citation.response_id.in_(chunk))):
            citations[item.response_id].append(serialize(item, "url", "domain", "title", "kind"))
    return [{**serialize(row, *RESPONSE_FIELDS), "entities": mentions[row.id], "citations": citations[row.id]} for row in rows]


def response_detail(db, response, include_metadata=False):
    data = response_rows(db, [response])[0]
    if include_metadata:
        usage = db.get(Usage, response.usage_id)
        data["collection"] = serialize(usage, "endpoint", "task_id", "input_tokens", "output_tokens", "request_at")
    return data


def sources(rows, brand, competitors):
    domains, pages = {}, {}
    for row in reversed(rows):
        if row["status"] != "complete":
            continue
        for cite in row["citations"]:
            domain = cite["domain"]
            category = ("brand-owned" if owned(domain, brand.domain) else "competitor-owned" if
                        any(owned(domain, item.domain) for item in competitors) else "third-party")
            details = {"domain": domain, "category": category, "kind": cite["kind"], "count": 0,
                       "first_seen": row["created_at"], "last_seen": row["created_at"], "platforms": [], "response_id": row["id"]}
            item = pages.setdefault((cite["url"], cite["kind"]), {**details, "url": cite["url"], "title": cite["title"]})
            source = domains.setdefault((domain, cite["kind"]), details)
            for entry in (item, source):
                entry["count"] += 1
                entry["last_seen"] = row["created_at"]
                entry["response_id"] = row["id"]
                entry["platforms"] = list(dict.fromkeys([*entry["platforms"], row["platform"]]))
    return (sorted(domains.values(), key=lambda item: -item["count"]),
            sorted(pages.values(), key=lambda item: -item["count"]))


def analytics(db, project, method, platform=None, start=None, end=None, country=None, language=None,
              topic=None, prompt_id=None, tag=None):
    brand = db.scalar(select(Brand).where(Brand.project_id == project.id))
    competitors = list(db.scalars(select(Competitor).where(Competitor.project_id == project.id, Competitor.approved.is_(True))))
    query = response_query(project.id, method, platform, start, end, country, language)
    if topic:
        query = query.where(Response.topic_name == topic)
    if prompt_id:
        query = query.where(Response.prompt_id == prompt_id)
    if tag:
        tagged = [row.id for row in db.scalars(select(Prompt).where(Prompt.project_id == project.id))
                  if any(value.casefold() == tag.casefold() for value in row.tags)]
        query = query.where(Response.prompt_id.in_(tagged))
    responses = list(db.scalars(query.order_by(Response.created_at.desc()).limit(5001)))
    truncated = len(responses) > 5000
    rows = response_rows(db, responses[:5000])
    selected = {brand.id, *(item.id for item in competitors)}
    for row in rows:
        row["entities"] = {key: value for key, value in row["entities"].items() if key in selected}
    domains, pages = sources(rows, brand, competitors)
    by_day = group(rows, lambda row: row["created_at"][:10])

    def cohort_key(row):
        return (row["prompt_id"], row["prompt_text"], row["platform"], row["model"], row["country"],
                row["language"], row["web_search"])

    valid_cohorts = [{cohort_key(row) for row in data if row["status"] == "complete"} for data in by_day.values()]
    shared = set.intersection(*valid_cohorts) if valid_cohorts else set()
    matched = {day: [row for row in data if cohort_key(row) in shared] for day, data in by_day.items()}
    trend = []
    for day, data in sorted(by_day.items()):
        trend.append({"date": day, **rates(matched[day], brand.id, brand.domain),
                      "sampled_responses": len(data), "citation_count": sum(sum(c["kind"] == "provider" for c in row["citations"]) for row in data)})
    gaps = []
    wins = []
    for row in rows:
        if row["status"] != "complete":
            continue
        tracked = row["entities"].get(brand.id)
        other = [item for item in row["entities"].values() if item["kind"] == "competitor"]
        if other and not tracked:
            gaps.append({"prompt": row["prompt_text"], "platform": row["platform"], "response_id": row["id"],
                         "competitors": [item["name"] for item in other]})
        if tracked and tracked["position"] is not None:
            below = [item["name"] for item in other if item["position"] and tracked["position"] < item["position"]]
            if below:
                wins.append({"prompt": row["prompt_text"], "platform": row["platform"], "response_id": row["id"],
                             "competitors": below})
    return {"method": method, "provider": "DataForSEO", "scoring_version": VERSION, "unranked_weight": UNRANKED,
            "start": start, "end": end, "platform": platform, "country": country, "language": language,
            "brand": brand.name, "last_updated": rows[0]["created_at"] if rows else None, "truncated": truncated,
            "metrics": rates(rows, brand.id, brand.domain), "trend": trend, "cohort_size": len(shared),
            "visibility_change": round(trend[-1]["score"] - trend[0]["score"], 2) if len(trend) > 1 and shared else None,
            "platforms": [{"name": key, **rates(data, brand.id, brand.domain)}
                          for key, data in group(rows, lambda row: row["platform"]).items()],
            "prompts": [{"id": key[0], "name": key[1], **rates(data, brand.id, brand.domain)}
                        for key, data in group(rows, lambda row: (row["prompt_id"], row["prompt_text"])).items()][:100],
            "topics": [{"name": key, **rates(data, brand.id, brand.domain)}
                       for key, data in group(rows, lambda row: row["topic_name"] or "Unassigned").items()],
            "competitors": [{"id": item.id, "name": item.name, "domain": item.domain,
                             **rates(rows, item.id, item.domain),
                             "trend": [{"date": day, **rates(data, item.id, item.domain)} for day, data in sorted(matched.items())]}
                            for item in competitors],
            "domains": domains[:100], "cited_pages": pages[:100], "gaps": gaps[:30], "wins": wins[:30],
            "recent": [{key: row[key] for key in ("id", "platform", "method", "model", "prompt_text", "created_at", "status")}
                       for row in rows[:10]]}
