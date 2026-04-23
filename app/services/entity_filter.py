from app.schemas.news import NewsItem, UserProfile


def apply_entity_filter(
    items: list[NewsItem],
    profile: UserProfile,
) -> tuple[list[NewsItem], list[NewsItem]]:
    """
    Split items into (entity_protected, regular).
    Articles mentioning any entity from entity_whitelist bypass Claude
    and go directly to Basket 1 (CORE) with relevance_score=1.0.
    """
    if not profile.entity_whitelist:
        return [], list(items)

    entities_lower = [e.lower().strip() for e in profile.entity_whitelist if e.strip()]
    protected: list[NewsItem] = []
    regular: list[NewsItem] = []

    for item in items:
        searchable = f"{item.title} {item.content} {item.source}".lower()
        if any(entity in searchable for entity in entities_lower):
            protected.append(item)
        else:
            regular.append(item)

    return protected, regular
