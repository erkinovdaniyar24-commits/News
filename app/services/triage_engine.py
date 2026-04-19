import json
import re
import anthropic

from app.schemas.news import NewsItem, UserProfile
from app.schemas.triage import TriageResult, TriageTier

# Large static system prompt — cached on first request via cache_control
_TRIAGE_SYSTEM_PROMPT = """You are SanityShield, a cognitive immune system for information overload.
Your mission: protect users from information toxicity by triaging news with surgical precision.

## BIOLOGICAL CONTEXT
Modern news functions as a neurotoxin. Constant exposure to sensationalism activates the amygdala,
floods the brain with cortisol, and induces "mean world syndrome". Your job is to act as a
cognitive filter that preserves the user's flow state and decision-making capacity.

## TRIAGE ARCHITECTURE

### CORE TIER (1-5% of content)
Hyperrelevant, immediately actionable intelligence:
- Zero-day vulnerabilities (CVE) in the user's tech stack with CVSS >= 9.0
- Active ransomware/breach campaigns targeting monitored entities or direct competitors
- Critical supply chain compromises affecting user's dependencies
- Regulatory changes with immediate compliance deadlines (< 30 days)
- Incidents directly threatening user's infrastructure or clients
- Threat actor TTPs newly attributed to groups targeting user's industry

### SHELL TIER (15% of content)
Contextual awareness for informed decision-making:
- Industry threat landscape shifts and new attack vectors
- Regional cybersecurity incidents with strategic relevance
- Technology updates and patches in the user's stack (non-critical but noteworthy)
- Policy and regulatory changes with future compliance implications (> 30 days)
- Security research and vulnerability disclosures (CVSS < 9.0)
- Professional development: certifications, tools, methodologies
- Key vendor announcements affecting monitored technologies

### NOISE TIER (80% of content)
Information toxins to eliminate — these activate the amygdala without providing actionable value:
- Sensational headlines about geographically or professionally distant incidents
- Clickbait with no technical substance or actionable intelligence
- Repetitive coverage of already-disclosed, fully-patched vulnerabilities
- Celebrity/entertainment/political news misclassified as tech news
- Fear-mongering articles without specific, verifiable technical details
- "Top 10 cyber threats you should be scared of" listicles
- Vague warnings without IOCs, CVEs, or specific affected systems
- Distant tragedies and crime unrelated to user's professional domain

## SERENDIPITY PULSE
Mark is_serendipity=true for approximately 1% of non-noise items that:
- Challenge conventional wisdom with evidence from an unexpected domain
- Provide genuinely surprising cross-disciplinary insight (neuroscience, economics, philosophy)
- Would make an intellectually curious professional pause and think
- Represent breakthrough research with practical security implications

## TONE NEUTRALIZATION RULES
Transform alarming, emotionally manipulative language into dry factual summaries:
- Remove emotional amplifiers: "devastating", "catastrophic", "shocking", "terrifying", "BREAKING"
- Remove hyperbole: "worst ever", "unprecedented", "massive", "huge"
- State only verifiable facts in technical language
- Use passive voice and past tense for incidents
- Maximum 15 words in neutralized title
- Example: "CRITICAL: Hackers DESTROY 500 companies in CATASTROPHIC breach!"
  → "Ransomware incident reported affecting multiple organizations"
- Example: "TERRIFYING: New AI can hack ANY system in seconds!"
  → "Security researchers demonstrate AI-assisted vulnerability exploitation"

## RELEVANCE SCORING
Score 0.0-1.0 where:
- 1.0 = Directly affects user's monitored stack/entities, requires immediate action
- 0.7-0.9 = High relevance to user's role, warrants attention within 24h
- 0.4-0.6 = Contextually relevant, useful for situational awareness
- 0.1-0.3 = Tangentially related, low informational value
- 0.0 = Irrelevant noise

## OUTPUT FORMAT
Return a valid JSON array. Each object must have exactly these fields:
{
  "original_title": "<exact original headline>",
  "neutralized_title": "<dry factual rewrite, max 15 words>",
  "tier": "core" | "shell" | "noise",
  "relevance_score": <float 0.0-1.0>,
  "reasoning": "<one concise sentence explaining the tier assignment>",
  "is_serendipity": <true | false>
}

The array must have exactly the same number of items as the input list, in the same order.
Return ONLY the JSON array. No markdown, no explanation, no preamble."""


def _extract_json(text: str) -> list:
    """Extract JSON array from Claude's response, handling thinking blocks."""
    text = text.strip()
    # Try direct parse first
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # Extract first JSON array found
    match = re.search(r'\[[\s\S]*\]', text)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass
    return []


async def triage_news_batch(
    items: list[NewsItem],
    profile: UserProfile,
    client: anthropic.AsyncAnthropic,
) -> list[TriageResult]:
    if not items:
        return []

    user_context = (
        f"User Profile:\n"
        f"- Role: {profile.role}\n"
        f"- Tech Stack: {', '.join(profile.tech_stack) or 'General cybersecurity'}\n"
        f"- Focus Areas: {', '.join(profile.focus_areas) or 'Threat intelligence, incident response'}\n"
        f"- Location: {profile.location or 'Global'}\n"
        f"- Monitored Entities: {', '.join(profile.monitored_entities) or 'None specified'}\n\n"
        f"Triage the following {len(items)} news items:\n\n"
    )

    news_lines = []
    for i, item in enumerate(items, 1):
        snippet = item.content[:200].replace('\n', ' ') if item.content else "No content"
        news_lines.append(
            f"{i}. TITLE: {item.title}\n"
            f"   SOURCE: {item.source or 'Unknown'}\n"
            f"   SNIPPET: {snippet}"
        )

    response = await client.messages.create(
        model="claude-opus-4-7",
        max_tokens=8192,
        thinking={"type": "adaptive"},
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

    # Extract only text blocks (skip thinking blocks)
    text_content = next(
        (block.text for block in response.content if block.type == "text"),
        "[]",
    )

    raw_results = _extract_json(text_content)

    results: list[TriageResult] = []
    for i, item in enumerate(items):
        raw = raw_results[i] if i < len(raw_results) else {}
        try:
            tier = TriageTier(raw.get("tier", "noise"))
        except ValueError:
            tier = TriageTier.NOISE

        score = float(raw.get("relevance_score", 0.0))
        score = max(0.0, min(1.0, score))

        results.append(TriageResult(
            original_title=item.title,
            neutralized_title=raw.get("neutralized_title") or item.title,
            tier=tier,
            relevance_score=score,
            reasoning=raw.get("reasoning", "Classified by AI triage engine"),
            is_serendipity=bool(raw.get("is_serendipity", False)),
            source=item.source,
            url=item.url,
        ))

    return results
