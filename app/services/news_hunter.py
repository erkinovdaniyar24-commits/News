"""
NewsHunter — Agent 1.

Sources: RSS feeds + HackerNews + Google News RSS.
Reddit removed — blocked from Docker environments.
"""
import asyncio
import hashlib
import logging
import urllib.parse
from datetime import datetime, timezone
from typing import Any

import httpx
import anthropic

from app.schemas.news import UserProfile
from app.schemas.agent import FetchedArticle

log = logging.getLogger(__name__)

# ── Tool implementations ──────────────────────────────────────────────────────

async def _fetch_rss(url: str, max_items: int = 20) -> list[FetchedArticle]:
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
            resp = await client.get(url, headers={"User-Agent": "Mozilla/5.0 (compatible; SanityShield/1.0)"})
            resp.raise_for_status()
            text = resp.text
    except Exception as e:
        log.warning("RSS fetch failed %s: %s", url, e)
        return []

    try:
        import xml.etree.ElementTree as ET
        root = ET.fromstring(text)
    except Exception as e:
        log.warning("RSS parse failed %s: %s", url, e)
        return []

    ns = {"atom": "http://www.w3.org/2005/Atom"}
    articles: list[FetchedArticle] = []

    for item in root.findall(".//item")[:max_items]:
        title = (item.findtext("title") or "").strip()
        link  = (item.findtext("link")  or "").strip()
        desc  = (item.findtext("description") or "").strip()
        src   = root.findtext("channel/title") or url
        if title:
            articles.append(FetchedArticle(
                title=title, url=link, content=desc[:500],
                source=src, fetched_at=datetime.now(timezone.utc),
            ))

    if not articles:
        for entry in root.findall("atom:entry", ns)[:max_items]:
            title   = (entry.findtext("atom:title", namespaces=ns) or "").strip()
            link_el = entry.find("atom:link", ns)
            link    = link_el.attrib.get("href", "") if link_el is not None else ""
            summary = (entry.findtext("atom:summary", namespaces=ns) or "").strip()
            src     = root.findtext("atom:title", namespaces=ns) or url
            if title:
                articles.append(FetchedArticle(
                    title=title, url=link, content=summary[:500],
                    source=src, fetched_at=datetime.now(timezone.utc),
                ))

    log.info("RSS %s → %d articles", url, len(articles))
    return articles


async def _search_hackernews(query: str, max_items: int = 15) -> list[FetchedArticle]:
    try:
        url = "https://hn.algolia.com/api/v1/search"
        params = {"query": query, "tags": "story", "hitsPerPage": max_items}
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
        hits = resp.json().get("hits", [])
        articles = []
        for h in hits:
            title = (h.get("title") or h.get("story_title") or "").strip()
            if not title:
                continue
            articles.append(FetchedArticle(
                title=title,
                url=h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}",
                content=(h.get("story_text") or "")[:500],
                source="news.ycombinator.com",
                fetched_at=datetime.now(timezone.utc),
            ))
        log.info("HackerNews q=%s → %d articles", query, len(articles))
        return articles
    except Exception as e:
        log.warning("HackerNews failed q=%s: %s", query, e)
        return []


async def _fetch_google_news(query: str, max_items: int = 15) -> list[FetchedArticle]:
    encoded = urllib.parse.quote(query)
    url = f"https://news.google.com/rss/search?q={encoded}&hl=en-US&gl=US&ceid=US:en"
    arts = await _fetch_rss(url, max_items)
    log.info("GoogleNews q=%s → %d articles", query, len(arts))
    return arts


# ── Tool registry ─────────────────────────────────────────────────────────────

_TOOLS: list[dict] = [
    {
        "name": "fetch_rss",
        "description": (
            "Fetch articles from an RSS/Atom feed URL. "
            "Use for cybersecurity blogs, vendor advisories, CERT feeds, and niche topic sites."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "url":       {"type": "string",  "description": "Full RSS/Atom feed URL"},
                "max_items": {"type": "integer", "default": 20},
            },
            "required": ["url"],
        },
    },
    {
        "name": "search_hackernews",
        "description": (
            "Search HackerNews stories via Algolia. "
            "Best for: tech news, AI/ML, security research, startups, programming, science."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query":     {"type": "string",  "description": "Search keywords in English"},
                "max_items": {"type": "integer", "default": 15},
            },
            "required": ["query"],
        },
    },
    {
        "name": "fetch_google_news",
        "description": (
            "Search Google News RSS for ANY topic in any language. "
            "Use this for: interest_topics, hobbies, geopolitics, finance, sports, science — "
            "anything not covered by curated RSS feeds. "
            "ALWAYS use for non-cybersecurity topics."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query":     {"type": "string",  "description": "Search query — be specific, use English"},
                "max_items": {"type": "integer", "default": 15},
            },
            "required": ["query"],
        },
    },
]

# Curated RSS feeds — fetched directly without asking Claude
_CURATED_SECURITY_FEEDS = [
    ("https://feeds.feedburner.com/TheHackersNews",    "The Hacker News"),
    ("https://www.bleepingcomputer.com/feed/",          "BleepingComputer"),
    ("https://krebsonsecurity.com/feed/",               "KrebsOnSecurity"),
    ("https://www.darkreading.com/rss.xml",             "Dark Reading"),
    ("https://www.cisa.gov/uscert/ncas/current-activity.xml", "CISA Advisories"),
]

_HUNTER_SYSTEM_PROMPT = """You are NewsHunter, an autonomous news-gathering agent for SanityShield.

You have three tools: fetch_rss, search_hackernews, fetch_google_news.
Reddit is NOT available — do not try to use it.

## YOUR TASK
Make 4-6 targeted tool calls to cover the user's interest_topics and hobbies.
The curated security RSS feeds are already fetched automatically — you only need to cover:
1. Each item in professional_topics via search_hackernews or fetch_google_news
2. Each item in interest_topics via fetch_google_news (one call per topic)
3. Each item in hobbies via fetch_google_news if not empty

## RULES
- Use fetch_google_news for broad topics: AI, geopolitics, finance, science, chess, etc.
- Use search_hackernews for tech/engineering/startup topics
- Use fetch_rss only if you know a specific relevant feed URL
- Make each query specific — e.g. "AI machine learning 2025" not just "AI"
- Do NOT respond with text — only make tool calls"""


# ── Main agent loop ───────────────────────────────────────────────────────────

async def hunt_news(
    profile: UserProfile,
    client: anthropic.AsyncAnthropic,
    max_tool_rounds: int = 4,
) -> list[FetchedArticle]:
    all_articles: list[FetchedArticle] = []
    seen_urls: set[str] = set()

    # Step 1: always fetch curated security feeds directly (no Claude needed)
    curated_tasks = [_fetch_rss(url, 20) for url, _ in _CURATED_SECURITY_FEEDS]
    curated_results = await asyncio.gather(*curated_tasks)
    for arts in curated_results:
        all_articles.extend(arts)
    log.info("Curated feeds: %d articles", len(all_articles))

    # Step 2: Claude decides what else to fetch based on profile
    professional = getattr(profile, 'professional_topics', []) or []
    interests    = getattr(profile, 'interest_topics', []) or []
    hobbies      = getattr(profile, 'hobbies', []) or []

    profile_context = (
        f"User Profile:\n"
        f"- Role: {profile.role}\n"
        f"- Field: {getattr(profile, 'field', 'Cybersecurity')}\n"
        f"- Professional topics: {', '.join(professional) or 'general cybersecurity'}\n"
        f"- Interest topics (MUST cover each with fetch_google_news): {', '.join(interests) or 'none'}\n"
        f"- Hobbies (cover if not empty): {', '.join(hobbies) or 'none'}\n"
        f"- Block topics: {', '.join(getattr(profile, 'block_topics', []) or [])}\n\n"
        f"Curated security RSS feeds are already fetched. "
        f"Now fetch news for the interest_topics and hobbies listed above."
    )

    messages: list[dict] = [{"role": "user", "content": profile_context}]

    for round_num in range(max_tool_rounds):
        response = await client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=1024,
            tools=_TOOLS,
            system=[{
                "type": "text",
                "text": _HUNTER_SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},
            }],
            messages=messages,
        )

        tool_uses = [b for b in response.content if b.type == "tool_use"]
        if not tool_uses or response.stop_reason == "end_turn":
            log.info("NewsHunter agent finished after %d rounds", round_num)
            break

        messages.append({"role": "assistant", "content": response.content})

        tool_results = await _execute_tools_concurrent(tool_uses)
        all_articles.extend(tool_results["articles"])

        results_content = [
            {
                "type": "tool_result",
                "tool_use_id": tu.id,
                "content": tool_results["summaries"].get(tu.id, "0 articles fetched"),
            }
            for tu in tool_uses
        ]
        messages.append({"role": "user", "content": results_content})

    # Deduplicate
    unique: list[FetchedArticle] = []
    for art in all_articles:
        key = art.url.strip() if art.url else hashlib.md5(art.title.encode()).hexdigest()
        if key not in seen_urls:
            seen_urls.add(key)
            unique.append(art)

    log.info("NewsHunter total: %d unique articles", len(unique))
    return unique


async def _execute_tools_concurrent(tool_uses: list) -> dict[str, Any]:
    async def _run_one(tu) -> tuple[str, list[FetchedArticle]]:
        inp = tu.input
        try:
            if tu.name == "fetch_rss":
                arts = await _fetch_rss(inp["url"], inp.get("max_items", 20))
            elif tu.name == "search_hackernews":
                arts = await _search_hackernews(inp["query"], inp.get("max_items", 15))
            elif tu.name == "fetch_google_news":
                arts = await _fetch_google_news(inp["query"], inp.get("max_items", 15))
            else:
                arts = []
        except Exception as e:
            log.error("Tool %s failed: %s", tu.name, e)
            arts = []
        return tu.id, arts

    pairs = await asyncio.gather(*[_run_one(tu) for tu in tool_uses])

    all_articles: list[FetchedArticle] = []
    summaries: dict[str, str] = {}
    for tool_id, arts in pairs:
        all_articles.extend(arts)
        summaries[tool_id] = f"Fetched {len(arts)} articles"

    return {"articles": all_articles, "summaries": summaries}
