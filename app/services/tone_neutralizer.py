import json
import re
import anthropic

_NEUTRALIZER_SYSTEM_PROMPT = """You are a tone neutralizer. Transform sensational, alarming, or emotionally
manipulative headlines into dry, factual, technical statements.

Rules:
1. Remove ALL emotional amplifiers: devastating, catastrophic, shocking, terrifying, BREAKING, massive, huge
2. Remove hyperbole: worst ever, unprecedented, largest ever
3. State only verifiable facts in neutral technical language
4. Use passive voice and past/present tense for incidents
5. Maximum 15 words per neutralized headline
6. Preserve the core factual information — do not lose the actual event

Examples:
- "SHOCKING: Hackers DESTROY infrastructure in MASSIVE cyberattack!" → "Cyberattack disrupts infrastructure systems"
- "TERRIFYING: New AI can hack ANY system in seconds!" → "AI-assisted attack vector demonstrated by researchers"
- "BREAKING: Tech giant's catastrophic data breach exposes millions of users" → "Data breach reported at technology company affecting user records"
- "WARNING: New ransomware variant is DEVASTATING hospitals worldwide" → "New ransomware variant targeting healthcare sector identified"
- "Is this the END of cybersecurity as we know it?" → "Industry analysis: evolving threat landscape challenges"

Return a JSON array where each object has:
{"original": "<original headline>", "neutralized": "<dry factual rewrite>"}

Return ONLY the JSON array, no markdown, no explanation."""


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


async def neutralize_headlines(
    headlines: list[str],
    client: anthropic.AsyncAnthropic,
) -> list[dict]:
    if not headlines:
        return []

    numbered = "\n".join(f"{i + 1}. {h}" for i, h in enumerate(headlines))

    response = await client.messages.create(
        model="claude-opus-4-7",
        max_tokens=2048,
        system=[{
            "type": "text",
            "text": _NEUTRALIZER_SYSTEM_PROMPT,
            "cache_control": {"type": "ephemeral"},
        }],
        messages=[{
            "role": "user",
            "content": f"Neutralize these headlines:\n{numbered}",
        }],
    )

    text_content = next(
        (block.text for block in response.content if block.type == "text"),
        "[]",
    )

    results = _extract_json(text_content)

    # Fallback: if parsing fails, return originals unchanged
    if not results or len(results) != len(headlines):
        return [{"original": h, "neutralized": h} for h in headlines]

    return results
