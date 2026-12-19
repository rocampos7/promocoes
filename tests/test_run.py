import json
import run
from tracker import collect as collect_mod


def fake_collect(results):
    def _c(sources):
        return results.pop(0)
    return _c


def p(url, price, source="https://loja.com/sale"):
    return {"id": url, "url": url, "source": source, "store": "Loja", "name": "X", "price": price,
            "old_price": 100.0, "discount_pct": round(100 - price), "currency": "USD", "image": None}


def test_tres_dias_e_site(tmp_path, monkeypatch):
    sites = tmp_path / "sites.txt"
    sites.write_text("https://loja.com/sale\n")
    ok = [{"source": "https://loja.com/sale", "store": "Loja", "kind": "page", "status": "ok", "message": "", "count": 0}]
    bad = [dict(ok[0], status="bloqueado")]
    monkeypatch.setattr(run, "collect", fake_collect([
        (ok, [p("https://loja.com/a", 80), p("https://loja.com/b", 90)]),
        (bad, []),
        (ok, [p("https://loja.com/a", 70), p("https://loja.com/c", 50)]),
    ]))
    data, site = tmp_path / "data", tmp_path / "site"
    for d in ("2026-12-14", "2026-12-15", "2026-12-16"):
        assert run.main(["--date", d, "--sites", str(sites), "--data", str(data), "--out", str(site)]) in (0, 1, 2)
    d3 = json.loads((data / "2026-12-16.json").read_text())
    assert d3["summary"] == {"total": 2, "novos": 1, "baixou": 1, "saiu": 1}
    assert d3["sources"][0]["compared_with"] == "2026-12-14"   # pulou o dia bloqueado
    a = next(x for x in d3["products"] if x["id"].endswith("/a"))
    assert a["first_seen"] == "2026-12-14"
    d2 = json.loads((data / "2026-12-15.json").read_text())
    assert d2["summary"]["saiu"] == 0                           # bloqueio não vira SAIU
    assert json.loads((site / "data" / "dates.json").read_text()) == ["2026-12-16", "2026-12-15", "2026-12-14"]
    assert (site / "index.html").exists()


def test_alertas():
    hist = [{"sources": [{"source": "u", "status": "indisponivel"}]},
            {"sources": [{"source": "u", "status": "indisponivel"}]}]
    src = {"source": "u", "store": "L", "status": "indisponivel", "message": "manutenção"}
    day = {"sources": [src], "warnings": []}
    assert run.alerts_for(day, hist[1:]) == []                 # 2 dias: ainda não avisa
    assert "há 3 dias" in run.alerts_for(day, hist)[0]          # 3 dias seguidos: avisa
    day["sources"] = [dict(src, status="bloqueado")]
    assert "bloqueado" in run.alerts_for(day, [])[0]            # bloqueio: avisa na hora


def test_nuvem_e_computador_juntam_no_mesmo_dia(tmp_path, monkeypatch):
    sites = tmp_path / "sites.txt"
    sites.write_text("https://loja.com/sale\nlocal https://outra.com/sale\n")
    nuvem = "https://loja.com/sale"
    comp = "https://outra.com/sale"
    st = lambda src, status="ok": [{"source": src, "store": "L", "kind": "page", "status": status, "message": "", "count": 0}]
    chamadas = []

    def fake(sources):
        chamadas.append([s.url for s in sources])
        return results.pop(0)
    results = [
        (st(nuvem), [p("https://loja.com/a", 80, nuvem)]),           # GitHub, dia 14
        (st(comp), [p("https://outra.com/x", 50, comp)]),            # computador, dia 14
        (st(comp), [p("https://outra.com/x", 40, comp)]),            # computador, dia 15 (antes do GitHub)
        (st(nuvem), []),                                             # GitHub, dia 15: "a" saiu
    ]
    monkeypatch.setattr(run, "collect", fake)
    args = ["--sites", str(sites), "--data", str(tmp_path / "data"), "--out", str(tmp_path / "site")]
    run.main(["--date", "2026-12-14"] + args)
    run.main(["--date", "2026-12-14", "--local"] + args)
    run.main(["--date", "2026-12-15", "--local"] + args)
    run.main(["--date", "2026-12-15"] + args)
    assert chamadas == [[nuvem], [comp], [comp], [nuvem]]         # cada parte só coleta a sua
    d14 = json.loads((tmp_path / "data" / "2026-12-14.json").read_text())
    assert [s["source"] for s in d14["sources"]] == [nuvem, comp]  # ordem do sites.txt
    assert d14["summary"]["total"] == 2
    d15 = json.loads((tmp_path / "data" / "2026-12-15.json").read_text())
    assert [s["source"] for s in d15["sources"]] == [nuvem, comp]
    x = next(q for q in d15["products"] if q["id"].endswith("/x"))
    assert x["status"] == "BAIXOU" and x["first_seen"] == "2026-12-14"
    assert [r["id"] for r in d15["removed"]] == ["https://loja.com/a"]
    assert d15["summary"] == {"total": 1, "novos": 0, "baixou": 1, "saiu": 1}


def test_aviso_quando_computador_para_de_coletar():
    ok = lambda d: {"date": d, "sources": [{"source": "u", "status": "ok"}]}
    hist = [ok("2026-12-10"), {"date": "2026-12-11", "sources": []}]
    assert run.stale_local({"date": "2026-12-12", "sources": []}, hist, ["u"]) == []
    assert "desde 2026-12-10" in run.stale_local({"date": "2026-12-13", "sources": []}, hist, ["u"])[0]
    assert run.stale_local({"date": "2026-12-13", "sources": []}, [], ["u"]) == []   # nunca funcionou: sem e-mail


def test_alerta_so_das_fontes_coletadas_agora():
    day = {"sources": [{"source": "a", "store": "L", "status": "bloqueado", "message": ""}], "warnings": []}
    assert run.alerts_for(day, [], only={"b"}) == []
    assert run.alerts_for(day, [], only={"a"})
