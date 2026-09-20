"""Display-safe and Turkish-friendly catalog normalization helpers."""

import re
import unicodedata
from collections.abc import Iterable


_TURKISH_TRANSLATION = str.maketrans({"ı": "i", "İ": "i"})


def normalize_text(value: str) -> str:
    """Normalize text for matching while preserving display text elsewhere."""
    folded = unicodedata.normalize("NFKC", value or "").translate(_TURKISH_TRANSLATION).casefold()
    ascii_friendly = "".join(
        character
        for character in unicodedata.normalize("NFKD", folded)
        if not unicodedata.combining(character)
    )
    return re.sub(r"[^a-z0-9]+", " ", ascii_friendly).strip()


def clean_display_text(value: str | None, *, limit: int) -> str | None:
    if value is None:
        return None
    cleaned = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", str(value))).strip(" \t\r\n,;|")
    return cleaned[:limit] or None


def normalize_barcode(value: str | int | None) -> str | None:
    if value is None:
        return None
    barcode = re.sub(r"[\s-]+", "", str(value))
    return barcode or None


def is_valid_gtin(value: str | None) -> bool:
    """Validate GTIN-8/12/13/14 using the GS1 check-digit algorithm."""
    if value is None or not value.isdigit() or len(value) not in {8, 12, 13, 14}:
        return False
    digits = [int(character) for character in value]
    total = sum(digit * (3 if (len(digits) - index) % 2 == 0 else 1) for index, digit in enumerate(digits[:-1]))
    return (10 - total % 10) % 10 == digits[-1]


def unique_aliases(values: Iterable[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
    """Return display alias/language/source tuples deduplicated by normalized text and language."""
    result: list[tuple[str, str, str]] = []
    seen: set[tuple[str, str]] = set()
    for alias, language, source in values:
        display = clean_display_text(alias, limit=240)
        normalized = normalize_text(display or "")
        identity = (normalized, language)
        if not normalized or identity in seen:
            continue
        seen.add(identity)
        result.append((display, language, source))
    return result


def search_variants(value: str) -> list[str]:
    """Produce conservative query variants such as ``2 yumurta`` -> ``yumurta``."""
    normalized = normalize_text(value)
    variants = [normalized] if normalized else []
    without_quantity = re.sub(
        r"^\d+(?:[.,]\d+)?\s*(?:g|gr|gram|kg|ml|l|lt|adet|porsiyon|paket|kase|bardak)?\s+",
        "",
        normalized,
    ).strip()
    if without_quantity and without_quantity not in variants:
        variants.append(without_quantity)
    return variants
