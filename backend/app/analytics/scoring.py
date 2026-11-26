import re
from collections import defaultdict

VERSION = "v1"
UNRANKED = 0.5
NUMBERED = re.compile(r"^[ \t]*(\d{1,2})[.)][ \t]+", re.M)
RECOMMENDED = re.compile(r"\b(recommend(?:ed|ation)?|best (?:choice|option|for)|top (?:choice|pick)|good fit|would choose)\b", re.I)
POSITIVE = re.compile(r"\b(excellent|reliable|affordable|intuitive|effective|strong|recommended|trusted|easy to use)\b", re.I)
NEGATIVE = re.compile(r"\b(expensive|unreliable|poor|difficult|limited|unavailable|weak|slow|complaints?)\b", re.I)
COMPARED = re.compile(r"\b(versus|compared (?:with|to)|unlike|alternative(?:s)? to|vs\.?)\b", re.I)


def owned(domain, target):
    return bool(target and (domain == target or domain.endswith("." + target)))


def detect(answer, key, name, domain, aliases, kind):
    names = sorted({value.strip() for value in [name, domain, *aliases] if len(value.strip()) > 1}, key=len, reverse=True)
    if not names:
        return None
    pattern = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, names)) + r")(?!\w)", re.I)
    matches = list(pattern.finditer(answer))
    if not matches:
        return None
    contexts = []
    position = None
    numbered = list(NUMBERED.finditer(answer))
    # A sequence beginning at one provides evidence of rank.
    ordered = len(numbered) > 1 and all(int(item.group(1)) == i + 1 for i, item in enumerate(numbered))
    eligible = {match.start(): index + 1 for index, match in enumerate(numbered)} if ordered else {}
    for match in matches:
        line_start = answer.rfind("\n", 0, match.start()) + 1
        line_end = answer.find("\n", match.end())
        line_end = len(answer) if line_end < 0 else line_end
        context = answer[max(line_start, match.start() - 130):min(line_end, match.end() + 160)].strip()
        if context and context not in contexts:
            contexts.append(context)
        rank = eligible.get(line_start)
        if rank and match.start() - line_start < 85:
            position = min(position or rank, rank)
    evidence = " | ".join(contexts[:5])
    positive, negative = bool(POSITIVE.search(evidence)), bool(NEGATIVE.search(evidence))
    sentiment = ("mixed" if positive and negative else "positive" if positive else "negative" if negative
                 else "neutral" if len(evidence.split()) >= 5 else "insufficient context")
    return {"entity_key": key, "name": name, "domain": domain, "kind": kind, "evidence": evidence[:1500],
            "position": position, "recommended": position is not None or bool(RECOMMENDED.search(evidence)),
            "compared": bool(COMPARED.search(evidence)), "mentions": len(matches), "sentiment": sentiment}


def rates(rows, entity_key, domain):
    valid = [row for row in rows if row["status"] == "complete"]
    total = len(valid)
    detections = [row["entities"][entity_key] for row in valid if entity_key in row["entities"]]
    comparable = [entity for row in valid for entity in row["entities"].values()]
    positions = [entity["position"] for entity in detections if entity["position"] is not None]
    cites = [cite for row in valid for cite in row["citations"] if cite["kind"] == "provider"]
    cited = sum(any(cite["kind"] == "provider" and owned(cite["domain"], domain) for cite in row["citations"]) for row in valid)

    def percent(numerator, denominator=total):
        return round(100 * numerator / denominator, 2) if denominator else None

    prominence = sum(1 / (1 + 0.1 * (position - 1)) for position in positions) + (len(detections) - len(positions)) * UNRANKED
    sentiment = {label: sum(entity["sentiment"] == label for entity in detections)
                 for label in ("positive", "neutral", "negative", "mixed", "insufficient context")}
    return {"score": percent(prominence), "detection_rate": percent(len(detections)),
            "citation_rate": percent(cited) if any(row["citation_status"] == "available" for row in valid) else None,
            "average_position": round(sum(positions) / len(positions), 2) if positions else None,
            "top_three_rate": percent(sum(position <= 3 for position in positions)),
            "recommendation_rate": percent(sum(entity["recommended"] for entity in detections)),
            "share_of_voice": percent(len(detections), len(comparable)), "mentions": sum(entity["mentions"] for entity in detections),
            "detections": len(detections), "valid_responses": total, "failed_responses": len(rows) - total,
            "total_responses": len(rows), "unique_cited_domains": len({cite["domain"] for cite in cites}),
            "unique_cited_urls": len({cite["url"] for cite in cites}), "sentiment": sentiment}


def group(rows, key):
    groups = defaultdict(list)
    for row in rows:
        groups[key(row)].append(row)
    return groups
