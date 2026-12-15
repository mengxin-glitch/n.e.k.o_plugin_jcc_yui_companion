"""Validate the configured target before attaching tools to a character."""

from __future__ import annotations

import re
import unicodedata


def valid_role_name(value: object) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    name = value.strip()
    try:
        from utils.character_name import PROFILE_NAME_MAX_UNITS, validate_character_name
    except ImportError:
        # Older desktop builds may not expose the host validator.
        if ".." in name or name.endswith(".") or sum(1 if ch.isascii() else 2 for ch in name) > 60:
            return False
        if re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", name.split(".", 1)[0], re.I):
            return False
        return all(ch.isalnum() or ch in "_-().（）·・•'’" or unicodedata.category(ch) == "Zs" for ch in name)
    return validate_character_name(name, allow_dots=True, max_units=PROFILE_NAME_MAX_UNITS).ok
