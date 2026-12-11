"""Preserved V1 read-only AGIOne operations and verified local config writes."""
from datetime import datetime, timezone
from . import agione_api, agione_catalog_details, agione_secrets, agione_sites


def _connections(current):
    return {'model': bool(current['model_key']), 'system': bool(current['ak'])}



class Service:
    def __init__(self, transport=None):
        self._transport = transport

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
