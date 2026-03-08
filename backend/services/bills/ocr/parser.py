from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

PRICE_TOKEN = re.compile(r"^-?\$?\d+(?:\.\d{1,2})?$")
QTY_PREFIX = re.compile(r"^(?P<qty>\d+)\s*[x×]\s*(?P<name>.+)$", re.IGNORECASE)
QTY_SUFFIX = re.compile(r"^(?P<name>.+?)\s*[x×]\s*(?P<qty>\d+)$", re.IGNORECASE)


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

        clean_name = name.strip(" -:\t")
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
