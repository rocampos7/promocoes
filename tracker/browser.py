"""Abre páginas com Playwright e detecta bloqueios (sem tentar contorná-los)."""
import os
import re
from contextlib import contextmanager
from playwright.sync_api import sync_playwright

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36 PromoTracker/1.0")

BLOCK_PATTERNS = re.compile(
    r"access denied|access to this page has been denied|press & hold|before we continue|request blocked|are you a robot|verify you are human|captcha|"
    r"pardon our interruption|unusual traffic|bot detection|px-captcha|perimeterx|"
    r"incapsula|cf-challenge|just a moment\.\.\.", re.I)


UNAVAILABLE_PATTERNS = re.compile(
    r"system maintenance|we.re working on it|temporarily unavailable|service unavailable|"
    r"under maintenance|our server needed a quick nap", re.I)


class Blocked(Exception):
    """A loja recusou o acesso automatizado (anti-robô, 403, 429)."""


class Unavailable(Exception):
    """A loja respondeu com página de erro/manutenção."""


@contextmanager
def browser():
    with sync_playwright() as p:
        exe = os.environ.get("PW_CHROMIUM")  # opcional: navegador já instalado
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        ctx = b.new_context(user_agent=UA, locale="en-US", viewport={"width": 1366, "height": 900})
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
