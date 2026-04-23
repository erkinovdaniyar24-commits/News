import uuid
from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


class NewsItem(BaseModel):
    title: str
    content: str = ""
    source: str = ""
    url: str = ""
    published_at: Optional[datetime] = None


# ── UserProfile — full basket structure ──────────────────────────────────────

class UserProfile(BaseModel):
    # Identity
    user_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str = ""
    email: str = ""
    country: str = "Global"
    language: list[str] = Field(default_factory=lambda: ["en"])

    # Basket 1 — Professional (what you must never miss at work)
    role: str = "cybersecurity_specialist"
    field: str = "Information Security"
    professional_topics: list[str] = Field(default_factory=list)

    # Basket 2 — Interests (stay aware of the world)
    interest_topics: list[str] = Field(default_factory=list)
    hobbies: list[str] = Field(default_factory=list)

    # Basket 3 — Noise filter (always block)
    block_topics: list[str] = Field(default_factory=list)

    # Auto-managed (system defaults, user never touches directly)
    timezone: str = ""                          # inferred from country
    entity_whitelist: list[str] = Field(default_factory=list)  # monitored entities → CORE
    sensationalism_filter: int = 6              # 1-10, higher = stricter
    digest_frequency: str = "daily"
    # Relevance weights: w1=basket1, w2=basket2, w3=serendipity
    w1: float = 0.50
    w2: float = 0.30
    w3: float = 0.20


# ── Request / Response models ─────────────────────────────────────────────────

class NewsProcessRequest(BaseModel):
    items: list[NewsItem]
    profile: UserProfile = Field(default_factory=UserProfile)


class NewsProcessResponse(BaseModel):
    core: list[dict]
    shell: list[dict]
    serendipity: list[dict]
    filtered_count: int
    processing_time_ms: float
