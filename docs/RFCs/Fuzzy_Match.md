# RFC: Fuzzy Match for Claim Lookup

Date: March 8, 2026

## Problem
Receipt OCR may import canonical item names (`Coca-Cola`), while users search using shorthand (`Coke`, `Cola`).
The existing claim flow requires exact item selection from the table, which slows down claiming when many items exist.

## Proposed Solution
Add a lightweight fuzzy query-to-item lookup path for claims, while reusing existing lock/race-safe claim logic.

When `POST /api/sessions/{session_id}/claim-by-query/` is called:
1. Validate `username` and `query`.
2. Find the closest matching item in that session with `find_best_match`.
3. If no match above threshold, return `404`.
4. If match exists, claim that item using the same transactional claim flow used by `POST /api/items/{item_id}/claim/`.

Implementation details:
- Reuse helper module: `backend/services/bills/fuzzy.py`
  - `normalize_name(name)`
  - `similarity_score(a, b)`
  - `find_best_match(new_name, existing_items, threshold=0.82)`
- Canonical synonym mapping includes:
  - `coke`, `cola`, `coca-cola` -> `coca cola`
  - `fries`, `french fries` -> `fries`
- New endpoint:
  - `POST /api/sessions/{session_id}/claim-by-query/`
  - body: `{ "username": "...", "query": "..." }`
- Response includes matched metadata:
  - `matched_item_id`
  - `matched_item_name`
  - `match_score`
- Existing manual add-item fuzzy merge remains in place and unchanged.

## Benefits
Allows users to search up items for claiming via the fuzzy item lookup.

## Failure Scenarios
1. **No close match**
   Query does not meet threshold against any session item. API returns `404` and user can claim manually.

2. **Matched item already full**
   Fuzzy lookup succeeds, but claim fails due to existing claim capacity. API returns existing `409` conflict response.

3. **Concurrent claim updates**
   Two users target same matched item. Existing `select_for_update` + claim checks ensure only valid claims succeed.

## Tradeoffs
`SequenceMatcher` is heuristic and may not capture all real-world synonyms.

Threshold tuning is still required as dataset grows.

This RFC keeps fuzzy behavior scoped to claim lookup; it does not redesign claiming UI or replace explicit item-level claim actions.
