# RFC: Real OCR Worker with Realtime Job Events

Date: March 7, 2026

## Problem
The current receipt flow only supports mock OCR behavior and polling. This blocks us from validating real receipt extraction quality and also delays UI feedback for job status updates.

## Proposed Solution
Integrate a real OCR provider path using `tesseract.js` while keeping `mock` as fallback for local testing. The backend worker reads OCR text, parses line items, and writes parsed items into `BillItem`.

The scope of this RFC is backend Level 3 receipt pipeline only: OCR provider integration, parsing in worker, receipt job status/progress updates, and websocket emission from worker.

For progress tracking, standardize `ReceiptJob` progress as 4 steps:

- `QUEUED` — Job accepted and pushed to Redis queue (`0/4`)
- `PROCESSING` — Worker started and OCR/parsing in progress (`1-3/4`)
- `COMPLETED` — All parsed items imported (`4/4`)
- `FAILED` — OCR/parsing/import failed

For realtime updates, backend broadcasts websocket job events to the session channel:

- `JOB_QUEUED`
- `JOB_PROGRESS`
- `JOB_COMPLETED`
- `JOB_FAILED`

## Benefits
Real OCR can now be tested with actual receipt images instead of only mocked text behavior.

Frontend can react immediately to receipt job lifecycle updates without polling-only UX.

## Failure Scenarios
1. OCR provider fails on invalid image input or missing runtime dependency, then job is marked `FAILED` with error message.

2. OCR text quality is noisy and parser extracts imperfect item names/prices, but job still completes and preserves visible output for user correction.

3. Worker process is offline, job remains in `QUEUED` state and frontend keeps waiting indicator.

## Tradeoffs
Using `tesseract.js` means we now need Node setup in addition to Python, so the local setup is a bit heavier.
OCR output can still be messy on some receipts, so imported item names/prices may need manual cleanup.

## Comments
LGTM
