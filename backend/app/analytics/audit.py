from app.crawlers.urls import site_host


WEIGHTS = {"critical": 10, "high": 6, "medium": 3, "low": 1, "informational": 0}


def audit_pages(website, meta, pages):
    issues = []
    possible = 0

    def check(ok, title, evidence, fix, severity, url=website, category="Technical accessibility"):
        nonlocal possible
        possible += WEIGHTS[severity]
        if not ok:
            issues.append({"title": title, "description": evidence, "page": url, "evidence": evidence,
                           "severity": severity, "priority": severity, "suggestion": fix, "category": category,
                           "difficulty": "medium" if severity in {"critical", "high"} else "low",
                           "benefit": "Make the checked page signal clearer to crawlers and readers."})

    root = pages[0] if pages else {"url": website, "status": None, "data": {}}
    check(root["status"] == 200, "Homepage unavailable", f"HTTP status: {root['status']}",
          "Serve a publicly accessible homepage with an HTTP 200 response.", "critical")
    check(root["url"].startswith("https://"), "HTTPS unavailable", root["url"], "Serve the site through HTTPS.", "high")
    check(bool(meta["sitemaps"]), "Sitemap undiscovered", "The crawl did not find an XML sitemap.",
          "Publish a valid XML sitemap and reference it in robots.txt.", "medium")
    check(meta["robots_status"] == 200, "Robots policy undiscovered", f"robots.txt status: {meta['robots_status']}",
          "Publish a robots.txt file that documents your crawl policy.", "low")
    for agent, allowed in meta.get("ai_agents", {}).items():
        check(allowed, f"{agent} is disallowed by robots.txt", agent, "Review this restriction against your intended crawl policy.",
              "informational")
    check(meta["llms_txt"], "Optional llms.txt undiscovered", "No plain-text llms.txt was detected.",
          "Consider documenting key pages if this is useful to your readers and tools.", "informational")
    for page in pages:
        data, url = page["data"], page["url"]
        if page["status"] != 200:
            check(False, "Page unavailable", f"HTTP status: {page['status']} {data.get('error', '')}",
                  "Repair or remove the internal link to this page.", "high", url)
            continue
        if "headings" not in data:
            continue
        check("noindex" not in data["robots"].lower(), "Page requests no indexing", data["robots"],
              "Review the noindex directive against intended visibility.", "high", url)
        canonical = data.get("canonical")
        check(bool(canonical and site_host(canonical) == site_host(url)), "Canonical URL missing or external",
              canonical or "No canonical link", "Use an appropriate canonical URL.", "medium", url)
        check(len(data["redirects"]) <= 1, "Redirect chain", str(data["redirects"]),
              "Update internal links to point to the final page.", "medium", url)
        content = "Content readiness"
        for ok, title, evidence, fix, severity in [
            (10 <= len(data["title"]) <= 70, "Page title needs review", data["title"] or "Title absent", "Write a concise descriptive title.", "medium"),
            (30 <= len(data["description"]) <= 180, "Meta description needs review", data["description"] or "Description absent", "Describe what the page offers.", "low"),
            (len(data["headings"]["h1"]) == 1, "Main heading needs review", f'H1 count: {len(data["headings"]["h1"])}', "Use a clear descriptive main heading.", "medium"),
            (data["word_count"] >= 80, "Sparse page content", f'{data["word_count"]} words', "Add relevant, concrete information where needed.", "low"),
        ]:
            check(ok, title, evidence, fix, severity, url, content)
        check(data["invalid_schema"] == 0, "Invalid JSON-LD", f'{data["invalid_schema"]} malformed blocks',
              "Repair malformed JSON-LD and validate the published page.", "high", url, "Structured data")
        for item in data["schema"]:
            if item["supported"]:
                complete = item["has_main_entity"] if item["type"] == "FAQPage" else bool(item["name"] or item["has_url"])
                check(complete, f'{item["type"]} schema needs review', str(item), "Add the page-specific schema properties.",
                      "low", url, "Structured data")
    signals = root["data"]
    check(any(item["type"] in {"Organization", "LocalBusiness", "WebSite"} for item in signals.get("schema", [])),
          "Organization markup undiscovered", "The homepage did not expose organization markup.",
          "Publish accurate Organization, LocalBusiness, or WebSite JSON-LD.", "medium", root["url"], "Structured data")
    check(any("about" in link for page in pages for link in page["data"].get("internal_links", [])),
          "About page undiscovered", "No about link was found in sampled pages.",
          "Link to a page describing the organization.", "low", website, "Brand authority")
    check(any(page["data"].get("contact") or any("contact" in link for link in page["data"].get("internal_links", []))
              for page in pages), "Contact details undiscovered", "No contact link or public contact detail was found.",
          "Provide and link to organization contact details.", "low", website, "Brand authority")
    score = round(100 * (1 - sum(WEIGHTS[issue["severity"]] for issue in issues) / max(possible, 1)))
    issues.sort(key=lambda issue: -WEIGHTS[issue["severity"]])
    return score, issues
