"""Compara o dia com o histórico e marca NOVO / BAIXOU / MANTEVE / SAIU.

Cada fonte (página ou feed) é comparada com o último dia em que AQUELA fonte funcionou.
Assim, se uma loja falhar hoje, seus produtos não são marcados como SAIU, e se falhou ontem,
hoje eles não aparecem todos como NOVO.
"""


def baseline(history):
    """history: lista de dias anteriores (mais antigo -> mais recente).
    Devolve (produtos_de_referência_por_id, data_de_referência_por_fonte)."""
    ref, ref_date = {}, {}
    for day in reversed(history):
        ok = {s["source"] for s in day.get("sources", []) if s["status"] == "ok"}
        for source in ok - set(ref_date):
            ref_date[source] = day["date"]
            for p in day.get("products", []):
                if p["source"] == source:
                    ref.setdefault(p["id"], p)
    return ref, ref_date


def compare(statuses, products, history):
    ref, ref_date = baseline(history)
    ok_today = {s["source"] for s in statuses if s["status"] == "ok"}
    today_ids = {p["id"] for p in products}
    marked = []
    for p in products:
        prev = ref.get(p["id"])
        p = dict(p)
        if prev is None:
            p["status"] = "NOVO"
            p["first_seen"] = None  # preenchido por quem salva (data do dia)
        else:
            p["prev_price"] = prev["price"]
            p["first_seen"] = prev.get("first_seen")
            p["status"] = "BAIXOU" if p["price"] < prev["price"] - 0.004 else "MANTEVE"
        marked.append(p)
    removed = []
    for pid, prev in ref.items():
        if pid not in today_ids and prev["source"] in ok_today:
            r = {k: prev[k] for k in ("id", "store", "source", "name", "price", "old_price",
                                      "discount_pct", "currency", "url", "image", "price_from", "audience") if k in prev}
            r["status"] = "SAIU"
            r["first_seen"] = prev.get("first_seen")
            removed.append(r)
    return marked, removed, ref_date
