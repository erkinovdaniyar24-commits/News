from fastapi import APIRouter, Request

from app.schemas.news import NewsItem, UserProfile
from app.schemas.triage import (
    ClassifyRequest,
    ClassifyResponse,
    ToneNeutralizeRequest,
    ToneNeutralizeResponse,
    TriageTier,
)
from app.services.triage_engine import triage_news_batch
from app.services.tone_neutralizer import neutralize_headlines

router = APIRouter()


@router.post("/triage/classify", response_model=ClassifyResponse)
async def classify_single(body: ClassifyRequest, request: Request):
    """Classify a single news item through the triage engine."""
    profile = UserProfile(role=body.role, tech_stack=body.tech_stack, focus_areas=body.focus_areas)
    item = NewsItem(title=body.title, content=body.content)

    results = await triage_news_batch([item], profile, request.app.state.anthropic)

    if not results:
        return ClassifyResponse(
            tier=TriageTier.NOISE,
            relevance_score=0.0,
            reasoning="Classification failed",
            neutralized_title=body.title,
        )

    r = results[0]
    return ClassifyResponse(
        tier=r.tier,
        relevance_score=r.relevance_score,
        reasoning=r.reasoning,
        neutralized_title=r.neutralized_title,
        is_serendipity=r.is_serendipity,
    )


@router.post("/triage/neutralize", response_model=ToneNeutralizeResponse)
async def neutralize_tone(body: ToneNeutralizeRequest, request: Request):
    """Rewrite alarming headlines into dry factual summaries."""
    results = await neutralize_headlines(body.headlines, request.app.state.anthropic)
    return ToneNeutralizeResponse(results=results)
