from collections.abc import Mapping
from typing import Any

from ..types import Quote


def parse_quote(payload: Mapping[str, Any]) -> Quote:
    profile = payload.get("profile") or {}
    if not profile.get("enabled"):
        profile = {}
    return Quote(
        text=payload["quote"],
        author=profile.get("username"),
        avatar_url=profile.get("avatarUrl"),
    )
