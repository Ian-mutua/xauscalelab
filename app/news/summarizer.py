def summarize_article(article: dict) -> dict:
    headline = (article.get("title") or "").strip()
    description = (article.get("description") or "").strip()
    source = article.get("source") or {}
    url = (article.get("url") or "").strip()
    publisher = source.get("name") or "Verified source"
    if not headline or not url or headline.lower().endswith("removed"):
        return {}
    text = description or "Read the original report for details."
    lower = f"{headline} {text}".lower()
    if any(term in lower for term in ("dollar rises", "usd strength", "higher yields", "hawkish")):
        impact = "Bearish"
    elif any(term in lower for term in ("dollar falls", "usd weakness", "lower yields", "dovish")):
        impact = "Bullish"
    elif any(term in lower for term in ("gold", "xauusd", "central bank", "inflation")):
        impact = "Mixed"
    else:
        impact = "Unclear"
    return {
        "headline": headline,
        "publisher": publisher,
        "summary": text[:500],
        "url": url,
        "impact": impact,
        "published_at": article.get("publishedAt"),
        "image_url": article.get("urlToImage"),
    }
