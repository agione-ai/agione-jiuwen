"""WorkSwarm 0.2.9 V1 application plugin. No agent or model execution."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import ipaddress
import json
import os
from urllib.parse import urlsplit

from starlette.websockets import WebSocketDisconnect

from agent_gateway.extensions.sdk.application_plugin import (
    ApplicationPluginExtension, FrontendContribution, WebSocketRouteContribution,
)

from . import agione_api, agione_catalog_details, agione_secrets, agione_sites

PLUGIN_ID = "agione-workspace"
SOCKET_PATH = "/ws/agione-workspace/v1"
MAX_REQUEST_BYTES = 8192  # Up to sixteen bounded model IDs plus the site binding.
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
OPERATIONS = {
    'status': set(), 'site_select': {'site', 'origin'},
    'models_refresh': {'origin'}, 'credits_refresh': {'origin'}, 'key_usage': {'origin'},
    'model_save': {'origin', 'key'}, 'system_save': {'origin', 'ak', 'sk'},
    'model_remove': {'origin'}, 'system_remove': {'origin'},
    'protocols': {'origin', 'ids', 'signed'},
}


def _connections(current):
    return {'model': bool(current['model_key']), 'system': bool(current['ak'])}


def _port(value):
    if value is None or not value.isascii() or not value.isdecimal() or len(value) > 5:
        return None
    port = int(value)
    return port if 1 <= port <= 65535 and str(port) == value else None


def _same_local_origin(websocket):
    # For desktop, Electron gives the Gateway both ports. Its Web process
    # rewrites Host to WEB_PORT and preserves the browser's Origin. Neither
    # forwarded headers nor arbitrary loopback ports may extend this pair.
    try:
        if websocket.client is None or not ipaddress.ip_address(websocket.client.host).is_loopback:
            return False
        if websocket.headers.getlist("sec-fetch-site") not in ([], ["same-origin"]):
            return False
        if len(websocket.headers.getlist("host")) != 1:
            return False
        url = urlsplit(str(websocket.url))
        front = os.environ.get("FRONTEND_PORT")
        gateway = os.environ.get("WEB_PORT")
        if front is not None or gateway is not None:
            front_port, gateway_port = _port(front), _port(gateway)
            if front_port is None or gateway_port is None:
                return False
            if url.scheme != "ws" or url.netloc != f"127.0.0.1:{gateway_port}":
                return False
            expected = f"http://127.0.0.1:{front_port}"
        else:
            # Source-mode same-origin fixture, with neither desktop port set.
            schemes = {"ws": "http", "wss": "https"}
            if url.scheme not in schemes or url.hostname not in LOCAL_HOSTS or url.username is not None:
                return False
            _ = url.port  # Reject a malformed port rather than comparing it as text.
            expected = f"{schemes[url.scheme]}://{url.netloc.lower()}"
        return websocket.headers.getlist("origin") == [expected]
    except ValueError:
        return False


def _request(text):
    if not isinstance(text, str) or len(text.encode("utf-8")) > MAX_REQUEST_BYTES:
        raise ValueError("invalid request")

    def unique(pairs):
        result = dict(pairs)
        if len(pairs) != len(result):
            raise ValueError("duplicate field")
        return result

    payload = json.loads(text, object_pairs_hook=unique)
    action = payload.get("action") if isinstance(payload, dict) else None
    if not isinstance(action, str) or action not in OPERATIONS or set(payload) != OPERATIONS[action] | {"action"}:
        raise ValueError("invalid fields")
    return action, payload


class AGIOneWorkspace(ApplicationPluginExtension):
    plugin_id = PLUGIN_ID

    def __init__(self):
        super().__init__()
        self._active = asyncio.Lock()
        self._transport = None  # Only the isolated test harness injects a mock transport.

    async def initialize(self, config):
        del config

    async def shutdown(self):
        pass

    def frontend_contributions(self):
        return (FrontendContribution(id=PLUGIN_ID + "-page", nav_key="app:" + PLUGIN_ID,
                                     title="AGIOne", render_mode="iframe", entrypoint="index.html",
                                     position=98),)

    def websocket_routes(self):
        return (WebSocketRouteContribution(SOCKET_PATH, self.rpc, check_origin=True),)

    async def rpc(self, websocket):
        if not _same_local_origin(websocket):
            await websocket.close(code=1008, reason="Local same-origin application only")
            return
        await websocket.accept()
        try:
            async with asyncio.timeout(3):
                text = await websocket.receive_text()
            action, payload = _request(text)
            del text
            if self._active.locked():
                result = {"ok": False, "code": "busy"}
            else:
                async with self._active:
                    result = await self._dispatch(action, payload)
            await websocket.send_json(result)
        except WebSocketDisconnect:
            return
        except (KeyError, ValueError, TypeError, TimeoutError, RecursionError):
            await websocket.send_json({"ok": False, "code": "invalid_request"})
        finally:
            try:
                await websocket.close()
            except (RuntimeError, WebSocketDisconnect):
                pass

    async def _dispatch(self, action, payload):
        try:
            origin = agione_sites.load()
            if action != 'status' and payload.get('origin') != origin:
                return {'ok': False, 'code': 'site_changed'}
            if action == 'site_select':
                target = agione_sites.normalize(payload.get('site'))
                if target is None:
                    return {'ok': False, 'code': 'invalid_site'}
                target_connections = _connections(agione_secrets.load_credentials(target))
                if target != origin:
                    agione_sites.save(target)
                return {'ok': True, 'site': target, 'connections': target_connections}
            current = agione_secrets.load_credentials(origin)
            connections = _connections(current)
            if action == 'status':
                return {'ok': True, 'site': origin, 'connections': connections}
            if action == "model_remove" or action == "system_remove":
                if action == "model_remove":
                    current["model_key"] = ""
                    connections["model"] = False
                else:
                    current.update(ak="", sk="")
                    connections["system"] = False
                if any(connections.values()):
                    agione_secrets.save_credentials(current, origin)
                else:
                    agione_secrets.remove_credential_file(origin)
                return {'ok': True, 'site': origin, 'connections': connections}
            if action == "model_save" or action == "models_refresh":
                candidate = payload.get("key") if action == "model_save" else current["model_key"]
                if not agione_secrets.valid_key(candidate):
                    return {"ok": False, "code": "invalid_model_key" if action == "model_save" else "missing_model_key"}
                # AGIOne can issue both kinds of access key with an ak- prefix.
                # Reject a signing secret or a known local system AK, not the prefix.
                if candidate.lower().startswith("sk-") or candidate == current["ak"]:
                    return {"ok": False, "code": "not_a_model_key"}
                result = await agione_api.models(candidate, origin, transport=self._transport,
                                                 redact=tuple(current.values()))
                if action == "model_save":
                    current["model_key"] = candidate
                    agione_secrets.save_credentials(current, origin)
                    connections['model'] = True
            elif action == 'key_usage':
                result = await agione_catalog_details.key_usage(current['model_key'], origin, transport=self._transport)
            elif action == 'protocols':
                if type(payload.get('signed')) is not bool:
                    return {'ok': False, 'code': 'invalid_request'}
                pair = (current['ak'], current['sk']) if payload['signed'] else None
                result = await agione_catalog_details.protocol_details(payload.get('ids'), current['model_key'], origin,
                                                                       pair=pair, transport=self._transport,
                                                                       redact=tuple(current.values()))
            elif action == 'system_save' or action == 'credits_refresh':
                ak, sk = (payload.get("ak"), payload.get("sk")) if action == "system_save" else (current["ak"], current["sk"])
                if not agione_secrets.valid_pair(ak, sk):
                    if action != "system_save":
                        return {"ok": False, "code": "missing_system_pair"}
                    ak_ok = agione_secrets.valid_system_ak(ak)
                    sk_ok = agione_secrets.valid_system_sk(sk)
                    code = "invalid_system_sk" if ak_ok else "invalid_system_ak" if sk_ok else "invalid_system_pair"
                    return {"ok": False, "code": code}
                if ak == current["model_key"]:
                    return {"ok": False, "code": "model_key_in_system_form"}
                result = await agione_api.credits(ak, sk, origin, transport=self._transport)
                if action == "system_save":
                    if result["status"] == "no_quota_record":
                        return {"ok": False, "code": "no_quota_record"}
                    current.update(ak=ak, sk=sk)
                    agione_secrets.save_credentials(current, origin)
                    connections["system"] = True
            else:
                return {"ok": False, "code": "invalid_request"}
            return {"ok": True, "site": origin, "connections": connections, "data": result,
                    "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        except agione_api.ApiError as exc:
            return {"ok": False, "code": exc.args[0]}
        except agione_secrets.SecretStoreError as exc:
            return {'ok': False, 'code': ('site_store_unavailable' if exc.args == ('site_store_unavailable',)
                                         else 'credential_store_unavailable')}
        except OSError:
            return {'ok': False, 'code': 'credential_store_unavailable'}
        except Exception:
            # Never emit an exception body: vendor clients may attach headers to errors.
            return {"ok": False, "code": "unexpected_error"}


async def register_extensions(registry):
    plugin = AGIOneWorkspace()
    registry.register_application_plugin(plugin)
    return plugin
