from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


class NewsItem(BaseModel):
    title: str
    content: str = ""
    source: str = ""
    url: str = ""
    published_at: Optional[datetime] = None
    category: Optional[str] = None


class UserProfile(BaseModel):
    role: str = "cybersecurity_specialist"
    tech_stack: list[str] = Field(default_factory=list)
    monitored_entities: list[str] = Field(default_factory=list)
    location: Optional[str] = None
    focus_areas: list[str] = Field(default_factory=list)


class NewsProcessRequest(BaseModel):
    items: list[NewsItem]
    profile: UserProfile = Field(default_factory=UserProfile)


class NewsProcessResponse(BaseModel):
    core: list[dict]
    shell: list[dict]
    serendipity: list[dict]
    filtered_count: int
    processing_time_ms: float
