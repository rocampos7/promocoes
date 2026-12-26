"""Zara (zara.com). A página da liquidação traz só os primeiros ~80 produtos, e o resto vem
por rolagem infinita. O próprio site carrega a categoria inteira de uma vez pelo endpoint
    /<país>/<idioma>/category/<id>/products?ajax=true
(o id está em window.zara.viewPayload.category.id), que o robots.txt permite. Uma chamada
a ele, de dentro da página já aberta, substitui dezenas de páginas: é o caminho mais leve.

Cada produto (commercialComponent) tem price e oldPrice em centavos, sectionName
(WOMAN/MAN/KID...) e seo.keyword + seo.seoProductId, que formam o link
    https://www.zara.com/us/en/<keyword>-p<seoProductId>.html
"""
from urllib.parse import urlsplit

from .. import polite
from ..browser import Blocked, RateLimited

SECTIONS = {"WOMAN": "mulher", "MAN": "homem", "KID": "crianca", "KIDS": "crianca"}

FETCH = r"""
async api => {
  const r = await fetch(api, {headers: {accept: "application/json"}, credentials: "same-origin"});
  const retry = r.headers.get("retry-after");
  if (!r.ok) return {status: r.status, retry, items: null};
  const j = await r.json();
  const comps = (j.productGroups || []).flatMap(g => (g.elements || []).flatMap(e => e.commercialComponents || []));
  const img = c => {
    for (const col of ((c.detail || {}).colors || [])) {
      const m = (col.xmedia || []).find(x => x.type === "image" && x.url);
      if (m) return m.url.replace("{width}", "400");
    }
    const m = (c.xmedia || []).find(x => x.type === "image" && x.url);
    return m ? m.url.replace("{width}", "400") : null;
  };
  return {status: r.status, retry, items: comps.filter(c => c.type === "Product" && c.seo).map(c => ({
    name: c.name, price: c.price, old: c.oldPrice, section: c.sectionName,
    keyword: c.seo.keyword, pid: c.seo.seoProductId, image: img(c),
  }))};
}
"""


def extract(page):
    cid = page.evaluate("() => window.zara && window.zara.viewPayload && window.zara.viewPayload.category && window.zara.viewPayload.category.id")
    if not cid:
        raise LookupError("zara: página sem window.zara.viewPayload.category.id (o site mudou?)")
    parts = urlsplit(page.url)
    prefix = "/".join(parts.path.split("/")[:3])          # /us/en
    base = f"{parts.scheme}://{parts.netloc}"
    api = f"{base}{prefix}/category/{cid}/products?ajax=true"
    ok, why = polite.shared_robots().allowed(api)
    if not ok:
        raise Blocked(f"zara: {why}")
    res = page.evaluate(FETCH, api)
    if res["status"] == 429:
        raise RateLimited("zara: HTTP 429 na lista de produtos", polite.retry_after_seconds(res["retry"]))
    if res["status"] in (401, 403):
        raise Blocked(f"zara: HTTP {res['status']} na lista de produtos")
    if res["items"] is None:
        raise RuntimeError(f"zara: HTTP {res['status']} na lista de produtos")
    currency = page.evaluate("() => (document.querySelector('data[data-currency]') || {}).dataset?.currency") or "USD"
    out, seen = [], set()
    for t in res["items"]:
        if not (t["price"] and t["old"] and t["price"] < t["old"] and t["keyword"] and t["pid"]):
            continue
        url = f"{base}{prefix}/{t['keyword']}-p{t['pid']}.html"
        if url in seen:
            continue
        seen.add(url)
        out.append({"name": t["name"], "price": t["price"] / 100, "old_price": t["old"] / 100,
                    "url": url, "image": t["image"], "currency": currency,
                    "audience": SECTIONS.get((t["section"] or "").upper())})
    if not out and res["items"]:
        raise LookupError(f"zara: {len(res['items'])} produtos na lista, nenhum com preço antigo")
    return out
