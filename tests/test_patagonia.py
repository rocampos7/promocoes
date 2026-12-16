import os
import pytest
from conftest import FIXTURES

playwright = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def page():
    with playwright.sync_playwright() as p:
        exe = os.environ.get("PW_CHROMIUM")
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        pg = b.new_page()
        pg.route("**/*", lambda r: r.abort())       # teste offline
        pg.set_content((FIXTURES / "patagonia_tiles.html").read_text(), wait_until="domcontentloaded")
        yield pg
        b.close()


def test_extrai_so_cores_em_promocao(page):
    from tracker.sites.patagonia import extract
    items = extract(page)
    assert len(items) == 2
    a = next(i for i in items if "84684" in i["url"])
    assert a["name"] == "W's Down Sweater™ – Wool White"
    assert (a["price"], a["old_price"]) == (194.99, 279.0)
    assert a["url"] == "https://www.patagonia.com/product/womens-down-sweater-insulated-jacket/84684.html?dwvar_84684_color=WLWT"
    assert "84684_WLWT.jpg" in a["image"]          # foto da cor certa
    assert all(i["price"] < i["old_price"] for i in items)
