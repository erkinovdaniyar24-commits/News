from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime
from enum import Enum


class TriageTier(str, Enum):
    CORE = "core"       # Basket 1 — Professional
    SHELL = "shell"     # Basket 2 — Interests
    NOISE = "noise"     # Filtered out


class TriageResult(BaseModel):
    original_title: str
    neutralized_title: str
    summary: str = ""
    tier: TriageTier
    relevance_score: float = Field(ge=0.0, le=1.0)
    reasoning: str
    is_serendipity: bool = False
    is_entity_protected: bool = False
    source: str = ""
    url: str = ""
    published_at: Optional[datetime] = None


class ToneNeutralizeRequest(BaseModel):
    headlines: list[str]


class ToneNeutralizeResponse(BaseModel):
    results: list[dict]


class ClassifyRequest(BaseModel):
    title: str
    content: str = ""
    role: str = "cybersecurity_specialist"
    field: str = "Information Security"
    professional_topics: list[str] = Field(default_factory=list)
    interest_topics: list[str] = Field(default_factory=list)
    block_topics: list[str] = Field(default_factory=list)


class ClassifyResponse(BaseModel):
    basket: str
    relevance_score: float
    title: str
    summary: str
    reasoning: str
    is_serendipity: bool = False
