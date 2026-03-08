# RFC: Fuzzy Match Merge for Manual Item Add

Date: March 7, 2026

## Problem
After a receipt is imported, users may manually add items that are effectively duplicates with slightly different names (for example, `Coke` vs `Coca-Cola`).
This creates duplicate rows, inflates the item list, and makes claiming/splitting less clear.

## Proposed Solution
Add a lightweight fuzzy matcher in backend manual add flow only.

When `POST /api/sessions/{session_id}/items/` is called:
1. Normalize incoming item name.
2. Compare against existing `BillItem` names in the same session using `difflib.SequenceMatcher`.
3. Pick the best match above a configured similarity threshold.
4. Merge only if:
   - similarity is above threshold
   - and price difference is small (price guard)

Implementation details:
- New helper module: `backend/services/bills/fuzzy.py`
  - `normalize_name(name)`
  - `similarity_score(a, b)`
  - `find_best_match(new_name, existing_items, threshold=0.82)`
- Add canonical synonym mapping for reliable obvious cases:
  - `coke <-> coca-cola`
  - `fries <-> french fries`
- Add price guard in manual add flow:
  - merge only when `abs(new_price - existing_price) <= 0.50`
- On merge:
  - increment matched item quantity
  - increment matched item version
  - do not create a new row
  - return `200` with `{ merged: true, match_score: ... }`
  - broadcast `ITEM_UPDATED` websocket event
- On no merge:
  - keep existing create behavior (`201`, new row, `ITEM_CREATED`)
  - return `{ merged: false }` in response payload

## Benefits
Reduces duplicate rows in sessions with imported receipts.

Keeps implementation minimal (no schema change, no new service dependency).

Uses existing websocket/UI update paths (`ITEM_UPDATED` / `ITEM_CREATED`) so frontend integration stays simple.

## Failure Scenarios
1. **False positive candidate name**
   Similar names may score high, but price guard prevents most bad merges.

2. **False negative candidate name**
   A true duplicate may not pass threshold and will remain as separate row.
   This is acceptable for first version because behavior is non-destructive.

3. **Concurrent manual adds**
   Two users add near-similar items at same time.
   Row update uses transaction + lock + atomic `F()` increment to avoid lost quantity updates.

## Tradeoffs
`SequenceMatcher` is heuristic and string-based, so it will not understand all semantic synonyms.

Threshold and price delta require practical tuning from real usage.

Scope is intentionally limited to manual add flow; OCR import deduping is out of scope for this change.

## Comments
LGTM