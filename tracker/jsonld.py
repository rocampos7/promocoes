"""Extrai produtos de dados estruturados schema.org (JSON-LD)."""
import json
import re
from urllib.parse import urljoin


def _iter_nodes(obj):
    """Percorre recursivamente qualquer estrutura JSON-LD (@graph, listas, ItemList...)."""
    if isinstance(obj, list):
        for x in obj:
            yield from _iter_nodes(x)
    elif isinstance(obj, dict):
        yield obj
        for v in obj.values():
            if isinstance(v, (dict, list)):
                yield from _iter_nodes(v)


def _types(node):
    t = node.get("@type", [])
    return {t} if isinstance(t, str) else set(t)


def _num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^\d.,]", "", str(v))
    if not s:
        return None
    if "," in s and "." in s:
        s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _image(img):
    if isinstance(img, list):
        img = img[0] if img else None
    if isinstance(img, dict):
        img = img.get("url") or img.get("contentUrl")
    return img


def parse_blocks(raw_blocks, base_url):
    """Recebe o texto de cada <script type=application/ld+json> e devolve (tipos_encontrados, produtos)."""
    found_types, products = set(), []
    for raw in raw_blocks:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        for node in _iter_nodes(data):
            types = _types(node)
            found_types |= types
            if not types & {"Product", "ProductGroup"}:
                continue
            offers = node.get("offers") or {}
            if isinstance(offers, list):
                offers = offers[0] if offers else {}
            price = _num(offers.get("price") or offers.get("lowPrice"))
            old = None
            spec = offers.get("priceSpecification")
            for sp in (spec if isinstance(spec, list) else [spec] if spec else []):
                kind = str(sp.get("priceType", ""))
                if "StrikethroughPrice" in kind or "ListPrice" in kind:
                    old = _num(sp.get("price"))
            # Obs.: lowPrice/highPrice (AggregateOffer) indica faixa entre variantes, não desconto.
            url = node.get("url") or offers.get("url")
            products.append({
                "name": node.get("name"),
                "price": price,
                "old_price": old,
                "url": urljoin(base_url, url) if url else None,
                "image": _image(node.get("image")),
                "currency": offers.get("priceCurrency"),
            })
    return found_types, products
