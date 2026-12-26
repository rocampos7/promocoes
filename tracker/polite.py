"""Boas maneiras com os sites: identificação, robots.txt, intervalo por domínio e backoff.

- **Identificação.** Todo acesso leva o token `PromoTracker/<versão>`. Com a variável
  PROMO_TRACKER_CONTACT (URL do projeto ou e-mail), ele vira `PromoTracker/1.1 (+contato)`,
  para que a equipe da loja saiba quem é e como pedir para parar.
- **robots.txt** (RFC 9309, com curingas `*` e `$`). Lido uma vez por domínio a cada execução. Página proibida não é
  visitada. robots.txt com 4xx (inclusive 403) = sem regras; com 5xx ou sem resposta = tudo
  proibido nesta execução, como manda a RFC.
- **Uma página por vez, com intervalo** de pelo menos PROMO_TRACKER_MIN_INTERVAL segundos
  (padrão 20) entre páginas do mesmo domínio, ou o Crawl-delay do robots.txt, se maior.
- **429 / Retry-After.** Respeita o Retry-After. Se a espera pedida for longa, ou se o domínio
  recusar de novo, desiste do domínio até a próxima execução (não insiste nas outras páginas).
- **403 nunca é repetido**: é uma decisão da loja, não um excesso momentâneo.
"""
import email.utils
import logging
import os
import random
import re
import time
import urllib.error
import urllib.request
from urllib.parse import quote, unquote, urlsplit

log = logging.getLogger("tracker")

TOKEN = "PromoTracker"
VERSION = "1.1"
MAX_RETRY_AFTER = 120       # s: se a loja pedir para esperar mais que isso, fica para amanhã
DEFAULT_429_WAIT = 60       # s: 429 sem Retry-After
RETRY_STATUS = {429, 500, 502, 503, 504}


def product_token():
    contact = os.environ.get("PROMO_TRACKER_CONTACT", "").strip()
    return f"{TOKEN}/{VERSION} (+{contact})" if contact else f"{TOKEN}/{VERSION}"


def min_interval():
    try:
        return float(os.environ.get("PROMO_TRACKER_MIN_INTERVAL", 20))
    except ValueError:
        return 20.0


def host_key(url):
    return urlsplit(url).netloc.lower().removeprefix("www.")


def retry_after_seconds(value, now=None):
    """Retry-After em segundos ("120" ou data HTTP). None se ausente ou inválido."""
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        when = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    now = time.time() if now is None else now
    return max(0.0, when.timestamp() - now)


def backoff_delay(attempt, base=5.0, cap=300.0, rng=random.random):
    """Backoff exponencial com jitter total: espera aleatória entre 0 e base·2^tentativa."""
    return rng() * min(cap, base * 2 ** attempt)


def _get(url, timeout):
    """GET simples: devolve (status, corpo). Erros HTTP viram status; erros de rede, status None."""
    req = urllib.request.Request(url, headers={"User-Agent": product_token()})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except (urllib.error.URLError, TimeoutError, OSError):
        return None, b""


def _rule_regex(path):
    """Caminho de regra do robots.txt -> regex: `*` = qualquer sequência, `$` final = fim."""
    end = path.endswith("$")
    body = path[:-1] if end else path
    return re.compile("".join(".*" if ch == "*" else re.escape(ch) for ch in body) + ("$" if end else ""))


def _norm(path):
    """Normaliza %XX para comparar regra e URL do mesmo jeito (RFC 9309 §2.2.2)."""
    return quote(unquote(path), safe="/?=&*$:@!,;+~-._")


class RobotsRules:
    """Regras de um robots.txt segundo a RFC 9309: grupos por user-agent, curingas `*` e `$`,
    a regra mais longa vence e, no empate, Allow vence. Crawl-delay (não padrão) também é lido."""

    def __init__(self, text="", allow_all=False, disallow_all=False):
        self.allow_all, self.disallow_all = allow_all, disallow_all
        self.groups = []                    # [(agentes, regras, crawl_delay)]
        agents, rules, delay, in_rules = [], [], None, False
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, value = (x.strip() for x in line.split(":", 1))
            key = key.lower()
            if key == "user-agent":
                if in_rules:                # começa um grupo novo
                    self.groups.append((agents, rules, delay))
                    agents, rules, delay, in_rules = [], [], None, False
                agents.append(value.lower())
            elif key in ("allow", "disallow") and agents:
                in_rules = True
                if value:                   # "Disallow:" vazio não proíbe nada
                    rules.append((key == "allow", _norm(value)))
            elif key == "crawl-delay" and agents:
                in_rules = True
                try:
                    delay = float(value)
                except ValueError:
                    pass
        if agents:
            self.groups.append((agents, rules, delay))

    def _group(self, agent):
        agent = agent.lower()
        specific = [g for g in self.groups if agent in g[0]]
        chosen = specific or [g for g in self.groups if "*" in g[0]]
        rules = [r for g in chosen for r in g[1]]
        delays = [g[2] for g in chosen if g[2] is not None]
        return rules, (max(delays) if delays else None)

    def can_fetch(self, agent, url):
        if self.disallow_all:
            return False
        if self.allow_all:
            return True
        parts = urlsplit(url)
        target = _norm((parts.path or "/") + (f"?{parts.query}" if parts.query else ""))
        if target == "/robots.txt":
            return True
        best = None                         # (comprimento, é_allow)
        for is_allow, path in self._group(agent)[0]:
            if _rule_regex(path).match(target):
                cand = (len(path), is_allow)
                if best is None or cand > best:
                    best = cand
        return best is None or best[1]

    def crawl_delay(self, agent):
        return self._group(agent)[1]


class Robots:
    """robots.txt de cada domínio, lido uma vez por execução."""

    def __init__(self, fetch=_get, agent=TOKEN, timeout=20):
        self._fetch, self._agent, self._timeout = fetch, agent, timeout
        self._cache = {}

    def _rules(self, url):
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._cache:
            status, body = self._fetch(origin + "/robots.txt", self._timeout)
            if status is not None and 200 <= status < 300:
                rules, note = RobotsRules(body.decode("utf-8", errors="replace")), None
            elif status is not None and 400 <= status < 500:
                # RFC 9309 §2.3.1.3: "unavailable" = sem restrições
                rules, note = RobotsRules(allow_all=True), f"robots.txt respondeu {status}; tratado como sem regras"
            else:
                # RFC 9309 §2.3.1.4: "unreachable" = tudo proibido
                rules = RobotsRules(disallow_all=True)
                note = f"robots.txt inacessível (HTTP {status}); domínio pulado nesta execução"
            if note:
                log.info("%s: %s", parts.netloc, note)
            self._cache[origin] = (rules, note)
        return self._cache[origin]

    def allowed(self, url):
        """(permitido, motivo_se_não)."""
        rules, note = self._rules(url)
        if rules.can_fetch(self._agent, url):
            return True, None
        return False, note or f"robots.txt não permite {urlsplit(url).path or '/'} para {self._agent}"

    def crawl_delay(self, url):
        return self._rules(url)[0].crawl_delay(self._agent)


_SHARED_ROBOTS = None


def shared_robots():
    """Uma cópia por execução, para a coleta e os extratores não buscarem o robots.txt duas vezes."""
    global _SHARED_ROBOTS
    if _SHARED_ROBOTS is None:
        _SHARED_ROBOTS = Robots()
    return _SHARED_ROBOTS


class HostGate:
    """Intervalo mínimo entre visitas ao mesmo domínio e "disjuntor": depois que um domínio
    recusa, as outras páginas dele não são visitadas nesta execução."""

    def __init__(self, interval=None, clock=time.monotonic, sleep=time.sleep):
        self.interval = min_interval() if interval is None else interval
        self._clock, self._sleep = clock, sleep
        self._last, self._closed = {}, {}

    def wait(self, host, crawl_delay=None):
        gap = max(self.interval, crawl_delay or 0)
        if host in self._last:
            remaining = gap - (self._clock() - self._last[host])
            if remaining > 0:
                log.info("aguardando %.0fs antes de voltar a %s", remaining, host)
                self._sleep(remaining)

    def done(self, host):
        self._last[host] = self._clock()

    def close(self, host, reason):
        self._closed.setdefault(host, reason)

    def closed(self, host):
        return self._closed.get(host)


def fetch_bytes(url, timeout=120, attempts=4, sleep=time.sleep, opener=urllib.request.urlopen):
    """GET com backoff exponencial para 429/5xx e falhas de rede, respeitando Retry-After.
    403 e outros 4xx sobem na hora: repetir não muda a resposta e só pesa para o servidor."""
    req = urllib.request.Request(url, headers={"User-Agent": product_token()})
    for attempt in range(attempts):
        try:
            with opener(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            if e.code not in RETRY_STATUS or attempt == attempts - 1:
                raise
            wait = retry_after_seconds(e.headers.get("Retry-After") if e.headers else None)
            if wait is not None and wait > MAX_RETRY_AFTER:
                raise
            reason = f"HTTP {e.code}"
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt == attempts - 1:
                raise
            wait, reason = None, type(e).__name__
        if wait is None:
            wait = backoff_delay(attempt)
        log.info("%s em %s; nova tentativa em %.0fs (%d/%d)",
                 reason, host_key(url), wait, attempt + 2, attempts)
        sleep(wait)
