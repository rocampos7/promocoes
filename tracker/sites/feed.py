"""Arquivos de produtos de afiliados (CSV/TSV, opcionalmente .gz).

Os nomes de coluna variam entre redes (Rakuten, CJ, AvantLink, Google Shopping...);
aqui aceitamos os mais comuns. Um item conta como promoção quando o preço de venda
é menor que o preço de lista.
"""
import csv
import gzip
import io
import re
import urllib.request

COLS = {
    "name":  ["title", "name", "product_name", "product name", "productname"],
    "url":   ["link", "url", "buy_url", "product_url", "producturl", "linkurl", "buyurl"],
    "image": ["image_link", "image_url", "imageurl", "image", "thumbnail_url"],
    "sale":  ["sale_price", "saleprice", "sale price", "price_sale"],
    "list":  ["price", "retail_price", "retailprice", "list_price", "listprice", "msrp", "regular_price"],
    "currency": ["currency", "price_currency"],
}


def _num(v):
    if not v:
        return None
    m = re.search(r"\d[\d,]*\.?\d*", v)
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", ""))
    except ValueError:
        return None


def _currency(row_val, price_text):
    if row_val:
        return row_val.strip().upper()
    m = re.search(r"\b([A-Z]{3})\b", price_text or "")
    return m.group(1) if m else "USD"


def parse(data: bytes):
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    text = data.decode("utf-8-sig", errors="replace")
    dialect = csv.Sniffer().sniff(text[:5000], delimiters=",\t|;")
    rows = csv.DictReader(io.StringIO(text), dialect=dialect)
    header = {h.strip().lower(): h for h in (rows.fieldnames or [])}
    pick = {k: next((header[c] for c in cands if c in header), None) for k, cands in COLS.items()}
    out = []
    for r in rows:
        g = lambda k: (r.get(pick[k]) or "").strip() if pick[k] else ""
        sale, lst = _num(g("sale")), _num(g("list"))
        if not (g("url") and sale and lst and sale < lst):
            continue
        out.append({"name": g("name"), "price": sale, "old_price": lst, "url": g("url"),
                    "image": g("image") or None, "currency": _currency(g("currency"), g("list"))})
    return out


def fetch(url, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": "PromoTracker/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return parse(resp.read())
