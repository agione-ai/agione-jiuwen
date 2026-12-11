"""Explicit HTTPS site selection. This file stores no credentials."""
from ipaddress import IPv4Address, IPv6Address
import re
from urllib.parse import urlsplit

from .agione_secrets import SecretStoreError, atomic_write, credential_root

OFFICIAL = 'https://agione.pro'
API = '/hyperone/xapi/api'
INPUT = re.compile(r'https://((?:[a-z0-9.\-]+|\[[0-9a-f:.]+\])(?::[0-9]{1,5})?)(/[^?#]*)?', re.ASCII | re.IGNORECASE)
LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', re.ASCII)
PATHS = {'', '/', API, API + '/', API + '/v1', API + '/v1/'}


def normalize(value):
    if not isinstance(value, str) or len(value) > 512:
        return None
    match = INPUT.fullmatch(value.strip(' '))
    if not match or (match[2] or '') not in PATHS:
        return None
    try:
        parsed = urlsplit('https://' + match[1])
        host, port = parsed.hostname, parsed.port
        if not host or port == 0:
            return None
        if ':' in host:
            host = '[' + IPv6Address(host).compressed + ']'
        elif re.fullmatch(r'[0-9.]+', host):
            host = str(IPv4Address(host))
        elif (len(host) > 253 or any(not LABEL.fullmatch(part) for part in host.split('.'))
              or not re.search('[a-z]', host)):
            return None
        return 'https://' + host + (f':{port}' if port not in (None, 443) else '')
    except ValueError:
        return None


def load():
    path = credential_root() / 'selected-site.v1.txt'
    try:
        with path.open('rb') as stream:
            value = stream.read(513).decode('ascii')
    except FileNotFoundError:
        return OFFICIAL
    except (OSError, UnicodeError):
        raise SecretStoreError('site_store_unavailable') from None
    if normalize(value) != value:
        raise SecretStoreError('site_store_unavailable')
    return value


def save(origin):
    if normalize(origin) != origin:
        raise ValueError('noncanonical site')
    try:
        atomic_write(credential_root() / 'selected-site.v1.txt', origin.encode('ascii'))
    except OSError:
        raise SecretStoreError('site_store_unavailable') from None
