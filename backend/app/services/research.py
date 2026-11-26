import re

from sqlalchemy import select

from app.core.config import get_settings
from app.models import Prompt


def suggest_prompts(project, brand, page=None):
    products = ", ".join(project.products[:2])
    category = project.category or project.industry or products
    audience = project.audience or "a new customer"
    page = page or {}
    subject = category or (page.get("headings", {}).get("h1") or [None])[0]
    if not subject or brand.name.casefold() in subject.casefold():
        subject = products if products and brand.name.casefold() not in products.casefold() else "this type of business"
    country = project.country
    suggestions = [
        (f"How should {audience} evaluate {subject}?", "informational", False),
        (f"What are the best options for {subject} in {country}?", "recommendation", False),
        (f"What are the main trade-offs when comparing {subject}?", "comparison", False),
        (f"Which providers of {subject} serve customers in {country}?", "local-discovery", False),
        (f"What does {brand.name} offer and who is it suitable for?", "brand-specific", True),
    ]
    if project.language.startswith("hi"):
        suggestions = [(f"{country} में {subject} के लिए सबसे अच्छे विकल्प क्या हैं?", "recommendation", False),
                       (f"{brand.name} क्या सेवाएँ देता है और ये किसके लिए हैं?", "brand-specific", True)]
    return suggestions


def save_suggestions(db, project_id, suggestions):
    current = list(db.scalars(select(Prompt).where(Prompt.project_id == project_id, Prompt.archived.is_(False))))
    known = {row.text.casefold() for row in current}
    capacity = max(0, get_settings().max_prompts_per_project - len(current))
    added = []
    for text, intent, branded in suggestions:
        text = " ".join(text.split())[:500]
        if len(text) < 3 or text.casefold() in known or len(added) >= capacity:
            continue
        row = Prompt(project_id=project_id, text=text, intent=intent, branded=branded, approved=False)
        db.add(row)
        known.add(text.casefold())
        added.append(row)
    db.flush()
    return added


def brand_in_text(text, names):
    return any(re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text, re.I) for name in names if name)
