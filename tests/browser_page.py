"""Abre um HTML de fixture no Chromium, sem acesso à rede."""
import contextlib
import os

from conftest import FIXTURES


@contextlib.contextmanager
def fixture_page(name):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        exe = os.environ.get("PW_CHROMIUM")
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        pg = b.new_page()
        pg.route("**/*", lambda r: r.abort())
        pg.set_content((FIXTURES / name).read_text(), wait_until="domcontentloaded")
        try:
            yield pg
        finally:
            b.close()
