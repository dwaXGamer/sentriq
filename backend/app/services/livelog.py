"""What the scanner is doing right now, line by line. Losing it must never stop a scan."""
import json
import logging

import redis

from app.core.limits import client

log = logging.getLogger("sentriq.livelog")
MAX_LINES = 400


def _key(assessment_id) -> str:
    return f"scanlog:{assessment_id}"


def add(assessment_id, ms: int, area: str, kind: str, text: str) -> None:
    try:
        pipe = client.pipeline()
        pipe.rpush(_key(assessment_id), json.dumps({"ms": ms, "area": area, "kind": kind, "text": text[:300]}))
        pipe.ltrim(_key(assessment_id), 0, MAX_LINES - 1)
        pipe.expire(_key(assessment_id), 86400)
        pipe.execute()
    except redis.RedisError:
        log.warning("live log line lost")


def read(assessment_id) -> list[dict]:
    try:
        return [json.loads(x) for x in client.lrange(_key(assessment_id), 0, -1)]
    except redis.RedisError:
        return []
