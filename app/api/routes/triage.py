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
    """Classify a single article using the basket system."""
    profile = UserProfile(
        role=body.role,
        field=body.field,
        professional_topics=body.professional_topics,
        interest_topics=body.interest_topics,
        block_topics=body.block_topics,
    )
    item = NewsItem(title=body.title, content=body.content)

    results = await triage_news_batch([item], profile, request.app.state.anthropic)

    if not results:
        return ClassifyResponse(
            basket="noise",
            relevance_score=0.0,
            title=body.title,
            summary="Classification failed",
            reasoning="No result from triage engine",
        )

    r = results[0]
    basket_map = {TriageTier.CORE: "basket1", TriageTier.SHELL: "basket2", TriageTier.NOISE: "noise"}
    return ClassifyResponse(
        basket=basket_map[r.tier],
        relevance_score=r.relevance_score,
        title=r.neutralized_title,
        summary=r.summary,
        reasoning=r.reasoning,
        is_serendipity=r.is_serendipity,
    )


@router.post("/triage/neutralize", response_model=ToneNeutralizeResponse)
async def neutralize_tone(body: ToneNeutralizeRequest, request: Request):
    """Rewrite alarming headlines into dry factual summaries."""
    results = await neutralize_headlines(body.headlines, request.app.state.anthropic)
    return ToneNeutralizeResponse(results=results)
