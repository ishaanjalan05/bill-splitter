from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

PRICE_TOKEN = re.compile(r"^-?\$?\d+(?:\.\d{1,2})?$")
QTY_PREFIX = re.compile(r"^(?P<qty>\d+)\s*[x×]\s*(?P<name>.+)$", re.IGNORECASE)
QTY_SUFFIX = re.compile(r"^(?P<name>.+?)\s*[x×]\s*(?P<qty>\d+)$", re.IGNORECASE)
LEADING_SYMBOLS = re.compile(r"^[^A-Za-z0-9]+")
LEADING_NUMERIC_CODES = re.compile(r"^(?:\d+\s+)+")
NON_ITEM_PATTERNS = [
    re.compile(r"\bsub\s*total\b", re.IGNORECASE),
    re.compile(r"\btotal\b", re.IGNORECASE),
    re.compile(r"\btip\b|\bgratuity\b", re.IGNORECASE),
    re.compile(r"\bamount\s+due\b|\bbalance\s+due\b", re.IGNORECASE),
    re.compile(r"\bchange\b|\bcash\b|\bcharge\b|\bpayment\b", re.IGNORECASE),
    re.compile(r"\bdebit\b|\bcredit\b|\bvisa\b|\bmastercard\b|\bamex\b|\bdiscover\b", re.IGNORECASE),
]


def _looks_like_non_item(name_part: str) -> bool:
    return any(pattern.search(name_part) for pattern in NON_ITEM_PATTERNS)


def parse_receipt_text(text: str) -> list[dict]:
    items: list[dict] = []

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        normalized_line = " ".join(line.replace("×", "x").split())

        parts = normalized_line.rsplit(maxsplit=1)
        if len(parts) != 2:
            continue

        name_part, price_token = parts[0].strip(), parts[1].strip().replace(",", "")
        if _looks_like_non_item(name_part):
            continue

        if not PRICE_TOKEN.match(price_token):
            continue

        try:
            price = Decimal(price_token.replace("$", ""))
        except (InvalidOperation, ValueError):
            continue

        quantity = 1
        name = name_part

        prefix_match = QTY_PREFIX.match(name_part)
        suffix_match = QTY_SUFFIX.match(name_part) if not prefix_match else None
        if prefix_match:
            quantity = int(prefix_match.group("qty"))
            name = prefix_match.group("name")
        elif suffix_match:
            quantity = int(suffix_match.group("qty"))
            name = suffix_match.group("name")

        clean_name = LEADING_SYMBOLS.sub("", name.strip(" -:\t"))
        clean_name = LEADING_NUMERIC_CODES.sub("", clean_name)
        clean_name = clean_name.strip(" -:\t")
        if not clean_name:
            continue

        items.append(
            {
                "name": clean_name.title(),
                "price": price,
                "quantity": quantity,
            }
        )

    return items
