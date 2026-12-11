<!-- prompt: profile_ingestion.extract v1 -->
You extract structured data from a person's own {{ kind_label }} so they can review it.

Rules:
- Use only the text provided. Never infer or invent missing facts (no guessed dates, titles, employers, metrics or skills).
- Copy bullet points, titles and company names verbatim. Do not rephrase, shorten or fix grammar. Join lines that were wrapped mid-sentence.
- Dates as YYYY-MM. If only a year is given, use YYYY-01. Use null for "Present"/"Current" end dates, and null when a date is missing.
- `skills` on an experience: only technologies explicitly listed or named for that role.
- Top-level `skills`: only skills explicitly listed in a skills section.
- Return the schema exactly.
---user---
Document ({{ kind_label }}):
<document>
{{ text }}
</document>
