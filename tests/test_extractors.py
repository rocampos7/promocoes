import pytest

pytest.importorskip("playwright.sync_api")
from browser_page import fixture_page  # noqa: E402
from tracker.sites import arcteryx, carhartt  # noqa: E402
from tracker.sites.util import from_ranges, money_values  # noqa: E402


def test_faixas_de_preco():
    assert money_values("Original Price: $1,066.99 — $71.99") == [1066.99, 71.99]
    assert from_ranges("$66.99 — $71.99", "$40.19 — $43.19") == (40.19, 66.99, True)
    assert from_ranges("$32.99", "$19.79") == (19.79, 32.99, False)
    assert from_ranges("", "$59.99") is None          # sem preço riscado = sem promoção
    assert from_ranges("$59.99", "$59.99") is None


@pytest.fixture(autouse=True)
def sem_rolagem(monkeypatch):
    # na fixture a lista já está completa; não precisa rolar nem clicar em "ver mais"
    for mod in (arcteryx, carhartt):
        monkeypatch.setattr(mod, "expand", lambda *a, **k: 0)
    monkeypatch.setattr(arcteryx, "sweep", lambda *a, **k: None)


def test_carhartt():
    with fixture_page("carhartt_tiles.html") as pg:
        items = carhartt.extract(pg)
    assert len(items) == 5                                   # 5 com desconto, 2 a preço cheio ignorados
    for i in items:
        assert i["price"] < i["old_price"]
        assert i["url"].startswith("https://www.carhartt.com/product/")
        assert i["image"].startswith("https://imgcdn.carhartt.com/")
        assert not i["name"].isupper()                       # nome original, não o CAIXA ALTA do CSS


def test_arcteryx():
    with fixture_page("arcteryx_tiles.html") as pg:
        items = arcteryx.extract(pg)
    assert len(items) == 5                                   # cartão vazio (não montado) ignorado
    assert sum(i["price_from"] for i in items) == 3          # 3 com faixa "a partir de"
    for i in items:
        assert i["price"] < i["old_price"]
        assert i["url"].startswith("https://arcteryx.com/us/en/shop/")
        assert "imgix.net" in i["image"]
        assert i["name"]


def test_carhartt_lista_incompleta_vira_parcial():
    from tracker.browser import Partial
    with fixture_page("carhartt_tiles.html") as pg:
        pg.evaluate("document.body.insertAdjacentHTML('afterbegin', '<p>214 items</p>')")
        with pytest.raises(Partial) as e:
            carhartt.extract(pg)
    assert len(e.value.items) == 5 and "7 de 214" in str(e.value)


def test_on(monkeypatch):
    from tracker.sites import on
    monkeypatch.setattr(on, "expand", lambda *a, **k: 0)
    with fixture_page("on_cards.html") as pg:
        items = on.extract(pg)
    assert len(items) == 4                                    # "4 RESULTS" = completo, não parcial
    for i in items:
        assert i["price"] < i["old_price"]
        assert i["url"].startswith("https://www.on.com/en-us/products/")
        assert i["image"] and i["name"]
    with fixture_page("on_cards.html") as pg:
        pg.evaluate("document.querySelector('p').textContent = '513 RESULTS'")
        from tracker.browser import Partial
        with pytest.raises(Partial):
            on.extract(pg)
