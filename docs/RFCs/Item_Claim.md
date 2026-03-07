# RFC: Item Claim&Release via Websocket
Date: Mar 5, 2026

## Problem
Currently, users must refresh the page to see new items and unable to claim the items. This causes UI inconsistency and blocks the group from coordinating bill splits without manual refreshes.

## Proposed Solution
Use Django Channels to maintain a WebSocket connection per session. When an item is added, deleted, claimed, or released, the backend broadcasts an event to all connected clients.
- `ITEM_CREATED` — broadcast when a new item is manually added
- `ITEM_DELETED` — broadcast when an item is removed
- `ITEM_UPDATED` — broadcast when an item is claimed or released
- `MEMBER_JOINED` — broadcast when a new member joins the session

To prevent race conditions on concurrent claims, I will using pessimistic lock for serializes concurrent writes to the DB and Optimistic lock to rejects stale client reads with a 409 and fresh item state.

## Benefits
Real-time updates without page refresh
Prevents UI inconsistency across multiple clients

## Failure Scenarios
1. Two users claim the last slot at same time, SELECT FOR UPDATE serializes the requests. The second request re-reads the claim count after the first commits and receives a 409 with the updated item state.
2. Client has a stale version, the server detects the version mismatch before any write and returns a 409 with the latest item state. The client re-renders.

## Tradeoffs
Using websocket adds an infrastructure dependency and websocket connections are stateful and long-lived, which increases server resource usage compared to pure REST.

## Comments
Shizhen: Looks good to me. I think websocket can significantly improve the interactive experience.
