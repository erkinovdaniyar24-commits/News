import json
import re
import anthropic

from app.schemas.news import NewsItem, UserProfile
from app.schemas.triage import TriageResult, TriageTier

_TRIAGE_SYSTEM_PROMPT = """You are SanityShield, a cognitive immune system for information overload.
Your job: classify news into baskets and produce compact, readable digest entries.

## BASKET DEFINITIONS

### BASKET 1 — Professional (must-read, never miss)
Classify here if the article directly matches the user's role, field, or professional_topics.
Examples: CVEs, active incidents, threat actor activity, regulatory changes, tools/patches in their stack.
Relevance score: 0.7-1.0

### BASKET 2 — Interests (stay aware)
Classify here if the article matches interest_topics or hobbies — broader world awareness.
Examples: AI trends, geopolitics, fintech if listed, hobby-related science.
Relevance score: 0.4-0.7

### NOISE — Block completely
Classify as noise if:
- Topic appears in block_topics (hard blocklist — ALWAYS noise regardless of quality)
- Clickbait with no actionable substance
- Sensational fear-mongering without specific technical details
- Celebrity, entertainment, sports (unless in interest_topics)
- Distant events with zero relevance to user's role or interests
Relevance score: 0.0-0.3

### SERENDIPITY (1% of basket1/basket2 only)
Mark is_serendipity=true for rare articles that are genuinely surprising cross-disciplinary insights
the user would not normally encounter but would find valuable.

## TONE RULES
Always rewrite the title into a dry, factual, neutral headline (max 15 words).
Remove: "BREAKING", "SHOCKING", "devastating", "catastrophic", "MASSIVE", emotional amplifiers.
Preserve: the actual factual event.

## SUMMARY RULES
Write summary in 2-3 sentences. Be concise and factual. No hype. Include:
- What happened (who, what)
- Why it matters for this specific user's basket
- One concrete actionable takeaway if applicable

## OUTPUT FORMAT
Return a valid JSON array. One object per input article, same order.
{
  "basket": "basket1" | "basket2" | "noise",
  "relevance_score": <float 0.0-1.0>,
  "title": "<neutralized headline, max 15 words>",
  "summary": "<2-3 sentence factual digest>",
  "is_serendipity": <true | false>,
  "reasoning": "<one sentence: why this basket>"
}

Return ONLY the JSON array. No markdown, no preamble."""


def _extract_json(text: str) -> list:
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    match = re.search(r'\[[\s\S]*\]', text)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass
    return []


def _build_user_context(profile: UserProfile, items: list[NewsItem]) -> str:
    return (
        f"User Profile:\n"
        f"- Role: {profile.role}\n"
        f"- Field: {profile.field}\n"
        f"- Basket 1 topics (PROFESSIONAL - must not miss): {', '.join(profile.professional_topics) or 'general cybersecurity'}\n"
        f"- Basket 2 topics (INTERESTS): {', '.join(profile.interest_topics) or 'none'}\n"
        f"- Hobbies (feeds serendipity): {', '.join(profile.hobbies) or 'none'}\n"
        f"- BLOCK topics (always noise): {', '.join(profile.block_topics) or 'none'}\n"
        f"- Country: {profile.country}\n"
        f"- Languages: {', '.join(profile.language)}\n\n"
        f"Classify and summarize the following {len(items)} articles:\n\n"
    )


async def triage_news_batch(
    items: list[NewsItem],
    profile: UserProfile,
    client: anthropic.AsyncAnthropic,
) -> list[TriageResult]:
    if not items:
        return []

    user_context = _build_user_context(profile, items)

    news_lines = []
    for i, item in enumerate(items, 1):
        snippet = item.content[:300].replace('\n', ' ') if item.content else "No content"
        pub = item.published_at.strftime("%Y-%m-%d") if item.published_at else "unknown date"
        news_lines.append(
            f"{i}. TITLE: {item.title}\n"
            f"   SOURCE: {item.source or 'Unknown'} | DATE: {pub} | URL: {item.url or 'N/A'}\n"
            f"   SNIPPET: {snippet}"
        )

    response = await client.messages.create(
        model="claude-opus-4-7",
        max_tokens=8192,
        system=[{
            "type": "text",
            "text": _TRIAGE_SYSTEM_PROMPT,
            "cache_control": {"type": "ephemeral"},
        }],
        messages=[{
            "role": "user",
            "content": user_context + "\n\n".join(news_lines),
        }],
    )

    text_content = next(
        (block.text for block in response.content if block.type == "text"),
        "[]",
    )

    raw_results = _extract_json(text_content)

    results: list[TriageResult] = []
    for i, item in enumerate(items):
        raw = raw_results[i] if i < len(raw_results) else {}

        basket = raw.get("basket", "noise")
        if basket == "basket1":
            tier = TriageTier.CORE
        elif basket == "basket2":
            tier = TriageTier.SHELL
        else:
            tier = TriageTier.NOISE

        score = float(raw.get("relevance_score", 0.0))
        score = max(0.0, min(1.0, score))

        results.append(TriageResult(
            original_title=item.title,
            neutralized_title=raw.get("title") or item.title,
            summary=raw.get("summary", ""),
            tier=tier,
            relevance_score=score,
            reasoning=raw.get("reasoning", "Classified by triage engine"),
            is_serendipity=bool(raw.get("is_serendipity", False)),
            source=item.source,
            url=item.url,
            published_at=item.published_at,
        ))

    return results
