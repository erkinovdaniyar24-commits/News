from app.schemas.news import NewsItem, UserProfile


def apply_entity_filter(
    items: list[NewsItem],
    profile: UserProfile,
) -> tuple[list[NewsItem], list[NewsItem]]:
    """
    Split items into (entity_protected, regular).
    Entity-protected items bypass the noise filter and go directly to CORE tier.
    This prevents accidentally blocking news about the user's clients, family, or
    companies they explicitly monitor.
    """
    if not profile.monitored_entities:
        return [], list(items)

    entities_lower = [e.lower().strip() for e in profile.monitored_entities if e.strip()]
    protected: list[NewsItem] = []
    regular: list[NewsItem] = []

    for item in items:
        searchable = f"{item.title} {item.content} {item.source}".lower()
        if any(entity in searchable for entity in entities_lower):
            protected.append(item)
        else:
            regular.append(item)

    return protected, regular
