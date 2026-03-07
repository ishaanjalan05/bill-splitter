# RFC: Distributed Receipt Processing

Date: March 6, 2026

## Problem
Receipt processing can be slow due to OCR and parsing. If processed synchronously, requests can block the server, violating the requirement that receipt imports must run in the background. We need a design that allows upload operations to return results immediately while processing is asynchronous, and the UI should display progress without requiring manual refresh.

## Proposed Solution
Use a distributed job architecture based on Redis and background worker processes.

When a user uploads a receipt, the server saves the file, creates a `ReceiptJob` object, and pushes the job ID to a Redis queue. The background worker process the jobs in the queue and performs receipt parsing.

Handling Event Updates for Job Status:

- `QUEUED` — Job created and waiting in Redis

- `PROCESSING` — Worker process is parsing receipts

- `COMPLETED` — Bill items successfully imported

- `FAILED` — Parsing error

The frontend uses GraphQL to poll the session status to observe job progress and automatically refreshes bill items upon completion.

## Benefits
Backend processing avoids blocking request paths and maintains server responsiveness.

Users can observe receipt processing progress, imported bill items automatically display without refreshing the page.

## Failure Scenarios
1. During upload verification, unsupported file types will be rejected, and the frontend immediately displays an error message.

2. If the worker process encounters a parsing error, the job status is marked as `FAILED`, the error message is stored, and the UI displays failure feedback.

3. If the worker process is not running, the job status remains `QUEUED`, and the UI displays a waiting state.

## Tradeoffs
Using Redis and background workers increases infrastructure complexity compared to synchronous processing. Furthermore, the system relies on polling to obtain job progress instead of using WebSocket streaming, which requires further improvement. Meanwhile, the current work is a mock work, not a real receipt identification process.

## Comments
LGTM
