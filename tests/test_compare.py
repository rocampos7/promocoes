from tracker.compare import compare

A, B = "https://loja.com/a", "https://loja.com/b"


def prod(url, price, source="s1", old=100):
    return {"id": url, "url": url, "source": source, "store": "Loja", "name": url[-1], "price": price,
            "old_price": old, "discount_pct": round((old - price) / old * 100), "currency": "USD", "image": None}


def day(date, products, ok=("s1",), failed=()):
    srcs = [{"source": s, "status": "ok"} for s in ok] + [{"source": s, "status": "bloqueado"} for s in failed]
    return {"date": date, "sources": srcs, "products": products}


def st(statuses):
    return [{"source": s, "status": v} for s, v in statuses.items()]


def test_primeiro_dia_tudo_novo():
    marked, removed, _ = compare(st({"s1": "ok"}), [prod(A, 80)], [])
    assert [p["status"] for p in marked] == ["NOVO"] and removed == []


def test_novo_baixou_manteve_saiu():
    ontem = day("2026-12-15", [dict(prod(A, 80), first_seen="2026-12-10"), prod(B, 90),
                               prod("https://loja.com/c", 50)])
    hoje = [prod(A, 70), prod(B, 90), prod("https://loja.com/d", 60)]
    marked, removed, ref = compare(st({"s1": "ok"}), hoje, [ontem])
    s = {p["id"][-1]: p for p in marked}
    assert s["a"]["status"] == "BAIXOU" and s["a"]["prev_price"] == 80 and s["a"]["first_seen"] == "2026-12-10"
    assert s["b"]["status"] == "MANTEVE"
    assert s["d"]["status"] == "NOVO"
    assert [r["id"][-1] for r in removed] == ["c"] and removed[0]["status"] == "SAIU"
    assert ref == {"s1": "2026-12-15"}


def test_preco_subiu_nao_e_baixou():
    marked, _, _ = compare(st({"s1": "ok"}), [prod(A, 85)], [day("d1", [prod(A, 80)])])
    assert marked[0]["status"] == "MANTEVE"


def test_fonte_falhou_hoje_nao_marca_saiu():
    ontem = day("d1", [prod(A, 80, "s1"), prod(B, 80, "s2")], ok=("s1", "s2"))
    marked, removed, _ = compare(st({"s1": "ok", "s2": "bloqueado"}), [prod(A, 80, "s1")], [ontem])
    assert removed == []


def test_fonte_falhou_ontem_compara_com_anteontem():
    anteontem = day("d1", [prod(B, 80, "s2")], ok=("s2",))
    ontem = day("d2", [], ok=(), failed=("s2",))
    marked, removed, ref = compare(st({"s2": "ok"}), [prod(B, 75, "s2")], [anteontem, ontem])
    assert marked[0]["status"] == "BAIXOU" and ref == {"s2": "d1"}


def test_produto_volta_depois_de_sair_e_novo():
    d1 = day("d1", [prod(A, 80)])
    d2 = day("d2", [])
    marked, _, _ = compare(st({"s1": "ok"}), [prod(A, 80)], [d1, d2])
    assert marked[0]["status"] == "NOVO"


def test_fonte_parcial_nao_marca_saiu_nem_vira_referencia():
    d1 = day("d1", [prod(A, 80), prod(B, 80)])
    hoje = st({"s1": "parcial"})
    marked, removed, _ = compare(hoje, [prod(A, 80)], [d1])
    assert removed == [] and marked[0]["status"] == "MANTEVE"
    d2 = {"date": "d2", "sources": hoje, "products": [prod(A, 80)]}
    _, removed, ref = compare(st({"s1": "ok"}), [prod(A, 80), prod(B, 80)], [d1, d2])
    assert ref == {"s1": "d1"} and removed == []     # dia parcial não serve de referência
