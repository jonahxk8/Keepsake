"""One resilient JSON-over-HTTP helper for Quran.com and Aladhan.

Bounded retries with exponential backoff on transient failures
(network errors, timeouts, HTTP 429/5xx). Permanent failures
(4xx other than 429, non-JSON, non-object JSON) return None
immediately. Nothing is ever fabricated: None means "the API did
not answer", and callers say so honestly.

The opener and sleep functions are injectable so tests never touch
the network.
"""

from __future__ import annotations

import asyncio
import http.client
import json
import random
import urllib.error
import urllib.request

USER_AGENT = "Keepsake/10.0"


def _default_opener(url: str, timeout: float):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read(), dict(resp.headers.items())


def _retry_after(headers) -> float | None:
    """Server-provided Retry-After (seconds), capped. We respect
    the header instead of hardcoding any provider's limits."""
    if not headers:
        return None
    raw = None
    for key, value in dict(headers).items():
        if key.lower() == "retry-after":
            raw = value
            break
    try:
        return min(max(float(raw), 0.0), 60.0) if raw is not None else None
    except (TypeError, ValueError):
        return None


async def fetch_json(url: str, *, timeout: float = 15.0, retries: int = 2,
                     opener=None, sleep=None) -> dict | None:
    opener = opener or _default_opener
    sleep = sleep or asyncio.sleep
    delay = 0.5
    for attempt in range(retries + 1):
        headers = None
        try:
            result = await asyncio.to_thread(opener, url, timeout)
            status, body = result[0], result[1]
            headers = result[2] if len(result) > 2 else None
        except urllib.error.HTTPError as exc:
            status, body = exc.code, b""
            headers = dict(exc.headers.items()) if exc.headers else None
        except (urllib.error.URLError, TimeoutError, OSError,
                http.client.HTTPException):
            status, body = None, b""
        if status is not None and 200 <= status < 300:
            try:
                payload = json.loads(body.decode("utf-8"))
            except (ValueError, UnicodeDecodeError, AttributeError):
                return None
            return payload if isinstance(payload, dict) else None
        transient = status is None or status == 429 or (status is not None and status >= 500)
        if not transient or attempt >= retries:
            return None
        wait = _retry_after(headers)
        if wait is None:
            wait = delay + random.uniform(0, delay / 2)  # jittered backoff
        await sleep(wait)
        delay *= 2
    return None


async def fetch_bytes(url: str, *, timeout: float = 15.0, retries: int = 1,
                      max_bytes: int = 8 * 1024 * 1024, opener=None,
                      sleep=None) -> bytes | None:
    """Download a file (recitation audio, album photos) with a hard
    size cap. None on any failure or oversize — never partial data
    presented as the whole file."""
    if not url or not str(url).startswith(("https://", "http://")):
        return None
    opener = opener or _default_opener
    sleep = sleep or asyncio.sleep
    delay = 0.5
    for attempt in range(retries + 1):
        headers = None
        try:
            result = await asyncio.to_thread(opener, url, timeout)
            status, body = result[0], result[1]
            headers = result[2] if len(result) > 2 else None
        except urllib.error.HTTPError as exc:
            status, body = exc.code, b""
            headers = dict(exc.headers.items()) if exc.headers else None
        except (urllib.error.URLError, TimeoutError, OSError,
                http.client.HTTPException):
            status, body = None, b""
        if status is not None and 200 <= status < 300:
            if body and len(body) <= max_bytes:
                return bytes(body)
            return None
        transient = status is None or status == 429 or (status is not None and status >= 500)
        if not transient or attempt >= retries:
            return None
        wait = _retry_after(headers)
        await sleep(wait if wait is not None else delay)
        delay *= 2
    return None
