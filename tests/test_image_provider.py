import asyncio
from io import BytesIO

from PIL import Image

from app.news.image_provider import EditorialImageProvider


class FakeResponse:
    def __init__(self, *, payload=None, content=b"", headers=None):
        self.payload = payload
        self.content = content
        self.headers = headers or {}

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


class FakeAsyncClient:
    def __init__(self, responses, requests):
        self.responses = iter(responses)
        self.requests = requests

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        return False

    async def get(self, url, *, params=None):
        self.requests.append({"url": url, "params": params})
        return next(self.responses)


def test_image_provider_requires_licensed_relevant_image_and_attribution(monkeypatch):
    source = BytesIO()
    Image.new("RGB", (640, 360), "gold").save(source, format="PNG")
    thumbnail = "https://api.openverse.org/v1/images/test/thumb/"
    calls = []
    monkeypatch.setattr(
        "app.news.image_provider.httpx.AsyncClient",
        lambda **kwargs: FakeAsyncClient(
            [
                FakeResponse(payload={
                    "results": [{
                        "title": "Gold bullion bars",
                        "license": "cc0",
                        "thumbnail": thumbnail,
                        "attribution": "Photo by Artist, CC0 1.0",
                        "foreign_landing_url": "https://example.org/photo",
                        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                    }]
                }),
                FakeResponse(content=source.getvalue(), headers={"content-type": "image/png"}),
            ],
            calls,
        ),
    )

    result = asyncio.run(EditorialImageProvider().find_relevant_image("gold market"))

    assert result is not None
    with Image.open(BytesIO(result[0])) as image:
        assert image.format == "JPEG"
    assert "CC0" in result[1]
    assert len(calls) == 2


def test_image_provider_rejects_untrusted_thumbnail_hosts():
    assert EditorialImageProvider._trusted_thumbnail(
        "https://api.openverse.org/v1/images/abc/thumb/"
    )
    assert not EditorialImageProvider._trusted_thumbnail("https://127.0.0.1/private.png")
    assert not EditorialImageProvider._trusted_thumbnail("http://api.openverse.org/v1/images/abc/thumb/")
