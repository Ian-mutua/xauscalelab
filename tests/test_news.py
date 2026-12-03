from app.news.summarizer import summarize_article


def test_relevant_article_is_summarized():
    article = {
        "title": "Central bank gold demand remains strong",
        "description": "Official purchasing reports show continued interest in gold reserves.",
        "source": {"name": "Reuters"},
        "url": "https://example.com/report",
        "urlToImage": None,
        "publishedAt": "2026-12-03T08:00:00Z",
    }
    result = summarize_article(article)
    assert result["publisher"] == "Reuters"
    assert result["url"].startswith("https://")
    assert result["impact"] in {"Bullish", "Bearish", "Mixed", "Unclear"}


def test_missing_article_fields_are_rejected():
    assert summarize_article({"title": "", "url": ""}) == {}
