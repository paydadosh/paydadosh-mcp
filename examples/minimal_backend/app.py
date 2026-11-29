"""Minimal backend for server.py: a template for running the MCP server for another language.

It serves the five endpoints a small dictionary needs (search, search-batch, razbor, check-text, spell) from a
toy word list (words.json, an invented language) plus plain HTML pages, so the links in tool results open.
Response shapes follow docs/API.md. No dependencies beyond what server.py already installs (Starlette).

    python examples/minimal_backend/app.py            # http://127.0.0.1:8001

Set EXAMPLE_FEED_KEY to require the same value in the X-MCP-Feed-Key header (MCP_FEED_KEY in server.py).
"""
from __future__ import annotations

import difflib
import html
import json
import os
import re
from pathlib import Path
from urllib.parse import quote

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.routing import Route

DATA = json.loads((Path(__file__).with_name("words.json")).read_text(encoding="utf-8"))
WORDS: list[dict] = DATA["words"]
BY_ID = {w["id"]: w for w in WORDS}
UD_POS = {"noun": "NOUN", "verb": "VERB", "adj": "ADJ", "pron": "PRON"}   # get_paradigm sends NOUN / VERB / ADJ
FEED_KEY = os.environ.get("EXAMPLE_FEED_KEY", "")
TOKEN = re.compile(r"[^\W\d_]+")   # a "word" of the text: a run of letters


# ── data helpers (replace with your own database) ──────────────────────────────────────────────
def norm(s: str) -> str:
    # server.py has already removed invisible characters and collapsed spaces; your language may need more here
    return " ".join(str(s or "").split()).lower()


def path_of(w: dict) -> str:
    return f"/word/{w['id']}-{quote(w['lemma'])}"


def all_forms(w: dict) -> list[str]:
    return [w["lemma"]] + [f["form"] for f in w["forms"] if f["form"] != w["lemma"]]


def readings(form: str) -> list[tuple[dict, dict | None]]:
    """Every (word, form row) that has this form; the row is None when the form is the lemma itself."""
    out = []
    for w in WORDS:
        if norm(w["lemma"]) == form:
            out.append((w, None))
        else:
            out += [(w, f) for f in w["forms"] if norm(f["form"]) == form]
    return out


def by_gloss(q: str) -> list[dict]:
    """Words whose gloss is the query: "water", "to go" or just "go"."""
    return [w for w in WORDS if q and q in (norm(w["gloss"]), norm(w["gloss"]).removeprefix("to "))]


def suggest(q: str) -> list[str]:
    vocab = sorted({x for w in WORDS for x in all_forms(w)})
    return difflib.get_close_matches(q, vocab, n=5, cutoff=0.6)


def entry(w: dict, full: bool = False) -> dict:
    e = {"id": w["id"], "term": w["lemma"], "pos": w["pos_label"], "definition": w["gloss"],
         "sources": w["sources"], "path": path_of(w)}
    if w.get("class"):
        e["noun_class"] = w["class"]
    if full:   # the first entry of /search also carries principal forms and card examples
        e["main_forms"] = [f"{f['label']}: {f['form']}" for f in w["forms"][:4]]
        e["examples"] = [{"ing": x["text"], "ru": x["translation"]} for x in w.get("examples", [])[:2]]
    return e


def paradigm(w: dict) -> dict | None:
    if not w["forms"]:
        return None
    rows = [{"slot": f["slot"], "label": f["label"], "forms": [{"form": f["form"], "tier": f["tier"]}]}
            for f in w["forms"]]
    p = {"lemma": w["lemma"], "kind": w["pos"], "rows": rows}
    if w.get("class"):
        p["noun_class"] = {"raw": w["class"], "singular": [w["class"]], "plural": w["class"]}
    return p


def ok_key(request: Request) -> bool:
    return not FEED_KEY or request.headers.get("x-mcp-feed-key") == FEED_KEY


def deny() -> JSONResponse:
    return JSONResponse({"error": "forbidden"}, status_code=403)   # any non-200: the tool says "unavailable"


# ── GET /api/mcp-feed/v1/search ─────────────────────────────────────────────────────────────────
async def search(request: Request) -> JSONResponse:
    if not ok_key(request):
        return deny()
    q = norm(request.query_params.get("q", ""))[:100]
    direction = request.query_params.get("direction", "auto")      # auto | ing_to_rus | rus_to_ing
    limit = max(1, min(int(request.query_params.get("limit") or 5), 10))
    found: list[dict] = []
    forms: list[dict] = []
    if direction != "rus_to_ing":                                   # the query is in the language itself
        for w, row in readings(q):
            if row is None:
                found.append(w)
            elif not any(f["lemma"] == w["lemma"] for f in forms):
                forms.append({"lemma": w["lemma"], "pos": w["pos_label"], "entry_id": w["id"], "path": path_of(w)})
    if direction != "ing_to_rus":                                   # the query is in the contact language
        found += [w for w in by_gloss(q) if w not in found]
    entries = [entry(w, full=(i == 0)) for i, w in enumerate(found[:limit])]
    miss = not entries and not forms
    return JSONResponse({"q": q, "direction": direction, "entries": entries, "wordform_of": forms,
                         "suggestions": suggest(q) if miss else []})


# ── POST /api/mcp-feed/v1/search-batch ──────────────────────────────────────────────────────────
async def search_batch(request: Request) -> JSONResponse:
    if not ok_key(request):
        return deny()
    body = await request.json()
    direction = body.get("direction", "auto")
    items = []
    for term in (body.get("terms") or [])[:50]:
        q = norm(term)
        hits = readings(q) if direction != "rus_to_ing" else []
        lemmas = [w for w, row in hits if row is None] or (by_gloss(q) if direction != "ing_to_rus" else [])
        if lemmas:
            items.append({"q": term, "found": True, "entry": entry(lemmas[0])})
        elif hits:
            w = hits[0][0]
            items.append({"q": term, "found": True,
                          "wordform_of": {"lemma": w["lemma"], "pos": w["pos_label"], "entry_id": w["id"],
                                          "path": path_of(w)}})
        else:
            items.append({"q": term, "found": False, "suggestions": suggest(q)})
    return JSONResponse({"direction": direction, "items": items})


# ── GET /api/mcp-feed/v1/razbor (analyze_word and get_paradigm) ─────────────────────────────────
def reading_dict(w: dict, row: dict | None) -> dict:
    return {"lemma": w["lemma"], "pos": w["pos_label"], "is_form": row is not None,
            "desc": row["label"] if row else "dictionary form", "level": "ok", "method": "dictionary",
            "gloss": w["gloss"], "entry_id": w["id"], "path": path_of(w)}


async def razbor(request: Request) -> JSONResponse:
    if not ok_key(request):
        return deny()
    p = request.query_params
    q = norm(p.get("q", ""))[:100]
    hits = readings(q)
    # get_paradigm also sends lemma=, pos=NOUN|VERB|ADJ, entry=<id>, classes=1: use them to pick the homonym
    if p.get("entry", "").isdigit() and int(p["entry"]) in BY_ID:
        hits = [h for h in hits if h[0]["id"] == int(p["entry"])] or [(BY_ID[int(p["entry"])], None)]
    elif p.get("pos"):
        # no reading with the requested part of speech -> "not found", not another part of speech's table
        hits = [h for h in hits if UD_POS.get(h[0]["pos"]) == p["pos"]]
    if not hits:
        return JSONResponse({"q": q, "main": None, "others": [], "paradigm": None, "articles": [],
                             "examples": {"total": 0, "needle": q, "rows": []}, "hypothesis": None,
                             "suggestions": suggest(q)})
    main_w, main_row = hits[0]
    cards = list({w["id"]: w for w, _ in hits}.values())            # each headword once
    examples = [{"ing": x["text"], "ru": x["translation"], "code": w["sources"][0], "page": "", "prov": "ok"}
                for w in cards for x in w.get("examples", [])]
    articles = [{"term": w["lemma"], "pos": w["pos_label"], "gloss": w["gloss"], "path": path_of(w)}
                for w in cards]
    return JSONResponse({
        "q": q,
        "main": reading_dict(main_w, main_row),
        "others": [{**reading_dict(w, row), "note": row["label"] if row else ""} for w, row in hits[1:]],
        "paradigm": paradigm(main_w),
        "articles": articles,
        "examples": {"total": len(examples), "needle": q, "rows": examples},
        "hypothesis": None,
        "suggestions": [],
    })


# ── POST /api/mcp-feed/v1/check-text and /api/mcp-feed/v1/spell ─────────────────────────────────
async def check_text(request: Request) -> JSONResponse:
    if not ok_key(request):
        return deny()
    text = str((await request.json()).get("text") or "")
    words, unknown = [], []
    for m in TOKEN.finditer(text):
        word = m.group(0)
        hits = readings(norm(word))
        if not hits:
            unknown.append(word)
            words.append({"word": word, "verdict": "unverified", "path": "/razbor?q=" + quote(word),
                          "suggestions": suggest(norm(word))})
            continue
        lemmas = {w["id"]: w for w, _ in hits}
        item = {"word": word, "verdict": "confirmed", "lemma": hits[0][0]["lemma"], "pos": hits[0][0]["pos_label"]}
        if len(lemmas) == 1:      # one card only: link it and give its gloss
            w = hits[0][0]
            item.update({"path": path_of(w), "card": True, "gloss": w["gloss"]})
        else:                     # homonyms: link the analysis page, where all readings are listed
            item.update({"path": "/razbor?q=" + quote(word),
                         "other_readings": [f"{w['lemma']} ({w['pos_label']})" for w in lemmas.values()]})
        words.append(item)
    confirmed = sum(1 for w in words if w["verdict"] == "confirmed")
    return JSONResponse({"checked_words": len(words), "counts": {"confirmed": confirmed,
                                                                 "unverified": len(words) - confirmed},
                         "words": words, "unknown_words": unknown, "unverified_quotes": []})


async def spell(request: Request) -> JSONResponse:
    if not ok_key(request):
        return deny()
    text = str((await request.json()).get("text") or "")
    tokens = list(TOKEN.finditer(text))
    issues = [{"word": m.group(0), "start": m.start(), "end": m.end(), "kind": "error",
               "suggestions": suggest(norm(m.group(0)))}
              for m in tokens if not readings(norm(m.group(0)))]
    return JSONResponse({"checked_words": len(tokens), "errors": len(issues), "issues": issues, "grammar": [],
                         "phrase": None, "dictionary_version": "toy-1"})


# ── pages the links point to (MCP_PUBLIC_SITE) ─────────────────────────────────────────────────
def page(title: str, body: str) -> HTMLResponse:
    return HTMLResponse(f"<!doctype html><meta charset=utf-8><title>{html.escape(title)}</title>"
                        f"<h1>{html.escape(title)}</h1>{body}")


async def word_page(request: Request) -> HTMLResponse:
    wid = request.path_params["slug"].split("-", 1)[0]
    w = BY_ID.get(int(wid)) if wid.isdigit() else None
    if w is None:
        return page("Not found", "")
    forms = "".join(f"<li>{html.escape(f['label'])}: {html.escape(f['form'])} ({f['tier']})" for f in w["forms"])
    return page(w["lemma"], f"<p>{html.escape(w['pos_label'])} {html.escape(w['gloss'])}</p><ul>{forms}</ul>"
                            "<p id=word-report-error>Report an error: (your form here)</p>")


async def query_page(request: Request) -> Response:
    if request.url.path.startswith("/api/"):
        # an endpoint this backend does not implement must answer 404, not an HTML page: server.py then says
        # "temporarily unavailable" (and find_examples(mode="semantic") says "not available")
        return JSONResponse({"error": "not implemented"}, status_code=404)
    q = norm(request.query_params.get("q", ""))
    hits = {w["id"]: w for w, _ in readings(q)} | {w["id"]: w for w in by_gloss(q)}
    items = "".join(f'<li><a href="{path_of(w)}">{html.escape(w["lemma"])}</a> {html.escape(w["gloss"])}'
                    for w in hits.values())
    return page(q or "Toyish dictionary", f"<ul>{items}</ul>")


app = Starlette(routes=[
    Route("/api/mcp-feed/v1/search", search, methods=["GET"]),
    Route("/api/mcp-feed/v1/search-batch", search_batch, methods=["POST"]),
    Route("/api/mcp-feed/v1/razbor", razbor, methods=["GET"]),
    Route("/api/mcp-feed/v1/check-text", check_text, methods=["POST"]),
    Route("/api/mcp-feed/v1/spell", spell, methods=["POST"]),
    Route("/word/{slug}", word_page, methods=["GET"]),
    Route("/{rest:path}", query_page, methods=["GET", "POST"]),   # /, /razbor, /corpus, /spellcheck …
])


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8001)
