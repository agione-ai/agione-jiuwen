"""Fixed, read-only AGIOne interfaces (no model invocations)."""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timezone
from decimal import Decimal, localcontext
import hashlib
import hmac
import json
import re
import time

import httpx

from .agione_secrets import valid_key, valid_pair
from .agione_sites import API, normalize

CATALOG_PATH = API + '/v1/models'
QUOTA_PATH = '/hyperone/financial/api/finance/v1/member-quotas/mine/query-overview'
KEY_USAGE_PATH = API + '/v1/key/usage'
SQUARE_PATH = '/hyperone/xapi/v2/models/square/'


def _endpoint(origin, path):
    if not isinstance(origin, str) or normalize(origin) != origin:
        raise ApiError('invalid_site')
    return origin + path
QUOTA_BODY = b'{"pageIndex":1,"pageSize":1}'
MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./:\-+@]{0,319}")
DECIMAL = re.compile(r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]{1,2})?")


class ApiError(Exception):
    """Known, non-sensitive error code, never an upstream body or URL supplied by a caller."""


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _reject_constant(_):
    raise ValueError("nonstandard number")


def _status(code):
    if type(code) is not int:
        return None
    return {401: 'authentication_rejected', 403: 'not_permitted', 404: 'route_unavailable',
            405: 'route_unavailable', 408: 'timed_out', 409: 'credential_conflict',
            429: 'rate_limited', 501: 'route_unavailable', 504: 'timed_out'}.get(code)


async def _request(method, url, headers, *, max_bytes, content=None, params=None, transport=None, deadline=10):
    try:
        async with asyncio.timeout(deadline):
            async with httpx.AsyncClient(timeout=8.0, follow_redirects=False, trust_env=False,
                                         transport=transport) as client:
                async with client.stream(method, url, headers={"Accept": "application/json",
                                         "Accept-Encoding": "identity", **headers}, content=content, params=params) as response:
                    if response.is_redirect:
                        raise ApiError("unexpected_redirect")
                    if response.status_code != 200:
                        raise ApiError(_status(response.status_code) or "service_unavailable")
                    mime = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                    if mime != "application/json" or response.headers.get("content-encoding", "identity").lower() != "identity":
                        raise ApiError("invalid_response")
                    body = bytearray()
                    async for chunk in response.aiter_bytes(64 * 1024):
                        if len(body) + len(chunk) > max_bytes:
                            raise ApiError("invalid_response")
                        body.extend(chunk)
                    return json.loads(body, parse_float=Decimal, parse_constant=_reject_constant,
                                      object_pairs_hook=_object)
    except (TimeoutError, httpx.TimeoutException):
        raise ApiError("timed_out") from None
    except httpx.HTTPError:
        raise ApiError("network_error") from None
    except (ValueError, ArithmeticError, RecursionError):
        raise ApiError("invalid_response") from None


def valid_model_id(value):
    return (isinstance(value, str) and MODEL_ID.fullmatch(value) is not None
            and value.lower() not in {"null", "undefined"})


def _text_io(item):
    value = item.get("architecture")
    if not isinstance(value, dict):
        return None
    sides = (value.get("input_modalities"), value.get("output_modalities"))
    if any(not isinstance(side, list) or not side or any(not isinstance(s, str) for s in side) for side in sides):
        return None
    return all("text" in side for side in sides)


async def models(key, origin, *, transport=None, redact=()):
    if not valid_key(key):
        raise ApiError('missing_model_key')
    body = await _request('GET', _endpoint(origin, CATALOG_PATH), {'Authorization': 'Bearer ' + key},
                          max_bytes=2 * 1024 * 1024, transport=transport)
    if not isinstance(body, dict) or body.get("object") != "list" or not isinstance(body.get("data"), list):
        raise ApiError("invalid_response")
    if len(body["data"]) > 4096:
        raise ApiError("invalid_response")
    rows = {}
    omitted = 0
    for item in body["data"]:
        if not isinstance(item, dict) or item.get("object") != "model":
            raise ApiError("invalid_response")
        model_id = item.get("id")
        if not isinstance(model_id, str) or not model_id:
            raise ApiError("invalid_response")
        if not valid_model_id(model_id) or any(secret and secret in model_id for secret in (key, *redact)):
            omitted += 1
            continue
        cap = item.get("capabilities")
        tools = cap.get("tools") if isinstance(cap, dict) else None
        row = {'model_id': model_id, 'text_to_text': _text_io(item),
               'tool_calling': tools if type(tools) is bool else None}
        for field in ('name', 'display_name'):
            name = item.get(field)
            if (isinstance(name, str) and 0 < len(name.strip()) <= 160 and name.isprintable()
                    and not any(secret and secret in name for secret in (key, *redact))):
                row['display_name'] = name.strip()
                break
        if model_id in rows and rows[model_id] != row:
            raise ApiError("invalid_response")
        rows[model_id] = row
    return dict(status='ok', omitted_nonstandard_ids=omitted,
                models=[row for _, row in sorted(rows.items())])


def _decimal(value):
    if type(value) not in (str, int, Decimal):
        raise ApiError("invalid_response")
    text = str(value)
    if len(text) > 64 or DECIMAL.fullmatch(text) is None:
        raise ApiError("invalid_response")
    number = Decimal(text).normalize()
    if number and (number.adjusted() >= 24 or number.as_tuple().exponent < -24):
        raise ApiError("invalid_response")
    return number


def _plain(value):
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _day(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def signed_headers(method, content, ak, sk, timestamp):
    message = method.encode('ascii') + content + timestamp.encode('ascii') + ak.encode('ascii') + sk.encode('ascii')
    signature = hmac.new(sk.encode('ascii'), message, hashlib.sha256).hexdigest()
    return {'x-request-verify-type': 'HmacSHA256', 'x-request-access-key': ak,
            'x-request-timestamp': timestamp, 'x-request-sign': signature}


def quota_headers(ak, sk, timestamp):
    return {'Content-Type': 'application/json', **signed_headers('POST', QUOTA_BODY, ak, sk, timestamp)}


async def credits(ak, sk, origin, *, transport=None, now_ms=None):
    if not valid_pair(ak, sk):
        raise ApiError("missing_system_pair")
    timestamp = str(time.time_ns() // 1_000_000 if now_ms is None else now_ms)
    document = await _request('POST', _endpoint(origin, QUOTA_PATH), quota_headers(ak, sk, timestamp), content=QUOTA_BODY,
                              max_bytes=256 * 1024, transport=transport)
    if not isinstance(document, dict):
        raise ApiError("invalid_response")
    status = document.get("status")
    if type(status) is not int or status != 200:
        raise ApiError(_status(status) or "invalid_response")
    result = document.get("result")
    page = result.get("page") if isinstance(result, dict) else None
    rows = page.get("data") if isinstance(page, dict) else None
    if not isinstance(rows, list) or len(rows) > 1:
        raise ApiError("invalid_response")
    source = "AGIOne 当前凭据所属成员的消费额度，不是租户账户余额。"
    if not rows:
        return {"status": "no_quota_record", "source": source}
    row = rows[0]
    quota = row.get("quota") if isinstance(row, dict) else None
    # The personal quota UI and the Harness reference treat absent or null
    # grantedQuota as unlimited. An absent usedQuota is not a usage value.
    if not isinstance(quota, dict) or 'usedQuota' not in quota:
        raise ApiError("invalid_response")
    with localcontext() as context:
        context.prec = 64
        used = _decimal(quota.get("usedQuota"))
        raw_grant = quota.get("grantedQuota")
        grant = None if raw_grant is None else _decimal(raw_grant)
        remaining = None if grant is None else max(Decimal(0), grant - used)
        output = {"status": "ok", "source": source, "unit": "credits", "used": _plain(used),
                  "quota_limit": None if grant is None else _plain(grant),
                  "remaining": None if remaining is None else _plain(remaining),
                  "unlimited": grant is None,
                  "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    start, end = _day(row.get("currentWindowStart")), _day(row.get("currentWindowEnd"))
    if start and end and start <= end:
        output["period"] = {"start": start.isoformat(), "end": end.isoformat()}
    return output
