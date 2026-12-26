import io
import urllib.error

import pytest

from tracker import polite
from tracker.browser import Blocked, RateLimited
from tracker.collect import polite_visit
from tracker.config import Source

ROBOTS = b"""User-agent: *
Disallow: /checkout
Crawl-delay: 30

User-agent: PromoTracker
Disallow: /private
"""


def robots_with(status, body=b""):
    calls = []

    def fetch(url, timeout):
        calls.append(url)
        return status, body
    return polite.Robots(fetch=fetch), calls


def test_robots_regras_e_cache():
    r, calls = robots_with(200, ROBOTS)
    assert r.allowed("https://loja.com/sale")[0]
    ok, why = r.allowed("https://loja.com/private/x")
    assert not ok and "robots.txt" in why
    assert r.allowed("https://loja.com/checkout")[0]           # grupo específico substitui o "*"
    assert calls == ["https://loja.com/robots.txt"]             # lido uma vez só


def test_robots_curingas_e_regra_mais_longa():
    r = polite.RobotsRules("""User-agent: *
Disallow: /*/shop/
Disallow: *?ref=
Disallow: /*/-c2
Disallow: /?*
Disallow: /*.pdf$
Disallow: /promo
Allow: /promo/sale
""")
    ok = lambda u: r.can_fetch("PromoTracker", "https://z.com" + u)
    assert ok("/us/en/woman-sale-l5503.html")
    assert not ok("/us/en/shop/cart")
    assert not ok("/us/en/blazer-p1.html?ref=home")
    assert not ok("/us/en/-c2432717.html")
    assert not ok("/?q=1") and ok("/")
    assert not ok("/docs/a.pdf") and ok("/docs/a.pdf.html")      # `$` = fim do caminho
    assert not ok("/promo/x") and ok("/promo/sale/1")             # Allow mais longo vence
    assert ok("/robots.txt")


def test_robots_grupo_especifico_e_empate():
    r = polite.RobotsRules("User-agent: *\nDisallow: /\n\nUser-agent: promotracker\nAllow: /a\nDisallow: /a\n")
    assert r.can_fetch("PromoTracker", "https://z.com/a")             # empate: Allow vence
    assert not polite.RobotsRules("User-agent: *\nDisallow: /\n").can_fetch("PromoTracker", "https://z.com/a")
    assert polite.RobotsRules("User-agent: *\nDisallow:\n").can_fetch("PromoTracker", "https://z.com/a")


def test_robots_4xx_libera_e_5xx_ou_rede_proibe():
    assert robots_with(404)[0].allowed("https://loja.com/sale")[0]
    assert robots_with(403)[0].allowed("https://loja.com/sale")[0]
    assert not robots_with(503)[0].allowed("https://loja.com/sale")[0]
    assert not robots_with(None)[0].allowed("https://loja.com/sale")[0]


def test_crawl_delay():
    r, _ = robots_with(200, b"User-agent: *\nCrawl-delay: 30\n")
    assert r.crawl_delay("https://loja.com/sale") == 30


def test_retry_after():
    assert polite.retry_after_seconds("120") == 120
    assert polite.retry_after_seconds(None) is None
    assert polite.retry_after_seconds("lixo") is None
    assert polite.retry_after_seconds("Wed, 21 Oct 2015 07:28:30 GMT", now=1445412480) == 30


def test_backoff_exponencial_com_teto():
    assert [polite.backoff_delay(a, rng=lambda: 1) for a in range(8)] == [5, 10, 20, 40, 80, 160, 300, 300]
    assert polite.backoff_delay(3, rng=lambda: 0) == 0


def test_user_agent_com_contato(monkeypatch):
    monkeypatch.delenv("PROMO_TRACKER_CONTACT", raising=False)
    assert polite.product_token() == "PromoTracker/1.1"
    monkeypatch.setenv("PROMO_TRACKER_CONTACT", "https://example.org/bot")
    assert polite.product_token() == "PromoTracker/1.1 (+https://example.org/bot)"


class Clock:
    def __init__(self):
        self.t, self.slept = 0.0, []

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.slept.append(round(s))
        self.t += s


def test_intervalo_por_dominio():
    c = Clock()
    g = polite.HostGate(interval=20, clock=c, sleep=c.sleep)
    g.wait("a.com"); g.done("a.com")
    g.wait("b.com"); g.done("b.com")            # outro domínio: não espera
    c.t += 5
    g.wait("a.com", crawl_delay=30)             # Crawl-delay maior que o intervalo vence
    assert c.slept == [25]


def _visit(responses):
    """Simula visitas: cada item é uma exceção a lançar ou uma lista de itens a devolver."""
    def visit():
        r = responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r, "teste"
    return visit


def _env():
    c = Clock()
    robots, _ = robots_with(200, ROBOTS)
    return c, robots, polite.HostGate(interval=20, clock=c, sleep=c.sleep)


def test_429_respeita_retry_after_e_tenta_uma_vez():
    c, robots, gate = _env()
    src = Source("page", "Loja", "https://loja.com/sale", "https://loja.com/sale")
    out = polite_visit(src, _visit([RateLimited("429", 45), ["ok"]]), robots, gate, sleep=c.sleep)
    assert out == (["ok"], "teste")
    assert c.slept[0] == 45                     # esperou o que a loja pediu


def test_429_repetido_ou_longo_fecha_o_dominio():
    c, robots, gate = _env()
    a = Source("page", "Loja", "https://loja.com/a", "https://loja.com/a")
    b = Source("page", "Loja", "https://loja.com/b", "https://loja.com/b")
    with pytest.raises(RateLimited):
        polite_visit(a, _visit([RateLimited("429", 3600)]), robots, gate, sleep=c.sleep)
    assert c.slept == []                         # pediu 1 h: não espera, desiste hoje
    with pytest.raises(Blocked, match="recusou antes"):
        polite_visit(b, _visit([["nunca"]]), robots, gate, sleep=c.sleep)


def test_403_nao_repete_e_robots_proibido_nao_visita():
    c, robots, gate = _env()
    visits = [Blocked("HTTP 403")]
    a = Source("page", "Loja", "https://loja.com/a", "https://loja.com/a")
    with pytest.raises(Blocked):
        polite_visit(a, _visit(visits), robots, gate, sleep=c.sleep)
    p = Source("page", "Outra", "https://outra.com/private/x", "https://outra.com/private/x")
    with pytest.raises(Blocked, match="robots.txt"):
        polite_visit(p, _visit([["nunca"]]), robots, gate, sleep=c.sleep)


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _http_error(code, retry_after=None):
    headers = {"Retry-After": retry_after} if retry_after else {}
    return urllib.error.HTTPError("https://feed/x", code, "erro", headers, None)


def test_feed_backoff_429_e_5xx():
    seq = [_http_error(429, "7"), _http_error(503), Resp(b"dados")]
    slept = []

    def opener(req, timeout):
        r = seq.pop(0)
        if isinstance(r, Exception):
            raise r
        return r
    data = polite.fetch_bytes("https://feed/x", sleep=slept.append, opener=opener)
    assert data == b"dados" and slept[0] == 7 and len(slept) == 2


def test_feed_403_sobe_na_hora():
    calls = []

    def opener(req, timeout):
        calls.append(req.get_header("User-agent"))
        raise _http_error(403)
    with pytest.raises(urllib.error.HTTPError):
        polite.fetch_bytes("https://feed/x", sleep=lambda s: None, opener=opener)
    assert len(calls) == 1 and calls[0].startswith("PromoTracker/")
