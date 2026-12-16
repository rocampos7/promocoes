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
