import pytest

from tracker import polite
from tracker.browser import Blocked, RateLimited
from tracker.sites import zara


class FakePage:
    """Página falsa: responde aos page.evaluate do extrator sem navegador nem rede."""

    def __init__(self, api_result, cid=2726405, url="https://www.zara.com/us/en/s-woman-collection-l8862.html"):
        self.url, self.cid, self.api_result, self.api_calls = url, cid, api_result, []

    def evaluate(self, js, arg=None):
        if "category.id" in js:
            return self.cid
        if "data-currency" in js:
            return "USD"
        self.api_calls.append(arg)
        return self.api_result


@pytest.fixture(autouse=True)
def robots_liberado(monkeypatch):
    rules = polite.RobotsRules("User-agent: *\nDisallow: /*/shop/\n")
    r = polite.Robots(fetch=lambda url, timeout: (200, b""))
    r._cache["https://www.zara.com"] = (rules, None)
    monkeypatch.setattr(polite, "shared_robots", lambda: r)


def item(name, price, old, section="WOMAN", kw="blazer", pid="08004593"):
    return {"name": name, "price": price, "old": old, "section": section, "keyword": kw, "pid": pid,
            "image": "https://static.zara.net/x.jpg?w=400"}


def test_extrai_da_lista_completa():
    page = FakePage({"status": 200, "retry": None, "items": [
        item("SATIN LAPEL BLAZER", 5994, 9990),
        item("JEANS", 3990, 3990, kw="jeans", pid="1"),               # sem desconto: fora
        item("KIDS COAT", 2990, 4990, section="KID", kw="coat", pid="2"),
        item("SATIN LAPEL BLAZER", 5994, 9990),                       # repetido (outra cor): fora
    ]})
    out = zara.extract(page)
    assert page.api_calls == ["https://www.zara.com/us/en/category/2726405/products?ajax=true"]
    assert [(i["name"], i["price"], i["old_price"], i["audience"]) for i in out] == [
        ("SATIN LAPEL BLAZER", 59.94, 99.9, "mulher"), ("KIDS COAT", 29.9, 49.9, "crianca")]
    assert out[0]["url"] == "https://www.zara.com/us/en/blazer-p08004593.html"
    assert out[0]["currency"] == "USD"


def test_429_e_403_na_lista():
    with pytest.raises(RateLimited) as e:
        zara.extract(FakePage({"status": 429, "retry": "30", "items": None}))
    assert e.value.retry_after == 30
    with pytest.raises(Blocked):
        zara.extract(FakePage({"status": 403, "retry": None, "items": None}))


def test_site_mudou():
    with pytest.raises(LookupError):
        zara.extract(FakePage({"status": 200, "retry": None, "items": []}, cid=None))
    with pytest.raises(LookupError):
        zara.extract(FakePage({"status": 200, "retry": None, "items": [item("X", 100, None)]}))
