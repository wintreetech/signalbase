import csv
import io
from base64 import b64decode
from html import escape

from openpyxl import Workbook
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer


def neutralize(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r", "\n")):
        return "'" + value
    return value


def tabular(snapshot):
    yield "Report", "Organization", snapshot["organization"]
    yield "Report", "Brand", snapshot["brand"]
    yield "Report", "Period", f'{snapshot.get("start") or "All time"} to {snapshot.get("end") or "Latest"}'
    yield "Report", "Collection method", snapshot["method"]
    yield "Report", "Platform filter", snapshot.get("platform") or "All available platforms"
    yield "Report", "Country filter", snapshot.get("country") or "Any targeted country"
    yield "Report", "Language filter", snapshot.get("language") or "Any prompt language"
    yield "Report", "Scoring version", snapshot["scoring_version"]
    yield "Report", "Provider", snapshot["provider"]
    yield "Report", "Latest observation", snapshot["last_updated"]
    yield "Report", "Matched trend cohorts", snapshot["cohort_size"]
    if snapshot.get("executive_summary"):
        yield "Report", "AI-assisted executive summary", snapshot["executive_summary"]
    for key, value in snapshot["metrics"].items():
        if isinstance(value, dict):
            for label, count in value.items():
                yield "Sentiment", label, count
        else:
            yield "Visibility", key.replace("_", " ").title(), value
    for section in ("trend", "platforms", "competitors", "topics", "prompts", "cited_pages"):
        for item in snapshot[section]:
            key = item.get("name") or item.get("date") or item.get("url")
            value = item.get("score") if "score" in item else item.get("count")
            denominator = item.get("valid_responses")
            if denominator is not None:
                value = f"{value if value is not None else 'Unavailable'} ({denominator} valid)"
            yield section.replace("_", " ").title(), key, value
    for finding in snapshot.get("audit_issues", []):
        yield "Website audit", finding["title"], f'{finding["page"]} | {finding["evidence"]}'
    for item in snapshot.get("recommendations", []):
        yield "Recommendation", item["title"], f'{item.get("suggestion", "")} | {item.get("evidence", "")}'
    for gap in snapshot["gaps"]:
        yield "Competitor gap", gap["prompt"], ", ".join(gap["competitors"])


def export(title, snapshot, file_format):
    if file_format == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(("Section", "Metric or finding", "Value"))
        writer.writerows([neutralize(value) for value in row] for row in tabular(snapshot))
        return buffer.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8"
    output = io.BytesIO()
    if file_format == "xlsx":
        book = Workbook()
        sheet = book.active
        sheet.title = "Visibility report"
        sheet.append(("Section", "Metric or finding", "Value"))
        for row in tabular(snapshot):
            sheet.append([neutralize(value) for value in row])
        sheet.freeze_panes = "A2"
        for column, width in {"A": 24, "B": 52, "C": 68}.items():
            sheet.column_dimensions[column].width = width
        book.save(output)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        styles = getSampleStyleSheet()
        story = []
        if snapshot.get("organization_logo"):
            logo = Image(io.BytesIO(b64decode(snapshot["organization_logo"])), width=120, height=38, kind="proportional")
            logo.hAlign = "LEFT"
            story.extend([logo, Spacer(1, 10)])
        story.extend([Paragraph(escape(title), styles["Title"]), Spacer(1, 14)])
        for section, label, value in tabular(snapshot):
            line = f"{section} / {label}: {value if value is not None else 'Unavailable'}"
            story.append(Paragraph(escape(line[:1800]), styles["BodyText"]))
        SimpleDocTemplate(output, title=title, leftMargin=45, rightMargin=45).build(story)
        media = "application/pdf"
    return output.getvalue(), media
