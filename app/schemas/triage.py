from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum


class TriageTier(str, Enum):
    CORE = "core"
    SHELL = "shell"
    NOISE = "noise"


class TriageResult(BaseModel):
    original_title: str
    neutralized_title: str
    tier: TriageTier
    relevance_score: float = Field(ge=0.0, le=1.0)
    reasoning: str
    is_serendipity: bool = False
    is_entity_protected: bool = False
    source: str = ""
    url: str = ""


class ToneNeutralizeRequest(BaseModel):
    headlines: list[str]


class ToneNeutralizeResponse(BaseModel):
    results: list[dict]


class ClassifyRequest(BaseModel):
    title: str
    content: str = ""
    role: str = "cybersecurity_specialist"
    tech_stack: list[str] = Field(default_factory=list)
    focus_areas: list[str] = Field(default_factory=list)


class ClassifyResponse(BaseModel):
    tier: TriageTier
    relevance_score: float
    reasoning: str
    neutralized_title: str
    is_serendipity: bool = False
