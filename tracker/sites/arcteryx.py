"""Arc'teryx (Next.js). Sem JSON-LD de produtos; lê os cartões (classes 'qa--', feitas
para testes e por isso estáveis). Preço: original riscado + faixa atual ('$630 - $900').
A listagem carrega mais itens ao rolar.
"""
from urllib.parse import urlsplit

import re

from ..browser import Partial, debug_screenshot, expand, sweep
from .util import from_ranges

ITEM = ".qa--grid-product-tile"

JS = r"""
() => [...document.querySelectorAll('.qa--grid-product-tile')].map(t => {
  const a = t.querySelector('a.qa--product-tile__link[href]');
  const txt = s => [...t.querySelectorAll(s)].map(x => x.textContent).join(' ');
  const imgs = [...t.querySelectorAll('.product-tile__main-image img')].filter(i => !i.closest('.alt-image'));
  const img = imgs[0] || t.querySelector('img');
  return {
    href: a ? a.getAttribute('href') : null,
    name: (t.querySelector('.product-tile-name') || {}).textContent || '',
    original: txt('.qa--product-tile__original-price'),
    now: txt('.qa--product-tile__minRange-price, .qa--product-tile__discount-price'),
    image: img ? (img.getAttribute('data-src') || img.getAttribute('src')) : null,
  };
})
"""


def extract(page):
    expand(page, ITEM)
    sweep(page)   # os cartões só são montados quando aparecem na tela
    total, filled = page.evaluate("""() => {
        const t = [...document.querySelectorAll('.qa--grid-product-tile[data-product-id]')];
        return [new Set(t.map(e => e.dataset.productId)).size,
                new Set(t.filter(e => e.querySelector('.qa--product-tile__prices')).map(e => e.dataset.productId)).size];
    }""")
    # links da listagem são relativos ao país/idioma: /us/en + /shop/mens/...
    m = re.match(r"^/[a-z]{2}/[a-z]{2}(?=/)", urlsplit(page.url).path)
    prefix = m.group(0) if m else "/us/en"
    out, seen = [], set()
    for t in page.evaluate(JS):
        r = from_ranges(t["original"], t["now"])
        if not t["href"] or not r:
            continue
        href = t["href"] if t["href"].startswith(prefix + "/") else prefix + t["href"]
        url = f"https://arcteryx.com{href}"
        if url in seen:
            continue
        seen.add(url)
        price, old, is_range = r
        out.append({"name": t["name"].strip(), "price": price, "old_price": old, "price_from": is_range,
                    "url": url, "image": t["image"], "currency": "USD"})
    if filled < total:
        debug_screenshot(page, "arcteryx")
        raise Partial(out, f"só {filled} de {total} cartões foram montados com preço")
    return out
