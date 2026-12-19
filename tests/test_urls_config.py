from tracker.urls import clean_url, store_name
from tracker.config import load_sources


def test_clean_url_remove_rastreamento():
    u = ("https://www.columbia.com/?mid=paidsearch&nid=WP&gad_source=1&gclid=X&utm_source=g"
         "&s_kwcid=1&gbraid=y&color=blue")
    assert clean_url(u) == "https://www.columbia.com/?color=blue"
    assert clean_url("https://WWW.Patagonia.com/gift-guide/#topo") == "https://www.patagonia.com/gift-guide/"


def test_store_name():
    assert store_name("https://www.thenorthface.com/en-us") == "thenorthface"


def test_sites_txt(tmp_path, monkeypatch):
    f = tmp_path / "sites.txt"
    f.write_text("# comentário\n\nhttps://www.patagonia.com/shop/web-specials?utm_source=x\n"
                 'feed "The North Face" ${TNF}\nfeed "Columbia" ${SEM_VALOR}\n')
    monkeypatch.setenv("TNF", "https://feeds.example/tnf.csv?token=segredo")
    monkeypatch.delenv("SEM_VALOR", raising=False)
    sources, warnings = load_sources(f)
    assert [(s.kind, s.store) for s in sources] == [("page", "Patagonia"), ("feed", "The North Face")]
    assert sources[0].url == "https://www.patagonia.com/shop/web-specials"
    assert sources[1].url.endswith("token=segredo")
    assert "segredo" not in sources[1].label          # o segredo não vai para o JSON/site
    assert len(warnings) == 1 and "SEM_VALOR" in warnings[0]


def test_prefixo_local(tmp_path):
    f = tmp_path / "sites.txt"
    f.write_text("https://a.com/sale\nlocal https://www.patagonia.com/shop/web-specials\n")
    (a, b), _ = load_sources(f)
    assert not a.local and b.local and b.store == "Patagonia" and b.url.endswith("/web-specials")
