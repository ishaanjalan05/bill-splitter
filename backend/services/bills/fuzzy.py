import re
from difflib import SequenceMatcher


_NAME_NORMALIZER = re.compile(r"[^a-z0-9\s]+")
_CANONICAL_NAME_MAP = {
    "cola": "coca cola",
    "coke": "coca cola",
    "coca cola": "coca cola",
    "coca cola classic": "coca cola",
    "french fries": "fries",
    "fries": "fries",
}


def normalize_name(name: str) -> str:
    normalized = _NAME_NORMALIZER.sub(" ", (name or "").strip().lower())
    normalized = " ".join(normalized.split())
    return _CANONICAL_NAME_MAP.get(normalized, normalized)


def similarity_score(a: str, b: str) -> float:
    normalized_a = normalize_name(a)
    normalized_b = normalize_name(b)
    if not normalized_a or not normalized_b:
        return 0.0
    if normalized_a == normalized_b:
        return 1.0
    return SequenceMatcher(a=normalized_a, b=normalized_b).ratio()


def find_best_match(new_name: str, existing_items, threshold: float = 0.82):
    best_item = None
    best_score = 0.0

    for item in existing_items:
        score = similarity_score(new_name, item.name)
        if score > best_score:
            best_score = score
            best_item = item

    if best_item is None or best_score < threshold:
        return None, best_score

    return best_item, best_score
