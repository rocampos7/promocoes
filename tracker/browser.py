"""Abre páginas com Playwright e detecta bloqueios (sem tentar contorná-los)."""
import os
import re
from contextlib import contextmanager
from playwright.sync_api import sync_playwright

from .polite import product_token, retry_after_seconds

# Base de navegador comum (as lojas montam a página para ela) + identificação do robô.
UA_BASE = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")

BLOCK_PATTERNS = re.compile(
    r"access denied|access to this page has been denied|press & hold|before we continue|request blocked|are you a robot|verify you are human|captcha|"
    r"pardon our interruption|unusual traffic|bot detection|px-captcha|perimeterx|"
    r"incapsula|cf-challenge|just a moment\.\.\.", re.I)


UNAVAILABLE_PATTERNS = re.compile(
    r"system maintenance|we.re working on it|temporarily unavailable|service unavailable|"
    r"under maintenance|our server needed a quick nap", re.I)


class Blocked(Exception):
    """A loja recusou o acesso automatizado (anti-robô, 403, 429)."""


class RateLimited(Blocked):
    """HTTP 429: a loja pediu para ir mais devagar. retry_after em segundos, se informado."""

    def __init__(self, message, retry_after=None):
        super().__init__(message)
        self.retry_after = retry_after


class Unavailable(Exception):
    """A loja respondeu com página de erro/manutenção."""


class Partial(Exception):
    """A listagem carregou só em parte. Leva os itens que vieram; a fonte vira "parcial"
    e nada dela é marcado como SAIU nesse dia."""

    def __init__(self, items, message):
        super().__init__(message)
        self.items = items


@contextmanager
def browser():
    with sync_playwright() as p:
        exe = os.environ.get("PW_CHROMIUM")  # opcional: navegador já instalado
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        ctx = b.new_context(user_agent=f"{UA_BASE} {product_token()}", locale="en-US", viewport={"width": 1366, "height": 900})
        try:
            yield ctx
        finally:
            b.close()


def load(ctx, url, wait_ms=4000, scrolls=4):
    """Carrega a página, rola para disparar lazy-loading e devolve (page, status).
    Lança Blocked se a loja recusar o acesso."""
    page = ctx.new_page()
    resp = page.goto(url, wait_until="domcontentloaded", timeout=60000)
    status = resp.status if resp else None
    if status == 429:
        retry = retry_after_seconds(resp.headers.get("retry-after"))
        page.close()
        raise RateLimited(f"HTTP 429 (Retry-After: {resp.headers.get('retry-after') or '—'})", retry)
    page.wait_for_timeout(wait_ms)
    title = page.title()
    text = title + " " + _all_text(page)
    m = BLOCK_PATTERNS.search(text)
    if status in (401, 403, 429) or m:
        motivo = f"padrão {m.group(0)!r}" if m else "sem padrão conhecido"
        raise Blocked(f"HTTP {status}, título {title!r}, {motivo}")
    m = UNAVAILABLE_PATTERNS.search(text)
    if (status and status >= 500) or m:
        raise Unavailable(f"HTTP {status}, título {title!r}, {m.group(0)!r}" if m else f"HTTP {status}")
    for _ in range(scrolls):
        page.mouse.wheel(0, 4000)
        page.wait_for_timeout(800)
    return page, status


def _all_text(page):
    """Texto visível da página e de todos os iframes (desafios anti-robô costumam ficar em iframes)."""
    parts = []
    for f in page.frames:
        try:
            parts.append(f.inner_text("body", timeout=2000)[:5000])
        except Exception:
            pass
    return " ".join(parts)


def jsonld_blocks(page):
    return page.eval_on_selector_all(
        'script[type="application/ld+json"]', "els => els.map(e => e.textContent)")


def expand(page, item_selector, more_button=None, max_rounds=25, pause_ms=1500, errors=None):
    """Carrega a listagem inteira como um visitante faria: rola até o fim e clica em
    "ver mais" até o número de itens parar de crescer. Devolve quantos itens ficaram.
    Problemas no clique vão para a lista `errors`, se dada (para diagnóstico)."""
    last, stable = -1, 0
    for _ in range(max_rounds):
        # rola até o último item (dispara listas que crescem ao chegar no fim da grade)
        # e depois até o fim da página
        page.evaluate("""sel => {
            const items = document.querySelectorAll(sel);
            if (items.length) items[items.length - 1].scrollIntoView({block: "end"});
        }""", item_selector)
        page.wait_for_timeout(pause_ms)
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(pause_ms // 3)
        if more_button:
            _click_more(page, page.locator(more_button).first, errors)
            page.wait_for_timeout(pause_ms)
        n = page.locator(item_selector).count()
        stable = stable + 1 if n == last else 0
        if stable >= 2:          # duas rodadas sem crescer: acabou
            break
        last = n
    return last


def _click_more(page, btn, errors):
    try:
        if not (btn.count() and btn.is_visible()):
            return
    except Exception:
        return
    try:
        btn.scroll_into_view_if_needed(timeout=5000)
        btn.click(timeout=5000)
        return
    except Exception as e:
        if errors is not None:
            errors.append(f"clique: {str(e).splitlines()[0][:150]}")
    # Algo cobriu o botão (pop-up de newsletter, cookies...): fecha com Esc, como um
    # visitante faria, e aciona o botão diretamente.
    try:
        page.keyboard.press("Escape")
        page.wait_for_timeout(500)
        btn.dispatch_event("click")
    except Exception as e:
        if errors is not None:
            errors.append(f"clique direto: {str(e).splitlines()[0][:150]}")


def debug_screenshot(page, name):
    """Salva captura em debug/ (o GitHub Actions anexa à execução quando há problema)."""
    import pathlib
    try:
        d = pathlib.Path("debug")
        d.mkdir(exist_ok=True)
        page.screenshot(path=str(d / f"{name}.png"), full_page=False)
    except Exception:
        pass


def sweep(page, step_ratio=0.8, pause_ms=350, max_steps=200):
    """Percorre a página de cima a baixo, uma tela por vez, para que sites que só
    desenham o que está visível (listas virtualizadas) montem todos os cartões."""
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(pause_ms)
    for _ in range(max_steps):
        done = page.evaluate(f"""() => {{
            window.scrollBy(0, Math.round(window.innerHeight * {step_ratio}));
            return window.scrollY + window.innerHeight >= document.body.scrollHeight - 2;
        }}""")
        page.wait_for_timeout(pause_ms)
        if done:
            break
