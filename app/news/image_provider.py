from __future__ import annotations

from io import BytesIO
import re
from urllib.parse import urlparse

import httpx
from PIL import Image, UnidentifiedImageError


OPENVERSE_API = "https://api.openverse.org/v1/images/"
MAX_IMAGE_BYTES = 5 * 1024 * 1024
ALLOWED_LICENSES = {"cc0", "by"}


class EditorialImageProvider:
    async def find_relevant_image(self, query: str) -> tuple[bytes, str] | None:
        async with httpx.AsyncClient(timeout=12, follow_redirects=False) as client:
            response = await client.get(
                OPENVERSE_API,
                params={
                    "q": query,
                    "license": ",".join(sorted(ALLOWED_LICENSES)),
                    "page_size": 10,
                },
            )
            response.raise_for_status()
            payload = response.json()

            for result in payload.get("results", []):
                license_name = str(result.get("license", "")).lower()
                thumbnail_url = result.get("thumbnail")
                if (
                    license_name not in ALLOWED_LICENSES
                    or not self._trusted_thumbnail(thumbnail_url)
                    or not self._matches_query(result, query)
                ):
                    continue
                image_response = await client.get(thumbnail_url)
                image_response.raise_for_status()
                content_type = image_response.headers.get("content-type", "").split(";", 1)[0].lower()
                image = image_response.content
                if not content_type.startswith("image/") or len(image) > MAX_IMAGE_BYTES:
                    continue
                try:
                    with Image.open(BytesIO(image)) as decoded:
                        decoded.verify()
                    with Image.open(BytesIO(image)) as decoded:
                        if decoded.width < 320 or decoded.height < 180:
                            continue
                        if decoded.width * decoded.height > 20_000_000:
                            continue
                        decoded.load()
                        output = BytesIO()
                        decoded.convert("RGB").save(output, format="JPEG", quality=88, optimize=True)
                        image = output.getvalue()
                except (UnidentifiedImageError, OSError):
                    continue

                attribution = str(result.get("attribution") or "").strip()
                landing_url = str(result.get("foreign_landing_url") or "").strip()
                license_url = str(result.get("license_url") or "").strip()
                if not attribution or not landing_url or not license_url:
                    continue
                return image, f"{attribution} Source: {landing_url} License: {license_url}"
        return None

    @staticmethod
    def _matches_query(result: dict, query: str) -> bool:
        matched_text = " ".join(
            [
                str(result.get("title") or ""),
                str(result.get("description") or ""),
                " ".join(
                    str(tag.get("name") or "")
                    for tag in result.get("tags", [])
                    if isinstance(tag, dict)
                ),
            ]
        ).casefold()
        terms = {term for term in re.findall(r"[a-z0-9]+", query.casefold()) if len(term) > 3}
        return bool(terms.intersection(re.findall(r"[a-z0-9]+", matched_text)))

    @staticmethod
    def _trusted_thumbnail(value: object) -> bool:
        if not isinstance(value, str):
            return False
        parsed = urlparse(value)
        return (
            parsed.scheme == "https"
            and parsed.hostname == "api.openverse.org"
            and parsed.path.startswith("/v1/images/")
        )
