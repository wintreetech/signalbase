from sqlalchemy import select

from app.analytics.scoring import detect
from app.crawlers.urls import UnsafeURL, normalize_website, site_host
from app.integrations.dataforseo import normalize, objects, result_items
from app.models import Brand, BrandAlias, Citation, Competitor, Entity, Project, Recommendation, Response
from app.services.research import brand_in_text, save_suggestions
from app.utils.records import timestamp
from hashlib import sha256

INTENTS = {"informational", "commercial", "transactional", "comparison", "recommendation",
           "problem-solving", "local-discovery", "brand-specific"}


def recommendation(db, project_id, origin, data):
    key = sha256(f"{origin}|{data['title']}|{data.get('page')}|{data.get('prompt')}|{data.get('platform')}".encode()).hexdigest()
    row = db.scalar(select(Recommendation).where(Recommendation.project_id == project_id, Recommendation.fingerprint == key))
    if row:
        row.data = data
    else:
        db.add(Recommendation(project_id=project_id, origin=origin, fingerprint=key, data=data))


def save_response(db, job, usage, line, result, error=None):
    normalized = normalize(result, line["method"]) if result else {}
    model = normalized.get("model") or line.get("model")
    answer = normalized.get("answer", "")
    response = Response(project_id=job.project_id, job_id=job.id, usage_id=usage.id, prompt_id=line["prompt_id"],
                        platform=line["platform"], method=line["method"], provider=line["provider"],
                        model=model[:120] if isinstance(model, str) else None, country=line["country"],
                        language=line["language"], web_search=normalized.get("web_search") if
                        normalized.get("web_search") is not None else line["web_search"], prompt_text=line["text"],
                        topic_name=line["topic"], status="complete" if answer else "failed", answer=answer,
                        citation_status=normalized.get("citation_status", "unavailable"),
                        provider_time=str(normalized["provider_time"])[:80] if normalized.get("provider_time") else None,
                        error=error if error else (None if answer else "The provider returned no usable answer."))
    db.add(response)
    if not answer:
        return response
    db.flush()
    usage.input_tokens = normalized.get("input_tokens") if isinstance(normalized.get("input_tokens"), int) else None
    usage.output_tokens = normalized.get("output_tokens") if isinstance(normalized.get("output_tokens"), int) else None
    brand = db.scalar(select(Brand).where(Brand.project_id == job.project_id))
    aliases = list(db.scalars(select(BrandAlias.name).where(BrandAlias.brand_id == brand.id)))
    main = detect(answer, brand.id, brand.name, brand.domain, aliases, "brand")
    competitors = list(db.scalars(select(Competitor).where(Competitor.project_id == job.project_id,
                                                          Competitor.approved.is_(True))))
    matches = [detect(answer, item.id, item.name, item.domain, item.aliases, "competitor") for item in competitors]
    for entity in [main, *filter(None, matches)]:
        if entity:
            db.add(Entity(response_id=response.id, **entity))
    db.add_all([Citation(response_id=response.id, **cite) for cite in normalized["citations"]])
    if not main:
        for match in filter(None, matches):
            recommendation(db, job.project_id, "observed_gap", {
                "title": f"Review the recommendation gap with {match['name']}", "category": "Competitor gap",
                "description": "A tracked competitor appeared in a sampled answer where the tracked brand was absent.",
                "evidence": match["evidence"], "response_id": response.id, "platform": line["platform"],
                "prompt": line["text"], "priority": "medium", "difficulty": "medium",
                "suggestion": "Compare your published product details with the criteria described in this answer.",
                "benefit": "Cover customer questions using verifiable product information.", "hypothesis": True})
    return response


def save_enrichment(db, job, usage, line, raw):
    parsed = raw.get("parsed", {})
    brand = db.scalar(select(Brand).where(Brand.project_id == job.project_id))
    aliases = list(db.scalars(select(BrandAlias.name).where(BrandAlias.brand_id == brand.id)))
    if line["purpose"] == "research":
        suggestions = [(item["text"], item["intent"] if item["intent"] in INTENTS else "informational",
                        bool(item["branded"] or brand_in_text(item["text"], [brand.name, *aliases])))
                       for item in objects(parsed.get("prompts"))[:20] if isinstance(item.get("text"), str)
                       and isinstance(item.get("intent"), str) and "branded" in item]
        db.scalar(select(Project.id).where(Project.id == job.project_id).with_for_update())
        prompts = save_suggestions(db, job.project_id, suggestions)
        known = {row.name.casefold() for row in db.scalars(select(Competitor).where(Competitor.project_id == job.project_id))}
        for item in objects(parsed.get("competitors"))[:10]:
            if not isinstance(item.get("name"), str) or not isinstance(item.get("domain"), str):
                continue
            name = item["name"].strip()[:120]
            if not name or name.casefold() in known or name.casefold() == brand.name.casefold():
                continue
            try:
                domain = site_host(normalize_website(item["domain"]))
            except UnsafeURL:
                continue
            if domain == brand.domain:
                continue
            db.add(Competitor(project_id=job.project_id, name=name, domain=domain, approved=False))
            known.add(name.casefold())
    else:
        prompts = []
    if line["purpose"] == "recommendations":
        for item in objects(parsed.get("findings"))[:15]:
            excerpt = item.get("evidence", "")
            if not isinstance(excerpt, str) or len(excerpt.strip()) < 12:
                continue
            page = next((page for page in line["payload"]["website_evidence"] if excerpt in page["text"]), None)
            answer = next((answer for answer in line["payload"]["answer_evidence"] if excerpt in answer["answer"]), None)
            if page or answer:
                recommendation(db, job.project_id, "ai_suggestion", {
                    "title": str(item.get("title", ""))[:150], "description": "AI-assisted suggestion with a source excerpt.",
                    "evidence": excerpt[:1000], "suggestion": str(item.get("suggestion", ""))[:1200],
                    "page": page["url"] if page else None, "response_id": answer["id"] if answer else None,
                    "category": "Content improvement", "priority": "medium", "hypothesis": True})
    updated = 0
    if line["purpose"] == "sentiment":
        expected = {answer["id"]: answer for answer in line["payload"]["answer_evidence"]}
        for item in objects(parsed.get("sentiments"))[:30]:
            source = expected.get(item.get("response_id")) if isinstance(item.get("response_id"), str) else None
            label, quote, name = item.get("classification"), item.get("evidence"), item.get("entity")
            if not source or not isinstance(name, str) or name not in source["entities"] or not isinstance(quote, str):
                continue
            if label not in ("positive", "neutral", "negative", "mixed", "insufficient context") or len(quote.strip()) < 8:
                continue
            if quote not in source["answer"] or name.casefold() not in quote.casefold():
                continue
            entity = db.scalar(select(Entity).join(Response, Response.id == Entity.response_id).where(
                Response.project_id == job.project_id, Response.id == source["id"], Entity.name == name).limit(1))
            if entity:
                entity.sentiment = label
                entity.evidence = quote[:1500]
                updated += 1
    usage.input_tokens = raw.get("usage", {}).get("input_tokens")
    usage.output_tokens = raw.get("usage", {}).get("output_tokens")
    return {"classification": str(parsed.get("classification", ""))[:1500], "summary": str(parsed.get("summary", ""))[:4000],
            "prompt_count": len(prompts), "sentiment_updates": updated, "purpose": line["purpose"]}


def discovery_data(kind, raw):
    items = objects((result_items(raw) or [{}])[0].get("items"))
    if kind == "keywords":
        return {"source": "DataForSEO AI Keyword Data", "estimated": True, "items": [
            {key: item.get(key) for key in ("keyword", "ai_search_volume", "ai_monthly_searches")} for item in items[:50]]}
    return {"source": "DataForSEO LLM Mentions US English dataset", "estimated": True, "items": [
        {key: item.get(key) for key in ("question", "answer", "sources", "ai_search_volume")} for item in items[:10]]}
