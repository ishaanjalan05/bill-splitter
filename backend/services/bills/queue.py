import os
from uuid import UUID

import redis


RECEIPT_JOB_QUEUE = "receipt_jobs"


def _redis_client() -> redis.Redis:
	return redis.Redis(
		host=os.getenv("REDIS_HOST", "localhost"),
		port=int(os.getenv("REDIS_PORT", 6379)),
		db=int(os.getenv("REDIS_DB", 0)),
		decode_responses=True,
	)


def enqueue_receipt_job(job_id: UUID | str) -> int:
	return int(_redis_client().rpush(RECEIPT_JOB_QUEUE, str(job_id)))


def dequeue_receipt_job(timeout: int = 0) -> str | None:
	result = _redis_client().blpop(RECEIPT_JOB_QUEUE, timeout=timeout)
	if not result:
		return None
	_, job_id = result
	return job_id
