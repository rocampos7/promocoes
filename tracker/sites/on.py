"""On (on.com). A página "Last Season" lista produtos via Algolia (lista que cresce ao
avançar). O JSON-LD não traz preço antigo; cada cartão tem data-test-id estáveis:
    productCard-N > a[href] > productTitle / productSummary / productPrice
Com desconto, productPrice tem a classe _discounted_ com _price_ (atual) e _basePrice_ (antes).
O link já aponta para a cor, então cada produto+cor é um item.
"""
import re
from urllib.parse import urljoin

from ..browser import Partial, debug_screenshot, expand
from .util import from_ranges

BASE = "https://www.on.com"
ITEM = 'article[data-test-id^="productCard"]'
MORE = ".ais-InfiniteHits-loadMore, a[href*='page=']:has-text('Show more'), button:has-text('Show more'), button:has-text('Load more')"

JS = r"""
() => [...document.querySelectorAll('article[data-test-id^="productCard"]')].map(c => {
  const pr = c.querySelector('[data-test-id="productPrice"]');
  const a = (pr && pr.closest('a[href]')) || c.querySelector('a[href*="/products/"]');
  const txt = s => { const x = c.querySelector(s); return x ? x.textContent.trim() : ''; };
  const img = c.querySelector('img[src^="http"]');
  const src = c.querySelector('picture source[srcset], img[srcset]');
  return {
    href: a ? a.getAttribute('href') : null,
    title: txt('[data-test-id="productTitle"]'),
    summary: txt('[data-test-id="productSummary"]'),
    now: pr ? (pr.querySelector('[class*="_price_"]') || {}).textContent || '' : '',
    base: pr ? (pr.querySelector('[class*="_basePrice_"]') || {}).textContent || '' : '',
    image: img ? img.getAttribute('src') : (src ? src.getAttribute('srcset').split(/[ ,]/)[0] : null),
  };
})
"""


def extract(page):
    errors = []
    expand(page, ITEM, more_button=MORE, errors=errors)
    out, seen = [], set()
    for t in page.evaluate(JS):
        r = from_ranges(t["base"], t["now"])
        if not t["href"] or not r:
            continue
        url = urljoin(BASE, t["href"].split("?")[0])
        if url in seen:
            continue
        seen.add(url)
        price, old, _ = r
        name = f"{t['title']} – {t['summary']}" if t["summary"] else t["title"]
        out.append({"name": name, "price": price, "old_price": old, "url": url,
                    "image": t["image"], "currency": "USD"})
    m = re.search(r"\b([\d,]+)\s+(?:items|products|results)\b", page.inner_text("body"), re.I)
    total, loaded = (int(m.group(1).replace(",", "")) if m else 0), page.locator(ITEM).count()
    if total and loaded < total:
        debug_screenshot(page, "on")
        raise Partial(out, f"carregou {loaded} de {total} itens; problemas: {errors[:3] or 'nenhum'}")
    return out
