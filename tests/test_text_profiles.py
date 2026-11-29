"""Text profiles of server.py (MCP_TEXT_PROFILE, MCP_INSTRUCTIONS_FILE): read at startup, no code edits.

* `ingush` (default) must behave exactly as 1.2.0: a parity check against a frozen copy of the 1.2.0 functions.
* `generic` keeps the text as typed (no palochka folding) and treats any Unicode letter as part of a word.

Every profile is a separate copy of server.py loaded with its own environment, as a real start would do.
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
import unicodedata
from pathlib import Path

import pytest

pytest.importorskip("mcp")
import httpx  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
P = "Ӏ"            # U+04C0, the palochka the Ingush profile writes
p = "ӏ"            # U+04CF, lowercase
ENV = ("MCP_TEXT_PROFILE", "MCP_INSTRUCTIONS_FILE")
_seq = iter(range(10_000))


def load_server(mp: pytest.MonkeyPatch, **env: str):
    """A fresh copy of server.py started with exactly these profile variables."""
    for k in ENV:
        mp.delenv(k, raising=False)
    for k, v in env.items():
        mp.setenv(k, v)
    name = f"paydadosh_mcp_server_profile_{next(_seq)}"
    spec = importlib.util.spec_from_file_location(name, HERE / "server.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    try:
        spec.loader.exec_module(mod)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return mod


@pytest.fixture(scope="module")
def ing():
    with pytest.MonkeyPatch.context() as mp:
        return load_server(mp)


@pytest.fixture(scope="module")
def gen():
    with pytest.MonkeyPatch.context() as mp:
        return load_server(mp, MCP_TEXT_PROFILE="generic")


# ── frozen reference: the 1.2.0 functions, copied verbatim (do not edit) ───────────────────────
_CYR = "Ѐ-ӿԀ-ԯ"
_REF_PAL_LETTER = re.compile(rf"(?<=[{_CYR}])[IliіІ|]|(?<![A-Za-z])[IliіІ|](?=[{_CYR}])")
_REF_PAL_DIGIT = re.compile(rf"(?<=[{_CYR}])1(?!\d)|(?<!\d)1(?=[{_CYR}])")
_REF_INVISIBLE = re.compile("[​-‏⁠﻿­]")
_REF_LETTER = re.compile(rf"[{_CYR}A-Za-z]")
_REF_KEEP_AS_IS = {"url", "path", "report_url"}


def ref_normalize_query(text: str) -> str:
    s = _REF_INVISIBLE.sub("", text or "")
    s = " ".join(s.split())
    s = s.replace("ӏ", P)
    s = _REF_PAL_LETTER.sub(P, s)
    return _REF_PAL_DIGIT.sub(P, s)


def ref_display(obj):
    if isinstance(obj, str):
        return obj.replace("ӏ", P)
    if isinstance(obj, list):
        return [ref_display(x) for x in obj]
    if isinstance(obj, dict):
        return {k: (v if k in _REF_KEEP_AS_IS else ref_display(v)) for k, v in obj.items()}
    return obj


def ref_wkey(s: str) -> str:
    return ref_normalize_query(s).lower().replace(P.lower(), "ӏ").replace(P, "ӏ")


def ref_has_whole_word(text: str, keys: list[str]) -> bool:
    if not keys:
        return True
    words = re.findall(rf"[{_CYR}A-Za-z]+", ref_wkey(text))
    return any(k in words for k in keys)


def ref_whole_word_hit(parts) -> bool:
    if not isinstance(parts, list):
        return True
    for i, part in enumerate(parts):
        if not (isinstance(part, (list, tuple)) and len(part) > 1 and part[1]):
            continue
        before = str(parts[i - 1][0]) if i > 0 else ""
        after = str(parts[i + 1][0]) if i + 1 < len(parts) else ""
        if not (before and _REF_LETTER.match(before[-1])) and not (after and _REF_LETTER.match(after[0])):
            return True
    return False


# ── fixed tricky inputs (~230) ─────────────────────────────────────────────────────────────────
MANUAL = [
    "кIант", "к1ант", "кlант", "к|ант", "кӏант", "кӀант", "гIалгIай", "Iовдал", "1941 шу", "Jack London",
    "  дог​  ", "літо", "Літо", "літопис", "ІІІ", "I", "l", "|", "1", "11", "1а", "а1", "а11", "11а", "а1б",
    "а 1 б", "iPhone", "iPhone дIа", "Ilya Ильич", "дIа-дIа", "ДIа", "ДІА", "кӏ1нт", "кIIант", "к||ант", "aI",
    "Iа", "Ia", "яI", "lя", "Ял", "ял1", "1-й", "1й", "№1", "1.5", "1,5 кг", "2021г", "1941-гIа", P, p, p + p,
    "кӀ", "﻿дог", "до­г", "до‌г", "до‍г", "‎дог‏", "дог\t\nкант", "", "   ",
    "сIа ко1 бIарг", "Mixed кIант and Kant", "x|y", "a|я", "я|a", "|я|", "1я1", "я1я", "Ⅰ", "ⅼ", "ǀ", "ı", "İ",
    "ꙇ", P + "I", "ії", "їжак", "сіль", "Київ", "Іван", "Ұлы", "қазақ і", "ґ", "ў", "Ӏовдал", "еI", "ЕI", p + "а",
    "сI" + p, "ა1ბ", "სახლი", "ეს სახლი დიდია", "სახლიდან", "سلام", "می‌روم", "é1", "1é", "café",
    "café", "а́ га", "а́", "гIа́", "1́", "Íа", "ЁI", "ёl", "Ԁl", "lԀ", "Ѐ1",
    "слово_x", "слово1", "м'ясо", "кхо1", "1кхо", "к1", "1к", "ДОГ", "Дог дика да цун.", "дог кант",
]
LOOKALIKES = ["I", "l", "i", "і", "І", "|", "1", p, P]
CONTEXTS = [("к", "ант"), ("", "а"), ("а", ""), ("a", "я"), ("я", "a"), ("1", "я"), ("я", "1"), (" ", "а"),
            ("а", " "), ("A", "B"), ("9", "а"), ("а", "9")]
INPUTS = MANUAL + [f"{a}{ch}{b}" for ch in LOOKALIKES for a, b in CONTEXTS]
KEYS = ["кӏант", "дог", "лӏто", "літо", "а", "га", "сӏа", "jack", "london", "ант", "ӏа", "სახლი", "1941", "шу",
        "слово", "a", "я", "iphone", "дӏа", "café", "روم", "кхо", "к"]


def test_inputs_are_a_fixed_list_of_about_two_hundred():
    assert 200 <= len(INPUTS) <= 260 and len(set(INPUTS)) > 200


def test_ingush_parity_normalize_and_display(ing):
    assert ing.TEXT_PROFILE == "ingush"
    for s in INPUTS:
        assert ing.normalize_query(s) == ref_normalize_query(s), repr(s)
        assert ing.display(s) == ref_display(s), repr(s)
        assert ing._wkey(s) == ref_wkey(s), repr(s)
    nested = {"a": INPUTS, "url": INPUTS[:5], "path": p, "report_url": p, "n": [{"x": s} for s in INPUTS], "k": 3}
    assert ing.display(nested) == ref_display(nested)


def test_ingush_parity_whole_word_checks(ing):
    for s in INPUTS:
        assert ing._has_whole_word(s, []) is ref_has_whole_word(s, []) is True
        for k in KEYS:
            key = [ref_wkey(k)]
            assert ing._has_whole_word(s, key) == ref_has_whole_word(s, key), (s, k)
        for cut in range(len(s) + 1):          # the highlight at every position
            for end in range(cut, min(len(s), cut + 4) + 1):
                parts = [[s[:cut], 0], [s[cut:end], 1], [s[end:], 0]]
                assert ing._whole_word_hit(parts) == ref_whole_word_hit(parts), (s, cut, end)
    for odd in (None, "text", [], [["a", 0]], [["x", 1]], [("a", 0), ("b", 1)]):
        assert ing._whole_word_hit(odd) == ref_whole_word_hit(odd)


def test_ingush_profile_behaviour_recorded(ing):
    assert ing.normalize_query("кIант") == f"к{P}ант" and ing.normalize_query("к1ант") == f"к{P}ант"
    assert ing.normalize_query("літо") == f"л{P}то"          # 1.2.0 behaviour, kept in the default profile
    assert ing.display({"lemma": "кӏант", "url": "/word/1-кӏант"}) == {"lemma": f"к{P}ант", "url": "/word/1-кӏант"}
    # the limitation the generic profile fixes: letters outside Cyrillic and A-Z are word breaks
    assert ing._has_whole_word("ეს სახლი დიდია", ["სახლი"]) is False
    assert ing._whole_word_hit([["სახლი", 1], ["დან", 0]]) is True


# ── generic profile ────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("raw", ["літо", "кIант", "к1ант", "кlант", "к|ант", "кӏант", "кӀант", "Iовдал", "Іван",
                                 "1941 шу", "iPhone", p + p, "a|я", "می‌روم", "а́ га"])
def test_generic_keeps_text_as_typed(gen, raw):
    assert gen.normalize_query(raw) == raw
    assert gen.display(raw) == raw


def test_generic_only_cleans_whitespace_and_invisible(gen):
    assert gen.normalize_query("  дог​  ") == "дог"
    assert gen.normalize_query("﻿до­г\t\nкант⁠") == "дог кант"
    assert gen.normalize_query("‎می‌روم‏") == "می‌روم"   # ZWNJ is part of the word
    assert gen.normalize_query("") == "" and gen.normalize_query(None) == ""


def test_display_generic_keeps_lowercase_palochka(gen, ing):
    obj = {"lemma": "кӏант", "rows": [{"form": "дӏа"}], "url": "/word/1-кӏант", "n": 4}
    out = gen.display(obj)
    assert out == obj and out is not obj and out["rows"] is not obj["rows"]      # copied, strings untouched
    assert ing.display(obj)["lemma"] == f"к{P}ант" and ing.display(obj)["rows"][0]["form"] == f"д{P}а"


def test_generic_whole_word_any_script(gen):
    k = [gen._wkey("სახლი")]
    assert gen._has_whole_word("ეს სახლი დიდია", k) is True
    assert gen._has_whole_word("სახლიდან", k) is False
    assert gen._whole_word_hit([["ეს ", 0], ["სახლი", 1], [" დიდია", 0]]) is True
    assert gen._whole_word_hit([["სახლი", 1], ["დან", 0]]) is False
    assert gen._whole_word_hit([["ჩემი ", 0], ["სახლი", 1], ["დან", 0]]) is False
    # Ukrainian і is a letter, not a palochka
    assert gen._has_whole_word("Це літо.", [gen._wkey("літо")]) is True
    assert gen._has_whole_word("Літо!", [gen._wkey("літо")]) is True
    assert gen._has_whole_word("літопис", [gen._wkey("літо")]) is False
    assert gen._whole_word_hit([["", 0], ["літо", 1], ["пис", 0]]) is False
    assert gen._whole_word_hit([["Це ", 0], ["літо", 1], [".", 0]]) is True


def test_generic_combining_marks_belong_to_the_word(gen, ing):
    text = unicodedata.normalize("NFD", "а́ га")            # Cyrillic а + U+0301: no precomposed form
    assert len(text) == 5
    assert gen._has_whole_word(text, [gen._wkey("а́")]) is True
    assert gen._has_whole_word(text, ["а"]) is False               # «а́» is one word, not «а» + break
    assert gen._has_whole_word(text, ["га"]) is True
    assert gen._whole_word_hit([["", 0], ["а", 1], ["́ га", 0]]) is False   # highlight cut before the accent
    assert gen._whole_word_hit([["", 0], ["а́", 1], [" га", 0]]) is True
    assert ing._has_whole_word(text, ["а"]) is True                 # the Ingush profile: the accent is a break
    # composed and decomposed spellings are the same word
    assert gen._has_whole_word("un café noir", [gen._wkey("café")]) is True
    assert gen._has_whole_word("un café noir", [gen._wkey("café")]) is True


def test_generic_digits_underscore_joiners(gen):
    # digits, "_", "-" and "'" stay word breaks, as in the Ingush profile
    assert gen._has_whole_word("слово1", ["слово"]) is True
    assert gen._has_whole_word("слово_x", ["слово"]) is True
    assert gen._whole_word_hit([["", 0], ["слово", 1], ["1", 0]]) is True
    # ZWNJ / ZWJ join: «روم» is not a whole word inside «می‌روم»
    assert gen._has_whole_word("می‌روم", ["روم"]) is False
    assert gen._has_whole_word("می‌روم", [gen._wkey("می‌روم")]) is True
    assert gen._whole_word_hit([["می‌", 0], ["روم", 1]]) is False


def test_generic_words_with_hyphen_apostrophe_geresh_keep_their_examples(gen):
    # the key itself may contain a break character: it is matched as a whole, edges checked on both sides
    for word, text in (("м'ясо", "це м'ясо смачне"), ("м’ясо", "Це м’ясо."), ("будь-який", "будь-який день"),
                       ("aujourd'hui", "C'est aujourd'hui."), ("צה״ל", "עד צה״ל")):
        assert gen._has_whole_word(text, [gen._wkey(word)]) is True, word
    assert gen._has_whole_word("м'ясоруб", [gen._wkey("м'ясо")]) is False
    assert gen._has_whole_word("небудь-який", [gen._wkey("будь-який")]) is False
    # the lenient side stays: "'" and "-" are breaks, so «ясо» is still a whole word inside «м'ясо»
    assert gen._has_whole_word("це м'ясо", ["ясо"]) is True
    # second occurrence counts when the first is inside a longer word
    assert gen._has_whole_word("літопис і літо", [gen._wkey("літо")]) is True
    assert gen._has_whole_word("що-небудь", [""]) is False                    # an empty key never matches


@pytest.mark.parametrize("hit,text", [
    ("房子", [["我的", 0], ["房子", 1], ["很大", 0]]),              # Chinese
    ("บ้าน", [["ฉันมี", 0], ["บ้าน", 1], ["หลังใหญ่", 0]]),          # Thai
    ("ねこ", [["うちの", 0], ["ねこ", 1], ["はかわいい", 0]]),        # Japanese (hiragana)
    ("ລົດ", [["ຂ້ອຍມີ", 0], ["ລົດ", 1], ["ໃໝ່", 0]]),               # Lao
])
def test_generic_scripts_without_spaces_are_not_filtered(gen, ing, hit, text):
    # no word boundaries visible in the letters: the whole-word filter is off for them, as in the Ingush profile
    assert gen._whole_word_hit(text) is True
    assert ing._whole_word_hit(text) is True
    sentence = "".join(t for t, _ in text)
    assert gen._has_whole_word(sentence, [gen._wkey(hit)]) is True
    out = gen.shape_examples({"items": [{"parts": text, "code": "X"}], "total": 1}, hit)
    assert out["found"] is True and out["examples"][0]["ing"] == sentence


def test_generic_suffixes_in_spaced_scripts_are_still_dropped(gen):
    for parts in ([["", 0], ["տուն", 1], ["ը", 0]], [["", 0], ["بيت", 1], ["ي", 0]], [["", 0], ["घर", 1], ["ों", 0]],
                  [["ეს ", 0], ["სახლი", 1], ["დან", 0]]):
        assert gen._whole_word_hit(parts) is False, parts
        assert gen._has_whole_word("".join(t for t, _ in parts), [gen._wkey(parts[1][0])]) is False, parts
    assert gen._whole_word_hit([["το ", 0], ["σπίτι", 1], [" μου", 0]]) is True


# ── through MCP: what the backend receives, what the model sees ────────────────────────────────
HEADERS = {"Accept": "application/json, text/event-stream", "User-Agent": "pytest-ua/1.0",
           "X-Real-IP": "203.0.113.7", "MCP-Protocol-Version": "2025-06-18"}


class Backend:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params) if request.method == "GET" else json.loads(request.content)
        self.calls.append((request.url.path, params))
        if request.url.path == "/api/mcp-feed/v1/search":
            return httpx.Response(200, json={"entries": [{"id": 1, "term": params["q"] + " кӏант", "pos": "n.",
                                                           "definition": "x", "sources": ["TOY26"],
                                                           "path": "/word/1-кӏант"}]})
        return httpx.Response(404)


def _client(mod, tmp_path):
    backend = Backend()
    mod.STATE = mod.State(api=mod.SiteAPI(transport=httpx.MockTransport(backend), feed_key=""),
                          journal=mod.Journal(tmp_path, salt="test-salt"))
    return backend, TestClient(mod.create_app(), base_url="http://127.0.0.1:8010")


def _rpc(c, method, params, rid=1):
    r = c.post("/mcp", json={"jsonrpc": "2.0", "id": rid, "method": method, "params": params}, headers=HEADERS)
    assert r.status_code == 200, r.text
    return r.json()["result"]


def _initialize(c):
    return _rpc(c, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                  "clientInfo": {"name": "pytest", "version": "1"}})


@pytest.mark.parametrize("profile,sent,term", [
    ("generic", "літо", "літо кӏант"),
    ("ingush", f"л{P}то", f"л{P}то к{P}ант"),        # recorded 1.2.0 behaviour
])
def test_search_query_reaches_backend(profile, sent, term, tmp_path, ing, gen):
    mod = gen if profile == "generic" else ing
    backend, c = _client(mod, tmp_path)
    try:
        with c:
            _initialize(c)
            res = _rpc(c, "tools/call", {"name": "search_dictionary", "arguments": {"query": "літо"}}, 2)
    finally:
        mod.STATE = None
    assert backend.calls[-1] == ("/api/mcp-feed/v1/search", {"q": sent, "direction": "auto", "limit": "5"})
    out = res["structuredContent"]
    assert out["entries"][0]["term"] == term and out["query"] == sent


def test_generic_texts_for_the_model(gen, ing, tmp_path):
    _, c = _client(gen, tmp_path)
    try:
        with c:
            init = _initialize(c)
            tools = _rpc(c, "tools/list", {}, 2)["tools"]
    finally:
        gen.STATE = None
    assert init["instructions"] == gen.GENERIC_INSTRUCTIONS
    assert {t["name"] for t in tools} == {name for _, name, _, _ in ing.TOOLS}      # no tool removed
    assert set(gen.GENERIC_TOOL_TEXT) == {name for _, name, _, _ in gen.TOOLS}
    model_text = init["instructions"] + json.dumps([{k: v for k, v in t.items() if k != "name"} for t in tools],
                                                   ensure_ascii=False)
    for word in ("Ingush", "ingush_assistant", "palochka", "Chechen", "Ozdoev", "БДИМТ", "paydadosh", "PaydaDosh",
                 "дог", "кӀант", "vigesimal"):
        assert word not in model_text, word
    assert "found=false" in init["instructions"] and "report_url" in init["instructions"]


# ── switching by environment only ──────────────────────────────────────────────────────────────
def test_default_and_named_profiles(monkeypatch):
    assert load_server(monkeypatch).TEXT_PROFILE == "ingush"
    assert load_server(monkeypatch, MCP_TEXT_PROFILE="ingush").SERVER_INSTRUCTIONS.startswith("PaydaDosh")
    mod = load_server(monkeypatch, MCP_TEXT_PROFILE=" Generic ")
    assert mod.TEXT_PROFILE == "generic" and mod.normalize_query("кIант") == "кIант"
    assert mod.create_mcp().instructions == mod.GENERIC_INSTRUCTIONS


@pytest.mark.parametrize("value", ["ukrainian", "ingush,generic", "generic2", "none"])
def test_unknown_profile_fails_fast(monkeypatch, value):
    with pytest.raises(RuntimeError, match=r"MCP_TEXT_PROFILE=.*use one of: ingush, generic"):
        load_server(monkeypatch, MCP_TEXT_PROFILE=value)


@pytest.mark.parametrize("profile", ["ingush", "generic"])
def test_instructions_file_overrides_any_profile(monkeypatch, tmp_path, profile):
    f = tmp_path / "instructions.txt"
    f.write_bytes("﻿A Georgian dictionary: სახლი.\nAlways cite `sources`.\n\n".encode("utf-8"))
    mod = load_server(monkeypatch, MCP_TEXT_PROFILE=profile, MCP_INSTRUCTIONS_FILE=str(f))
    want = "A Georgian dictionary: სახლი.\nAlways cite `sources`."
    assert mod.SERVER_INSTRUCTIONS == want and mod.create_mcp().instructions == want
    assert mod.TEXT_PROFILE == profile


def test_instructions_file_problems_fail_fast(monkeypatch, tmp_path):
    with pytest.raises(RuntimeError, match="MCP_INSTRUCTIONS_FILE=.*cannot be read"):
        load_server(monkeypatch, MCP_INSTRUCTIONS_FILE=str(tmp_path / "missing.txt"))
    (tmp_path / "empty.txt").write_text(" \n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="MCP_INSTRUCTIONS_FILE=.*is empty"):
        load_server(monkeypatch, MCP_INSTRUCTIONS_FILE=str(tmp_path / "empty.txt"))
    (tmp_path / "latin1.txt").write_bytes("caf\xe9".encode("latin-1"))
    with pytest.raises(RuntimeError, match="cannot be read as UTF-8"):
        load_server(monkeypatch, MCP_INSTRUCTIONS_FILE=str(tmp_path / "latin1.txt"))


def test_profile_is_read_at_startup_only(monkeypatch):
    mod = load_server(monkeypatch, MCP_TEXT_PROFILE="generic")
    monkeypatch.setenv("MCP_TEXT_PROFILE", "ingush")            # changing the variable later changes nothing
    assert mod.normalize_query("літо") == "літо"


@pytest.mark.parametrize("word,sentence", [("м'ясо", "це м'ясо смачне"), ("будь-який", "будь-який день"),
                                           ("房子", "我的房子很大"), ("სახლი", "ეს სახლი დიდია")])
def test_generic_analyze_word_keeps_its_examples(gen, word, sentence):
    raw = {"main": {"lemma": word, "level": "dict"}, "examples": {"rows": [{"ing": sentence, "ru": "x"}], "total": 1}}
    out = gen.shape_analysis(raw, word)
    assert [r["ing"] for r in out.get("examples", [])] == [sentence]
