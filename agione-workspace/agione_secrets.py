"""Windows current-user DPAPI storage for the WorkSwarm workspace application."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

MAX_BYTES = 16 * 1024
MODEL_KEY = re.compile(r"[\x21-\x7e]{1,512}", re.ASCII)
SYSTEM_AK = re.compile(r"ak-[a-z0-9_-]{8,125}", re.IGNORECASE | re.ASCII)
SYSTEM_SK = re.compile(r"sk-[a-z0-9_-]{8,125}", re.IGNORECASE | re.ASCII)


class SecretStoreError(Exception):
    pass


def valid_key(value):
    return isinstance(value, str) and MODEL_KEY.fullmatch(value) is not None


def valid_system_ak(value):
    return isinstance(value, str) and SYSTEM_AK.fullmatch(value) is not None


def valid_system_sk(value):
    return isinstance(value, str) and SYSTEM_SK.fullmatch(value) is not None


def valid_pair(ak, sk):
    return valid_system_ak(ak) and valid_system_sk(sk)


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


def credential_root():
    directory = os.environ.get("LOCALAPPDATA") if os.name == "nt" else None
    if not directory or not Path(directory).is_absolute():
        raise SecretStoreError("unsupported_local_profile")
    return Path(directory) / "AGIOne-WorkSwarm-Workspace"


def _path(origin):
    root = credential_root()
    if origin == 'https://agione.pro':
        return root / 'credentials.v1.dpapi'
    digest = sha256(origin.encode('ascii')).hexdigest()
    return root / f'credentials.site-{digest}.v1.dpapi'


def _dpapi(data: bytes, *, protect: bool) -> bytes:
    raw = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source = _Blob(len(data), raw)
    output = _Blob()
    # Current Windows user only, never use CRYPTPROTECT_LOCAL_MACHINE.
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    function = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    arg2_type = wintypes.LPCWSTR if protect else ctypes.POINTER(wintypes.LPWSTR)
    function.argtypes = [ctypes.POINTER(_Blob), arg2_type, ctypes.POINTER(_Blob),
                         ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_Blob)]
    function.restype = wintypes.BOOL
    free = ctypes.WinDLL("kernel32").LocalFree
    free.argtypes = [ctypes.c_void_p]
    free.restype = ctypes.c_void_p
    try:
        if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
            raise SecretStoreError("credential_store_unavailable")
        if not 0 < output.cbData <= MAX_BYTES:
            raise SecretStoreError("credential_store_unavailable")
        return ctypes.string_at(output.pbData, output.cbData)
    finally:
        ctypes.memset(raw, 0, len(raw))
        if output.pbData:
            ctypes.memset(output.pbData, 0, output.cbData)
            free(output.pbData)


def _decode(data):
    parsed = json.loads(data.decode("utf-8"))
    if not isinstance(parsed, dict) or set(parsed) != {"model_key", "ak", "sk"}:
        raise SecretStoreError("credential_store_unavailable")
    key, ak, sk = parsed["model_key"], parsed["ak"], parsed["sk"]
    if not (key == "" or valid_key(key)) or not ((ak == "" and sk == "") or valid_pair(ak, sk)):
        raise SecretStoreError("credential_store_unavailable")
    return parsed


def load_credentials(origin):
    """Read only the selected origin inside the current OS account."""
    path = _path(origin)
    try:
        with path.open("rb") as stream:
            blob = stream.read(MAX_BYTES + 1)
    except FileNotFoundError:
        return {"model_key": "", "ak": "", "sk": ""}
    except OSError:
        raise SecretStoreError("credential_store_unavailable") from None
    try:
        if not 0 < len(blob) <= MAX_BYTES:
            raise SecretStoreError("credential_store_unavailable")
        return _decode(_dpapi(blob, protect=False))
    except (OSError, ValueError):
        raise SecretStoreError("credential_store_unavailable") from None


def save_credentials(values, origin):
    encoded = json.dumps(values, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    _decode(encoded)
    atomic_write(_path(origin), _dpapi(encoded, protect=True))


def atomic_write(path, content):
    path.parent.mkdir(exist_ok=True)
    staging = None
    try:
        with NamedTemporaryFile(dir=path.parent, prefix=".agione-", delete=False) as output:
            staging = Path(output.name)
            output.write(content)
        os.replace(staging, path)
    finally:
        if staging is not None:
            staging.unlink(missing_ok=True)


def remove_credential_file(origin):
    _path(origin).unlink(missing_ok=True)
