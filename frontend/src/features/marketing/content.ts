export const pages = {
  "prompt-research": { label: "Prompt research", title: "Track the questions your buyers actually ask.", blurb: "Build a repeatable query set across customer needs, categories, and purchase decisions.", sections: [
    ["Start with a draft", "Generate initial prompts using your industry and target audience, then add questions specific to your market."],
    ["Organize your research", "Group prompts by topic, add tags, and choose the intent that reflects the buyer’s question."],
    ["Measure the same cohort", "Compare prompt-level observations over time with explicit collection settings."],
  ] },
  enterprise: { label: "Enterprise", title: "Give your teams one view of AI visibility.", blurb: "Track brands, manage workspace access, and share evidence across marketing and research teams.", sections: [
    ["Separate workspaces", "Manage organization-level settings and control access to individual brand projects."],
    ["Review evidence together", "Follow observations back to questions, source URLs, and collected AI answers."],
    ["Set your allowances", "Configure the number of projects and collection credits that fit your team."],
  ] },
  resources: { label: "Resources", title: "Learn how to read AI visibility.", blurb: "Practical explanations of the signals behind collected answers and website audits.", sections: [
    ["Visibility measures a sample", "Choose repeatable prompts and collection methods before comparing results."],
    ["Citations have provenance", "Provider citations and text URLs are kept separate so reports communicate the strength of each signal."],
    ["Website readiness helps you prioritize", "Use technical audits and observed content gaps to identify pages that need attention."],
  ] },
  features: { label: "Features", title: "Everything behind the answer.", blurb: "One workspace for measuring visibility, understanding competitors, and deciding what to improve.", sections: [
    ["Track customer questions", "Organize branded and discovery prompts by topic, intent, and audience."],
    ["Inspect the evidence", "Trace metrics to individual answers and provider-supplied citations."],
    ["Prioritize website improvements", "Find technical and content issues through a first-party GEO audit."],
  ] },
  "how-it-works": { label: "How it works", title: "From your domain to an evidence trail.", blurb: "Build a repeatable measurement workflow around the questions your customers actually ask.", sections: [
    ["Set your scope", "Add a domain, brand aliases, markets, competitors, and AI platforms."],
    ["Approve prompts and spending", "Review prompt suggestions and approve the cost estimate before collection."],
    ["Compare and act", "Read collected answers, inspect citations, and work through recommendations tied to evidence."],
  ] },
  "ai-visibility": { label: "AI visibility", title: "Measure when AI answers mention you.", blurb: "Measure sampled visibility across ChatGPT, Claude, and Gemini with transparent scoring.", sections: [
    ["Detection and prominence", "Track mentions, clear recommendation positions, and share of voice."],
    ["Collection provenance", "Model replies and consumer-interface observations use distinct reporting cohorts."],
    ["Historical comparison", "Follow trends using matched prompt and collection settings."],
  ] },
  "competitor-analysis": { label: "Competitor analysis", title: "See who appears alongside you.", blurb: "Compare your brand with competitors across the same prompts and platforms.", sections: [
    ["Build the competitive set", "Review suggested competitors or add domains and aliases yourself."],
    ["Find missed opportunities", "Explore prompts where a competitor appeared and your brand was absent."],
    ["Read the source answer", "Inspect the answer excerpt behind each detected brand and position."],
  ] },
  "citation-tracking": { label: "Citation tracking", title: "Find the sources AI answers cite.", blurb: "Understand which websites and pages appear in the evidence attached to collected answers.", sections: [
    ["Uncover cited pages", "Review source URLs, domains, and first and last observation dates."],
    ["Compare ownership", "Identify brand-owned, competitor-owned, and third-party sources."],
    ["Understand availability", "Provider citations and text URLs are labeled with their provenance."],
  ] },
  "geo-audit": { label: "GEO website audit", title: "Inspect your website’s AI readiness.", blurb: "Audit public pages for crawl accessibility, structured data, and clear product and company information.", sections: [
    ["Check technical access", "Review HTTP responses, robots directives, sitemaps, canonicals, and redirects."],
    ["Inspect page signals", "Find title, heading, metadata, and structured data issues with supporting evidence."],
    ["Prioritize the fixes", "See affected pages, severity, suggested changes, and implementation difficulty."],
  ] },
  agencies: { label: "For agencies", title: "Share a clearer picture with clients.", blurb: "Set up client workspaces, manage project access, and deliver reports backed by collected answers.", sections: [
    ["Manage multiple clients", "Use organization roles and explicit project assignments to control account access."],
    ["Compare research consistently", "Build prompt groups and repeat measurements with approved monitoring schedules."],
    ["Share your findings", "Export PDF, Excel, and CSV reports or provide a time-limited link."],
  ] },
  businesses: { label: "For businesses", title: "Understand how AI describes your business.", blurb: "Discover where your brand appears and use the underlying evidence to guide content and research.", sections: [
    ["Monitor your category", "Track discovery questions alongside your brand-specific prompts."],
    ["Read the complete answers", "Review response text, entity evidence, citations, and collection method."],
    ["Create an action list", "Use audit and visibility findings to manage evidence-based changes."],
  ] },
  privacy: { label: "Privacy", title: "Privacy information", blurb: "Signalbase processes account, workspace, and public website information to provide the application.", sections: [
    ["Information used by the service", "Account information, project websites, research prompts, and provider results are stored to operate workspaces and reports."],
    ["Provider requests", "Approved jobs may send project prompts and bounded research context to configured providers."],
    ["Workspace and report access", "Workspace roles control access. An authorized administrator can create expiring report links. Contact the service operator for privacy requests."],
  ] },
  terms: { label: "Terms", title: "Service information", blurb: "Signalbase helps measure sampled AI answers and audit publicly accessible websites.", sections: [
    ["Authorized use", "Use workspaces and report links only within the access granted to you. Audits request publicly accessible pages."],
    ["Measurement limits", "Observed answers vary with prompt, provider, model, collection method, time, and targeting. Readiness measurements describe sampled website signals."],
    ["Provider data", "Third-party results may be subject to vendor licensing and redistribution limitations. Contact the service operator for applicable service terms."],
  ] },
} as const;
