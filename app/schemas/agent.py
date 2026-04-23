from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


class FetchedArticle(BaseModel):
    title: str
    url: str = ""
    content: str = ""
    source: str = ""
    fetched_at: datetime = Field(default_factory=lambda: datetime.utcnow())


class HuntRequest(BaseModel):
    profile_id: str
    triggered_by: str = "manual"


class HuntResult(BaseModel):
    profile_id: str
    fetched_count: int
    core_count: int
    shell_count: int
    noise_count: int
    duration_ms: float
    ran_at: datetime = Field(default_factory=lambda: datetime.utcnow())
