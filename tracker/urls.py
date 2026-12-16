"""Limpeza de URLs: remove parâmetros de rastreamento de anúncios."""
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

TRACKING_PREFIXES = ("utm_", "gad_", "gclid", "gbraid", "wbraid", "gclsrc", "fbclid",
                     "msclkid", "s_kwcid", "mid", "nid", "oid", "did", "eid")


def clean_url(url: str) -> str:
    parts = urlsplit(url.strip())
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not k.lower().startswith(TRACKING_PREFIXES)]
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path, urlencode(query), ""))


def store_name(url: str) -> str:
    host = urlsplit(url).netloc.lower()
    host = host.removeprefix("www.")
    return host.split(".")[0]
