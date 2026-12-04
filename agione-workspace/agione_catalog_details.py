"""Read-only model Key quota and exact-release protocol projections."""
import asyncio
from datetime import datetime
from decimal import Decimal, InvalidOperation
import re
import time

from .agione_api import (ApiError, KEY_USAGE_PATH, SQUARE_PATH, _endpoint, _request,
                         _status, models, signed_headers)
from .agione_secrets import valid_key, valid_pair

QUOTA_STATES = {'UNAVAILABLE', 'EXHAUSTED', 'OVERDRAFT_IN_USE', 'WARNING', 'NORMAL', 'UNLIMITED'}
CYCLES = {'DAILY', 'WEEKLY', 'MONTHLY', 'QUARTERLY', 'YEARLY', 'NONE'}
CURRENCIES = {'CREDITS', 'CREDIT', 'CNY', 'USD'}
ALERTS = {'NORMAL', 'LOW', 'CRITICAL', 'EMPTY'}
EXACT_ID = re.compile(r'[A-Za-z0-9_.:\-]+(?:/[A-Za-z0-9_.:\-]+)*', re.ASCII)
NUMERIC_ID = re.compile(r'[0-9]{1,24}', re.ASCII)
AMOUNT = re.compile(r'-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]{1,2})?', re.ASCII)
UTC = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,9})?Z', re.ASCII)
PROTOCOLS = {'openai/chat_completions', 'openai/responses'}
BATCH_LIMIT = 16


def _amount(value, *, signed=False, nullable=False):
    if value is None and nullable:
        return None
    if type(value) not in (str, int, Decimal):
        raise ApiError('invalid_response')
    text = str(value)
    if len(text) > 130 or not AMOUNT.fullmatch(text) or (text.startswith('-') and not signed):
        raise ApiError('invalid_response')
    number = Decimal(text)
    if number == 0:
        return '0'
    if number.adjusted() >= 64 or number.adjusted() < -64:
        raise ApiError('invalid_response')
    raw = format(number, 'f')
    plain = raw.rstrip('0').rstrip('.') if '.' in raw else raw
    if len(plain.partition('.')[2]) > 64:
        raise ApiError('invalid_response')
    return plain


def _timestamp(value, *, nullable=False):
    if value is None and nullable:
        return None
    if not isinstance(value, str) or not UTC.fullmatch(value):
        raise ApiError('invalid_response')
    try:
        datetime.fromisoformat(value)
    except ValueError:
        raise ApiError('invalid_response') from None
    return value


def _one_of(value, allowed):
    return isinstance(value, str) and value in allowed


def _balance(value):
    if not isinstance(value, dict) or value.get('fetchStatus') not in ('OK', 'FAILED'):
        return None
    try:
        if (value['fetchStatus'] != 'OK' or not _one_of(value.get('currency'), CURRENCIES)
                or not _one_of(value.get('alertLevel'), ALERTS)):
            raise ApiError('invalid_response')
        return {'fetch_status': 'OK', 'currency': value['currency'], 'alert_level': value['alertLevel'],
                'balance': _amount(value.get('balance'), signed=True), 'as_of': _timestamp(value.get('asOf'))}
    except (ApiError, InvalidOperation):
        return {'fetch_status': 'FAILED'}


def project_key_usage(body):
    if not isinstance(body, dict) or body.get('unit') != 'CREDITS' or body.get('keyType') not in ('PROJECT', 'PERSONAL'):
        raise ApiError('invalid_response')
    kind = body['keyType']
    allowed = ('KEY', 'PROJECT' if kind == 'PROJECT' else 'MEMBER')
    quo = body.get('quota')
    if not isinstance(quo, dict) or not _one_of(quo.get('status'), QUOTA_STATES):
        raise ApiError('invalid_response')
    raw_layers, limiting = quo.get('layers'), quo.get('limitingLayers')
    if (not isinstance(raw_layers, list) or not 1 <= len(raw_layers) <= 2 or not isinstance(limiting, list)
            or len(limiting) > 2 or any(not _one_of(t, allowed) for t in limiting)):
        raise ApiError('invalid_response')
    remaining = _amount(quo.get('effectiveRemaining'), nullable=True)
    if (remaining is None) != (quo['status'] == 'UNLIMITED'):
        raise ApiError('invalid_response')
    layers = []
    for layer in raw_layers:
        if (not isinstance(layer, dict) or not _one_of(layer.get('type'), allowed)
                or not _one_of(layer.get('status'), QUOTA_STATES)):
            raise ApiError('invalid_response')
        cycle = layer.get('resetCycle')
        layers.append({'type': layer['type'], 'status': layer['status'], 'used': _amount(layer.get('used')),
                       'configured_limit': _amount(layer.get('configuredLimit'), nullable=True),
                       'hard_limit': _amount(layer.get('hardLimit'), nullable=True),
                       'remaining': _amount(layer.get('remainingToStop'), nullable=True),
                       'reset_cycle': cycle if _one_of(cycle, CYCLES) else None,
                       'period_started_at': _timestamp(layer.get('periodStartedAt'), nullable=True),
                       'next_reset_at': _timestamp(layer.get('nextResetAt'), nullable=True)})
    types = {layer['type'] for layer in layers}
    if (len(types) != len(layers) or 'KEY' not in types or (kind == 'PROJECT' and len(types) != 2)
            or len(set(limiting)) != len(limiting) or not set(limiting) <= types):
        raise ApiError('invalid_response')
    return {'key_type': kind, 'as_of': _timestamp(body.get('asOf')), 'status': quo['status'],
            'effective_remaining': remaining, 'limiting_layers': limiting, 'layers': layers,
            'tenant_balance': _balance(body.get('tenantBalance')) if kind == 'PERSONAL' else None}


async def key_usage(key, origin, *, transport=None):
    if not valid_key(key):
        raise ApiError('missing_model_key')
    body = await _request('GET', _endpoint(origin, KEY_USAGE_PATH), {'Authorization': 'Bearer ' + key},
                          max_bytes=64 * 1024, transport=transport, deadline=5)
    return project_key_usage(body)


def valid_selection(value):
    return (isinstance(value, list) and 1 <= len(value) <= BATCH_LIMIT
            and all(isinstance(v, str) and len(v) <= 256 and EXACT_ID.fullmatch(v) and not v.isdecimal()
                    and not {'.', '..'}.intersection(v.split('/')) for v in value)
            and len(set(value)) == len(value))


async def _square(origin, op, params, transport, pair=None):
    headers = {}
    if pair:
        ak, sk = pair
        signed_query = ''.join(f'{k}={v}' for k, v in sorted(params.items())).encode('ascii')
        headers = signed_headers('GET', signed_query, ak, sk, str(time.time_ns() // 1_000_000))
    value = await _request('GET', _endpoint(origin, SQUARE_PATH + op), headers,
                           params=params, max_bytes=1024 * 1024, transport=transport)
    if not isinstance(value, dict) or type(value.get('status')) is not int:
        raise ApiError('invalid_response')
    if value['status'] != 200:
        raise ApiError(_status(value['status']) or 'service_unavailable')
    return value.get('result')


def _numeric_id(value):
    return isinstance(value, str) and NUMERIC_ID.fullmatch(value)


async def _first(origin, exact, query, transport, pair=None):
    row = await _square(origin, 'model-protocol', {'id': query}, transport, pair)
    if not isinstance(row, dict) or row.get('platformModelId') != exact:
        return {'model_id': exact, 'status': 'unknown'}
    protocols = row.get('protocols')
    first = protocols[0] if isinstance(protocols, list) and protocols else None
    protocol = first.get('protocolId') if isinstance(first, dict) else None
    if not isinstance(protocol, str) or not protocol:
        return {'model_id': exact, 'status': 'unknown'}
    if protocol in PROTOCOLS and type(row.get('isAsync')) is int and row['isAsync'] == 0:
        return {'model_id': exact, 'status': 'verified', 'protocol': protocol}
    return {'model_id': exact, 'status': 'unsupported'}


async def protocol_details(ids, key, origin, *, pair=None, transport=None, redact=()):
    if not valid_selection(ids):
        raise ApiError('invalid_model_selection')
    if pair is not None and not valid_pair(*pair):
        raise ApiError('missing_system_pair')
    try:
        async with asyncio.timeout(10):
            # Recheck the Key's exact authorized model rows before any public or signed detail read.
            directory = await models(key, origin, transport=transport, redact=redact)
            visible = {r['model_id'] for r in directory['models']}
            if not set(ids) <= visible:
                raise ApiError('selection_not_visible')
            if pair:
                return [await _first(origin, exact, exact, transport, pair) for exact in ids]
            catalog = await _square(origin, 'list', {}, transport)
            if not isinstance(catalog, list):
                raise ApiError('invalid_response')
            families = [(r['metaModelUid'], r['id']) for r in catalog if isinstance(r, dict)
                        and _numeric_id(r.get('id')) and isinstance(r.get('metaModelUid'), str)
                        and len(r['metaModelUid']) <= 256 and EXACT_ID.fullmatch(r['metaModelUid'])]
            family_cache, results = {}, []
            for exact in ids:
                matched = [fid for uid, fid in families if uid == exact or exact.startswith(uid + '/')]
                fallback = {'model_id': exact, 'status': 'unknown'}
                if len(matched) != 1:
                    results.append(fallback)
                    continue
                fid, = matched
                if fid not in family_cache:
                    family_cache[fid] = await _square(origin, 'model-list', {'metaModelId': fid}, transport)
                rows = family_cache[fid]
                if not isinstance(rows, list):
                    raise ApiError('invalid_response')
                candidates = [r['modelsId'] for r in rows if isinstance(r, dict) and r.get('platformModelId') == exact
                              and _numeric_id(r.get('modelsId')) and type(r.get('isPublic')) is int and r['isPublic'] == 1
                              and type(r.get('publicAccessMode')) is int and r['publicAccessMode'] == 0
                              and r.get('accessRestricted') is False]
                results.append(await _first(origin, exact, candidates[0], transport) if len(candidates) == 1 else fallback)
            return results
    except TimeoutError:
        raise ApiError('timed_out') from None
