"""The example backend (examples/minimal_backend) against the real tool functions of server.py.

No network: SiteAPI talks to the example Starlette app through httpx.ASGITransport. The checks are that the
backend's responses have exactly the shapes server.py reads (docs/API.md) and that links in tool results are
built from MCP_PUBLIC_SITE.
"""
from __future__ import annotations

import asyncio
import importlib.util
import sys
from pathlib import Path

import pytest

pytest.importorskip("mcp")
import httpx  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
PUBLIC = "http://127.0.0.1:8001"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


srv = _load("paydadosh_mcp_server_example_test", HERE / "server.py")
backend = _load("paydadosh_minimal_backend", HERE / "examples" / "minimal_backend" / "app.py")


@pytest.fixture()
def tool(tmp_path, monkeypatch):
    """tool(name, *args) → structuredContent of a real tool call; a fresh State per call (own event loop)."""
    monkeypatch.setattr(srv, "PUBLIC_SITE", PUBLIC)

    def run(name: str, *args):
        async def go():
            api = srv.SiteAPI(base="http://backend", transport=httpx.ASGITransport(app=backend.app), feed_key="")
            srv.STATE = srv.State(api=api, journal=srv.Journal(tmp_path, salt="test-salt"))
            try:
                return await getattr(srv, name)(None, *args)
            finally:
                await api.aclose()
                srv.STATE = None
        return asyncio.run(go()).structuredContent

    return run


def _urls(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("url", "report_url"):
                yield v
            else:
                yield from _urls(v)
    elif isinstance(obj, list):
        for x in obj:
            yield from _urls(x)


def own_links(out) -> bool:
    urls = list(_urls(out))
    return bool(urls) and all(u.startswith(PUBLIC + "/") for u in urls)


def test_search_dictionary(tool):
    out = tool("search_dictionary", "mavo")
    assert out["found"] is True and out["entries"][0]["term"] == "mavo"
    first = out["entries"][0]
    assert first["url"] == PUBLIC + "/word/1-mavo"
    assert first["report_url"] == PUBLIC + "/word/1-mavo#word-report-error"
    assert first["sources"] == ["TOY26"] and first["noun_class"] == "a" and first["examples"]
    assert out["url"] == PUBLIC + "/?q=mavo" and own_links(out)


def test_search_dictionary_gloss_form_and_miss(tool):
    assert tool("search_dictionary", "water", "rus_to_ing")["entries"][0]["term"] == "mavo"
    form = tool("search_dictionary", "maviri")
    assert form["found"] is True and form["entries"] == [] and form["wordform_of"][0]["lemma"] == "mavo"
    assert form["wordform_of"][0]["url"] == PUBLIC + "/word/1-mavo"
    miss = tool("search_dictionary", "mavu")
    assert miss["found"] is False and miss["suggestions"][0]["word"] == "mavo" and own_links(miss)


def test_search_terms(tool):
    out = tool("search_terms", ["kelu", "kelri", "zzzz"])
    assert out["found"] is True and out["count"] == 3 and out["found_count"] == 2
    kelu, kelri, zzzz = out["items"]
    assert kelu["headword"] == "kelu" and kelu["url"] == PUBLIC + "/word/2-kelu"
    assert kelri["headword"] == "kelu" and "note" in kelri
    assert zzzz["found"] is False and zzzz["url"] == PUBLIC + "/?q=zzzz"
    assert tool("search_terms", ["zzzz"])["found"] is False


def test_analyze_word(tool):
    out = tool("analyze_word", "maviri")
    assert out["found"] is True
    a = out["analysis"]
    assert a["lemma"] == "mavo" and a["is_form"] is True and a["confidence"] == "high"
    assert a["url"] == PUBLIC + "/word/1-mavo" and out["has_paradigm"] is True
    assert out["examples"][0]["ing"] == "Ota mavo sunem." and out["examples"][0]["translation"] == "verified"
    homonym = tool("analyze_word", "tasa")
    assert len(homonym["dictionary_entries"]) == 2 and homonym["other_analyses"]
    miss = tool("analyze_word", "qqqq")
    assert miss["found"] is False and miss["url"] == PUBLIC + "/razbor?q=qqqq"


def test_get_paradigm(tool):
    noun = tool("get_paradigm", "kelri")
    assert noun["found"] is True and noun["lemma"] == "kelu" and noun["noun_class"]["raw"] == "o"
    assert [r["slot"] for r in noun["rows"]] == ["Nom", "Gen", "Pl"]
    assert noun["url"] == PUBLIC + "/word/2-kelu" and own_links(noun)
    verb = tool("get_paradigm", "tasa", "verb")                # homonym: pos hint picks the verb
    assert verb["part_of_speech"] == "verb" and verb["rows"][1]["forms"][0] == {"form": "tasem", "tier": "verified"}
    assert tool("get_paradigm", "tasa", "any", 3)["part_of_speech"] == "noun"      # entry_id picks the noun
    assert tool("get_paradigm", "mavo", "verb")["found"] is False     # no verb reading: not the noun's table
    main = tool("get_paradigm", "tasa", "verb", 0, True)       # main_only drops the non-principal Caus row
    assert "Caus" not in [r["slot"] for r in main["rows"]]
    assert tool("get_paradigm", "ota")["found"] is False       # a word without forms
    assert tool("get_paradigm", "qqqq")["found"] is False


def test_check_ingush_text(tool):
    out = tool("check_ingush_text", "Ota mavo blorp")
    assert out["found"] is True and out["checked_words"] == 3 and out["all_confirmed"] is False
    assert out["unknown_words"] == ["blorp"]
    ota, mavo, blorp = out["words"]
    assert mavo["verdict"] == "confirmed" and mavo["report_url"] == PUBLIC + "/word/1-mavo#word-report-error"
    assert blorp["verdict"] == "unverified" and blorp["url"] == PUBLIC + "/razbor?q=blorp"
    assert own_links(out)
    homonym = tool("check_ingush_text", "tasa")["words"][0]
    assert "card" not in homonym and homonym["url"] == PUBLIC + "/razbor?q=tasa"
    assert tool("check_ingush_text", "Ota mavo")["all_confirmed"] is True
    assert tool("check_ingush_text", "123")["found"] is False


def test_check_spelling(tool):
    out = tool("check_spelling", "Ota mavu sunem")
    assert out["found"] is True and out["errors"] == 1 and out["all_correct"] is False
    assert out["issues"][0]["word"] == "mavu" and out["issues"][0]["suggestions"][0] == "mavo"
    assert out["issues"][0]["url"] == PUBLIC + "/razbor?q=mavo" and out["url"] == PUBLIC + "/spellcheck"
    assert tool("check_spelling", "Ota mavo sunem")["all_correct"] is True


def test_missing_endpoint_is_unavailable_not_not_found(tool):
    from mcp.server.fastmcp.exceptions import ToolError

    with pytest.raises(ToolError, match="temporarily unavailable \\(HTTP 404\\)"):
        tool("number_to_words", "44")
    semantic = tool("find_examples", "mavo", "semantic")       # the one tool that treats 404 as "not available"
    assert semantic["found"] is False and semantic["available"] is False


def test_feed_key(tmp_path, monkeypatch):
    monkeypatch.setattr(backend, "FEED_KEY", "s3cret")

    async def go(key: str) -> int:
        api = srv.SiteAPI(base="http://backend", transport=httpx.ASGITransport(app=backend.app), feed_key=key)
        try:
            await api.get("/api/mcp-feed/v1/search", {"q": "mavo", "direction": "auto", "limit": 5})
            return 200
        except srv.UpstreamError as exc:
            return int(str(exc).split()[-1])
        finally:
            await api.aclose()

    assert asyncio.run(go("s3cret")) == 200 and asyncio.run(go("wrong")) == 403


def test_pages_open():
    from starlette.testclient import TestClient

    with TestClient(backend.app) as c:
        assert "water" in c.get("/word/1-mavo").text
        assert "mavo" in c.get("/", params={"q": "maviri"}).text
        assert c.get("/api/app/v1/corpus", params={"q": "mavo"}).status_code == 404
