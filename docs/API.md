# Backend API

This document is for someone who wants to run this MCP server for another language. It describes the HTTP API
that `server.py` expects from the dictionary site behind it. A working example backend is in
[`examples/minimal_backend/`](../examples/minimal_backend/).

## How it works

`server.py` holds no data. Each MCP tool sends one HTTP request to your backend, reshapes the JSON with a pure
function (`shape_search`, `shape_paradigm`, …) and returns it to the model.

```
MCP client ──(Streamable HTTP, /mcp)──> server.py ──(HTTP + JSON)──> your backend (MCP_SITE_API)
                                            │
                                            └── links in results: MCP_PUBLIC_SITE + path
```

| Variable | Meaning |
|---|---|
| `MCP_SITE_API` | Base URL of your backend, e.g. `http://127.0.0.1:8001`. The server calls `MCP_SITE_API + <path>`. |
| `MCP_PUBLIC_SITE` | Base of every link the tools return (`url`, `report_url`). Your public site. |
| `MCP_FEED_KEY` | Optional. If set, every request carries the header `X-MCP-Feed-Key: <value>`; your backend can reject requests without it. |
| `MCP_ALLOWED_HOSTS` | **Required on any public host other than `paydadosh.ru`**, e.g. `dict.example.org`. Comma-separated; `name:*` allows any port. The MCP SDK's DNS-rebinding protection rejects every request whose `Host` is not listed. The default covers only `paydadosh.ru`, `www.paydadosh.ru` and localhost. |
| `MCP_ALLOWED_ORIGINS` | Same for the `Origin` header of browser clients, e.g. `https://dict.example.org`. The default lists the `paydadosh.ru` origins and localhost. |

Every request also carries `User-Agent: paydadosh-mcp/<version>` and `Accept: application/json`. GET requests
send their arguments as a query string; POST requests send a JSON body.

## Rules for every endpoint

- **Status.** Only HTTP 200 counts as an answer. Any other status (including 3xx, 404, 429, 500), a timeout, a
  body that is not JSON, or JSON that is not an object raises an internal `UpstreamError`. The tool then fails
  with: *"PaydaDosh is temporarily unavailable (HTTP 404). Try again in a minute; this is not a 'not found'
  answer."* Exceptions are listed per endpoint (`semantic-examples`, `report`, `traps`).
- **"Not found" is a 200.** Return 200 with empty lists (or `found: false`); the tool then returns
  `found: false` and a note.
- **Unimplemented endpoint = HTTP 404.** The tool reports "temporarily unavailable", not "not found". The
  model still sees the tool, so remove tools you do not back from the `TOOLS` list in `server.py` (see
  [What is Ingush-specific](#what-is-ingush-specific)).
- **Wrong types fail.** If a field has the wrong type (for example `checked_words: "eight"`, or a string where
  an object is expected), the shaping code raises and the tool returns *"Internal error in the PaydaDosh MCP
  server."*
- **Timeouts** (seconds): 8 by default (`MCP_API_TIMEOUT`), 15 for `context`, 18 for `translate-draft`, 25 for
  `search-batch`. At most 2 requests run at once in the main queue (`MCP_SITE_CONCURRENCY`); `translate-draft`
  and `search-batch` each have their own queue of 1. A request that waits more than 10 s for its turn fails
  with `busy`.
- **Caching.** Successful results are cached in memory for 10 minutes per tool and arguments. Errors are not
  cached.
- **Size.** A tool result is cut to about 20 KB. Long lists lose items from the end and the result gets
  `truncated: true`.
- **Input normalization** depends on the text profile, `MCP_TEXT_PROFILE`, read at startup (an unknown value
  stops the server).
  - `ingush` (default): before sending, `normalize_query()` removes zero-width characters and soft hyphens,
    collapses whitespace and rewrites the Ingush palochka. Lowercase `ӏ` (U+04CF) becomes `Ӏ` (U+04C0). The
    look-alikes `I l i і І |`, and the digit `1`, also become `Ӏ`, but only next to a Cyrillic letter. Your
    backend therefore receives uppercase `Ӏ` and must normalize it itself. Pure Latin-script text is not changed.
    The set includes the **Cyrillic** letters `і` (U+0456) and `І` (U+0406): in Ukrainian, Belarusian, Kazakh,
    Komi and other languages that use them, they nearly always touch another Cyrillic letter and are rewritten
    (`літо` becomes `лӀто`). Use the `generic` profile for such a language.
  - `generic`: whitespace is collapsed and invisible characters (U+200B, U+200E, U+200F, U+2060, U+FEFF, the
    soft hyphen) are removed; nothing else changes. ZWNJ and ZWJ (U+200C, U+200D) are kept, because they are
    part of words in Persian, Kurdish and Indic scripts. `літо`, `кIант` and `к1ант` reach your backend as typed.
- **Output palochka.** In the `ingush` profile `display()` replaces `ӏ` with `Ӏ` in every string of the result,
  except under the keys `url`, `path` and `report_url`. In the `generic` profile it changes nothing.

### Links

Your backend returns site paths; the server turns them into links:

- `path` (for example `/word/104869-дог`) becomes `MCP_PUBLIC_SITE + path`. Non-ASCII characters are
  percent-encoded; a path that is already percent-encoded is kept as it is.
- Without `path`, many items fall back to `/word/<entry_id>` (or `/word/<id>` in search results). **In
  `search` and `search-batch`, an entry with neither `path` nor `id` gets the link `/word/None`**, so always
  send one of them.
- Query links are built as `MCP_PUBLIC_SITE + page + "?q=" + query` for `page` = `/`, `/razbor` (Russian
  *разбор*, "analysis": the word-analysis page) and `/corpus`. The semantic corpus link adds `&smysl=1`. With
  an empty query these are plain paths.
- Plain links, with no query: `/spellcheck`, `/numbers`, `/perevodchik` (the translator page), `/phrasebook`,
  `/ask`, `/stories`, `/#feedback-form`, `/developers` (the server's `website_url` and the target of the
  browser redirect) and `/static/apple-touch-icon.png` (the server icon).
- Your public site should answer all these paths, or the links will be dead.
- `report_url` = word page link + `#word-report-error`. It is added only when the link starts with
  `MCP_PUBLIC_SITE + "/word/"`. That fragment is the error-report form on a word page.

## Endpoints

| Endpoint | Tool(s) | Tier |
|---|---|---|
| `GET /api/mcp-feed/v1/search` | `search_dictionary` | **minimum** |
| `POST /api/mcp-feed/v1/search-batch` | `search_terms` | recommended |
| `GET /api/mcp-feed/v1/razbor` ("analysis") | `analyze_word`, `get_paradigm` | recommended |
| `POST /api/mcp-feed/v1/check-text` | `check_ingush_text` | recommended |
| `POST /api/mcp-feed/v1/spell` | `check_spelling` | recommended |
| `GET /api/app/v1/corpus` | `find_examples` (`mode="lexical"`) | optional |
| `GET /api/mcp-feed/v1/semantic-examples` | `find_examples` (`mode="semantic"`) | optional |
| `GET /api/mcp-feed/v1/context` | `translation_context` | optional |
| `POST /api/mcp-feed/v1/translate-draft` | `translate_draft` | optional |
| `GET /api/mcp-feed/v1/numbers` | `number_to_words` | optional |
| `POST /api/mcp-feed/v1/report` | `report_error` (the only write) | optional |
| `GET /api/mcp-feed/v1/traps` | the `ingush_assistant` prompt, only with `MCP_EXPOSE_TRAPS=1` | optional |

The corpus endpoint has a different prefix (`/api/app/v1/`) from the others.

The field names below are those `server.py` reads. Optional fields can be missing or `null`. Any other field
you send is ignored, unless the section says that items pass through to the model as they are. A field name
such as `ing` or `ru` is fixed by the code even if your languages are different (see the last section).

---

### `GET /api/mcp-feed/v1/search` (minimum)

Dictionary lookup in both directions.

**Request:** `?q=<query>&direction=<auto|ing_to_rus|rus_to_ing>&limit=<1..10>`. All three are always sent.
`q` is normalized and at most 100 characters long; `ing_to_rus` means "the query is in the language",
`rus_to_ing` means "the query is in the contact language". The server does not call the backend for an empty
query.

**Response:**

```json
{
  "entries": [
    {"id": 1, "term": "mavo", "pos": "n.", "definition": "water", "sources": ["TOY26"],
     "path": "/word/1-mavo", "noun_class": "a",
     "main_forms": ["Genitive: mavon"], "examples": [{"ing": "Ota mavo sunem.", "ru": "I see water."}]}
  ],
  "wordform_of": [{"lemma": "mavo", "pos": "n.", "entry_id": 1, "path": "/word/1-mavo"}],
  "suggestions": ["mavo"]
}
```

| Field | Required | Notes |
|---|---|---|
| `entries[]` | no | Headwords. Per entry: `id`, `term`, `pos`, `definition`, `sources` (list of source codes), `path`. Copied only if non-empty: `printed`, `noun_class`, `usage`, `matched_form`, `main_forms` (list of strings), `examples` (list of objects passed through as they are; `ing`/`ru` by convention). |
| `wordform_of[]` | no | The query is an inflected form. Per item: `lemma` (an item without it is dropped), `pos`, `path` or `entry_id`. |
| `ozdoev[]` | no | Ingush-specific: rows of a second (Russian–Ingush) dictionary, passed through whole. `headword` and `senses[]` (each with optional `examples[]`) are read for links. Leave it out. |
| `suggestions[]` | no | Strings, used only when nothing was found. Text after ` — ` or a bracket is cut; at most 5. |
| `ru_lemma` | no | If non-empty and `entries` is non-empty, the note says the search used this base form of the query. |

The tool returns `found: false` only when `entries`, `wordform_of` and `ozdoev` are all empty.

### `POST /api/mcp-feed/v1/search-batch` (recommended)

Up to 50 words in one call.

**Request:** `{"terms": ["kelu", "kelri", "zzzz"], "direction": "auto"}`. Terms are normalized, empty terms
are dropped, each term is at most 100 characters. There is no `limit` field.

**Response:**

```json
{"items": [
  {"q": "kelu", "found": true, "entry": {"id": 2, "term": "kelu", "pos": "n.", "definition": "house",
                                         "sources": ["TOY26"], "path": "/word/2-kelu", "noun_class": "o"}},
  {"q": "kelri", "found": true, "wordform_of": {"lemma": "kelu", "pos": "n.", "entry_id": 2, "path": "/word/2-kelu"}},
  {"q": "zzzz", "found": false, "suggestions": []}
]}
```

| Field | Required | Notes |
|---|---|---|
| `items[]` | yes in practice | One item per term, **in the order sent**. The server does not match items to terms; it shows what you return. An empty list gives `found: false` with no note. |
| `items[].q` | yes | The term, shown as `term`. |
| `items[].found` | yes | Drives `found` and `found_count`. |
| `items[].entry` | no | Object: `term`, `pos`, `definition`, `sources`, `path` or `id`, optional `noun_class`. Takes precedence over `wordform_of`. |
| `items[].wordform_of` | no | Object: `lemma`, `pos`, `path` or `entry_id`. |
| `items[].suggestions` | no | For misses. |
| `items[].skipped` | no | `true` if the backend ran out of time for this word. The tool reports it as "not checked" (not "not in the dictionary") and does not cache the result. |

### `GET /api/mcp-feed/v1/razbor` (recommended)

One endpoint serves two tools.

**Request:**
- `analyze_word`: `?q=<form>`.
- `get_paradigm`: `?q=<word>&lemma=<word>&classes=1`, plus `pos=NOUN|VERB|ADJ` when the caller picked a part of
  speech, plus `entry=<id>` when the caller passed an `entry_id` (to pick a homonym). `main_only` is not sent;
  the server filters rows itself. If no reading has the requested `pos`, answer "not found" (`main` and
  `paradigm` null) rather than another part of speech's table: the server does not compare the two.

**Response:**

```json
{
  "main": {"lemma": "mavo", "pos": "n.", "is_form": true, "desc": "Plural", "level": "ok",
           "method": "dictionary", "gloss": "water", "entry_id": 1, "path": "/word/1-mavo"},
  "others": [],
  "paradigm": {"lemma": "mavo", "kind": "noun",
               "noun_class": {"raw": "a", "singular": ["a"], "plural": "a"},
               "rows": [{"slot": "Nom", "label": "Nominative", "forms": [{"form": "mavo", "tier": "dictionary"}]},
                        {"slot": "Pl",  "label": "Plural",     "forms": [{"form": "maviri", "tier": "rule"}]}]},
  "articles": [{"term": "mavo", "pos": "n.", "gloss": "water", "path": "/word/1-mavo"}],
  "examples": {"total": 1, "needle": "maviri",
               "rows": [{"ing": "Ota mavo sunem.", "ru": "I see water.", "code": "TOY26", "page": "", "prov": "ok"}]},
  "hypothesis": null,
  "suggestions": []
}
```

Read by `analyze_word`:

| Field | Required | Notes |
|---|---|---|
| `main` | no | The best reading, or `null`. Fields: `lemma`, `pos`, `is_form`, `desc` (description), `level` (`ok` → high, `mid` → medium, `hyp` → hypothesis; anything else → hypothesis), `method`, `path` or `entry_id`, optional `also` (list), `segments` (list of `{"text": …}`, joined with `\|`), `gloss`. |
| `others[]` | no | Other readings, read only when `main` is set (at most 6): `lemma`, `pos`, `note`, `gloss`, `level`, `path` or `entry_id`. |
| `paradigm` | no | Only checked for presence (`has_paradigm`). |
| `articles[]` | no | Dictionary entries for the word (at most 5): `term`, `pos`, `gloss`, `path` or `entry_id`. `found` is true if `main` or `articles` is non-empty. |
| `examples` | no | `{"needle", "total", "rows": [{"ing", "ru", "code", "page", "prov"}]}`. The first 3 rows are taken, and a row is kept only if the queried word or the lemma occurs in `ing` as a whole word. `prov`: `ok` → verified, `pub` → published, anything else → draft (machine translation). `total` must be a number. |
| `suggestions[]`, `hypothesis` | no | Used only when nothing was found. `hypothesis` is `{"lemma", "pos", "note"}` and is shown as an unverified guess. |

Read by `get_paradigm`:

| Field | Required | Notes |
|---|---|---|
| `paradigm.rows[]` | yes, non-empty, for `found: true` | Per row: `slot` (a code), `label`, `forms[]` with `form`, `tier`, optional `label`, `hit`. A row with no `forms` is dropped. Each form object keeps only its non-empty keys, so do not send form objects with an empty `form`: they are kept as empty or `tier`-only cells and make the table count as found. Optional per row: `label_ing`, `question`, `cls` (see below). |
| `paradigm.lemma`, `paradigm.kind` | recommended | `kind` (`noun`/`verb`/`adj`; `kind_ru` is shown instead if present) becomes `part_of_speech`. With `main_only=true`, only rows whose `slot` is in `MAIN_SLOTS["verb"]` are kept, and only when `kind` is `verb`. |
| `paradigm.noun_class` | no | Copied if it is an object. |
| `main.path` | recommended | Link of the result. Here there is **no** `entry_id` fallback: without `path` the link is `/razbor?q=…`. |
| `main.lemma`, `main.pos` | no | Used in the notes. |

`tier` should be one of `verified`, `dictionary`, `corpus`, `rule`, `auto`; the tool explains these values to
the model in `tiers`. Other values pass through without an explanation. `cls` is an object
`{"в": form, "й": form, "б": form, "д": form}`: the same form in each Ingush noun class. Use single-letter keys
from these four; other single letters are dropped. (The filter is a substring test against `"вйбд"`, so a
multi-letter key such as `"вй"` also passes.)

### `POST /api/mcp-feed/v1/check-text` (recommended)

Word-by-word check of a text, typically the model's own draft.

**Request:** `{"text": "<normalized text, at most 1000 characters>"}`.

**Response:**

```json
{
  "checked_words": 3,
  "unknown_words": ["blorp"],
  "counts": {"confirmed": 2, "unverified": 1},
  "words": [
    {"word": "mavo", "verdict": "confirmed", "lemma": "mavo", "pos": "n.", "card": true, "gloss": "water",
     "path": "/word/1-mavo"},
    {"word": "tasa", "verdict": "confirmed", "lemma": "tasa", "pos": "n.", "path": "/razbor?q=tasa",
     "other_readings": ["tasa (n.)", "tasa (v.)"]},
    {"word": "blorp", "verdict": "unverified", "path": "/razbor?q=blorp", "suggestions": []}
  ],
  "unverified_quotes": []
}
```

| Field | Required | Notes |
|---|---|---|
| `checked_words` | yes | A number. `0` gives `found: false`. |
| `unknown_words[]` | yes in practice | Empty means `all_confirmed: true`. |
| `words[]` | no | Objects. `path` is removed and becomes `url` (without it: `/razbor?q=<word>`). `card: true` adds `report_url`. `suggestions` (strings) become `[{word, url}]`. All other fields pass through as they are; by convention they are `verdict` (`confirmed`/`unverified`), `lemma`, `pos`, `gloss` (only with `card: true`), `note` and `other_readings`. |
| `counts` | no | Passed through. |
| `unverified_quotes[]` | no | Passed through if non-empty. |

### `POST /api/mcp-feed/v1/spell` (recommended)

Spell-check of a person's text.

**Request:** `{"text": "<normalized text, at most 1000 characters>"}`.

**Response:**

```json
{"checked_words": 3, "errors": 1,
 "issues": [{"word": "mavu", "start": 4, "end": 8, "kind": "error", "suggestions": ["mavo"]}],
 "grammar": [], "phrase": null, "dictionary_version": "toy-1"}
```

| Field | Required | Notes |
|---|---|---|
| `checked_words` | yes | A number; `0` gives `found: false`. |
| `errors` | yes | A number; `all_correct` = `checked_words > 0`, `errors == 0` and `grammar` empty. |
| `issues[]` | no | Objects passed through whole, with a `url` added: `/razbor?q=` plus the first suggestion, or the word itself. `kind` is described to the model as `error`, `palochka`, `rare` or `russian`. |
| `grammar[]` | no | Passed through. |
| `phrase` | no | `null` or `{"text": "<corrected phrase>"}`. Must not be a string. |
| `dictionary_version` | no | Passed through. |

### `GET /api/app/v1/corpus` (optional)

Example sentences, lexical match.

**Request:** `?q=<word>` only, with 2 to 120 characters. The server sends no paging: only the first page is
used.

**Response:**

```json
{"total": 37, "forms": ["mavo", "mavon"],
 "items": [{"parts": [["Ota ", false], ["mavo", true], [" sunem.", false]],
            "translation": "I see water.", "prov": "published", "code": "TOY26", "work": "Toy stories",
            "page": "12", "doc": {"url": "/books/read/toy/#p=12", "title": "Toy stories", "date": "2026"}}]}
```

- `items[].parts` (required): a list of `[text, highlighted]` pairs, or a plain string. An item is kept only if
  some highlighted part is a whole word, with no letter (Cyrillic or `A-Za-z`) right before or after it.
- `items[].translation`: the same format, or a string.
- `items[].prov`: `verified`, `published`, `ai_approved`, `draft`, `machine_draft` (shown as `draft`), or
  anything else (shown as `none`).
- `items[].code` becomes `source`. An item field named `source` is **not** read.
- `items[].work` and `items[].page` are optional.
- `items[].doc.url` (optional): a relative path, or an absolute URL on a host in `_OWN_HOSTS`, becomes the
  row's link. Any other URL is shown as `publication` together with `title` and `date`.
- `total` (a number) and `forms` (at most 6 are shown) are optional.
- At most 5 rows are returned.

### `GET /api/mcp-feed/v1/semantic-examples` (optional)

Example sentences found by meaning.

**Request:** `?q=<text>&limit=5`.

**Response:**

```json
{"available": true, "total": 12,
 "items": [{"ing": "Ota mavo sunem.", "ru": "I see water.", "prov": "verified", "source": "TOY26",
            "work": "Toy stories", "path": "/books/read/toy/#p=12"}]}
```

- `available: true` is **required**. Without it the tool says semantic search is unavailable and does not cache
  the result.
- `limited: "minute" | "day"` signals your own rate limit.
- Per item: `ing` (required), `ru`, `prov` (as in the corpus endpoint), `source` (read here), `work`, `page`,
  `path` (own link), and `publication` (`{title, date, url}`, used only when there is no `path`).
- **HTTP 404 is handled:** the tool returns `found: false, available: false` and suggests `mode="lexical"`.

### `GET /api/mcp-feed/v1/context` (optional)

Everything the backend has for translating a phrase. This mirrors the PaydaDosh site's own assistant.

**Request:** `?q=<question, at most 500 characters>`.

**Response:** all blocks are optional. `found` must be `true` for a positive answer.

```json
{"found": true, "direction": "ru_to_ing",
 "dictionary": [{"term": "mavo", "definitions": ["water"], "sources": ["TOY26"], "path": "/word/1-mavo"}],
 "parallel": [{"ing": "Ota mavo sunem.", "ru": "I see water.", "source": "TOY26", "match": "exact"}],
 "phrasebook": [{"ing": "…", "ru": "…", "path": "/phrasebook#12"}],
 "grammar_notes": ["…"]}
```

- These blocks are lists of objects, and every key passes through to the model. An item that is a string
  instead of an object causes an internal error.
  - `ready_answers`, `dictionary`, `parallel`, `phrasebook`, `qa` (answers from the site's Q&A section
    «Хаттараш», shown as `hattarash_answers`) and `stories`: in each item `path` is removed and becomes `url`
    (without `path`, a fallback page is used); a `/word/…` link also gets `report_url`. Items of
    `dictionary[].examples[]` get the card's `url`.
  - `form_attestations`, `dictionary_examples` and `untranslated_corpus`: `url` is always built by the server,
    from `form` (`/corpus?q=`), from `entry` or else `ing` (`/?q=`), and from `ing` (`/corpus?q=`). A `url` you
    send is overwritten; `path` is not used and passes through as it is. Send `form`, `entry` and `ing`
    instead. These items get no `report_url`.
- These blocks are copied as they are: `corrections` (shown as `native_corrections`), `ozdoev`,
  `grammar_notes`, `morph_notes` (shown as `morphology`), `proverbs`, `numbers`, `paradigms`,
  `article_examples`.

### `POST /api/mcp-feed/v1/translate-draft` (optional)

Draft machine translation.

**Request:** `{"text": "<at most 400 characters>", "direction": "auto" | "ru2inh" | "inh2ru"}`. `ru2inh` is
contact language → your language, `inh2ru` the reverse (`inh` = Ingush).

**Response:**

```json
{"found": true, "translation": "…", "direction": "ru2inh",
 "segments": [{"src": "…", "tgt": "…", "verified": false, "alts": []}],
 "all_verified_by_moderator": false, "truncated": false,
 "word_check": {"checked_words": 5, "unknown_words": [], "counts": {"confirmed": 5}, "words": []}}
```

- `found` and a non-empty `translation` are both required for `found: true`.
- `word_check` uses the same `words[]` format as `check-text`. It is used only when `checked_words > 0`.
- The tool always sets `draft: true`, whatever you send.

### `GET /api/mcp-feed/v1/numbers` (optional)

A number in words.

**Request:** `?n=<digits>`, plus `cls=<в|й|б|д>` when the caller picked a noun class.

**Response:** `{"n": "44", "found": true, "cardinal": "…", "ordinal": "…"}`. Optional fields, copied when
non-empty: `collective`, `class`, `class_forms`, `class_variable` (a list of strings), `class_note`. For
`found: false`, give `error: "too_large"` or `"digits_only"` to get a specific note.

### `POST /api/mcp-feed/v1/report` (optional, the only write)

Error report to the editors.

**Request:**

```json
{"word": "…", "card_url": "…", "sentence": "…", "problem": "…", "suggestion": "…", "client": "<MCP client name>"}
```

- **Response:** `{"ok": true, "entry_id": 1}` (optional: `duplicate: true`). `ok` is required. `entry_id` is
  optional and must be an integer word id: the result links to `/word/<id>`, and a string that is not a number
  causes an internal error.
- Do not answer `ok: false` for a rejected report: the result then has `sent: false` but keeps the note "the
  message was passed to the editors". Return a non-200 status instead (400 or 429, below).
- HTTP 429 is shown as "daily limit reached" and HTTP 400 as "not accepted: card_url must be a word page". Both
  are answers, not errors. Any other non-200 status means "temporarily unavailable".
- The tool's description promises that names, e-mails and phone numbers are removed. **The backend must do
  this**; `server.py` does not.

### `GET /api/mcp-feed/v1/traps` (optional)

Called only with `MCP_EXPOSE_TRAPS=1`, with no parameters.

- **Response:** `{"found": true, "text": "<markdown lines>"}`.
- The text is added to the `ingush_assistant` prompt as it is, with no palochka rewriting. It is cached for one
  hour. If the endpoint fails, the prompt is served without this section.

---

## What is Ingush-specific

The server was written for one language. Two environment variables, read at startup, cover the text rules and
the texts the model reads first:

- `MCP_TEXT_PROFILE=generic` turns off the palochka rules and the Ingush letter classes (items 3 and 4) and gives
  neutral server instructions and tool titles and descriptions (items 1 and 2). The default, `ingush`, is the
  behaviour of paydadosh.ru, unchanged.
- `MCP_INSTRUCTIONS_FILE` (a UTF-8 text file) replaces the server instructions in either profile. A missing,
  non-UTF-8 or empty file stops the server at startup.

Everything else on this list still needs a fork of `server.py`:

1. **Texts the model reads.** `INSTRUCTIONS` (sent at connect time; `GENERIC_INSTRUCTIONS` in the `generic`
   profile, or your `MCP_INSTRUCTIONS_FILE`) and `ASSISTANT_RULES` (the prompt, in Russian, with Ingush grammar
   traps, served in both profiles) describe the Ingush dictionary, its tools and its source codes
   (БДИМТ09, КУР05, ОЗД80). Also change the prompt's name and title (`ingush_assistant`, "Ingush assistant /
   Ингушский помощник"), `TRAPS_HEADING`, and the FastMCP `name="paydadosh"`, `website_url` and `icons` in
   `create_mcp()`.
2. **Tool descriptions.** In the `ingush` profile the `TOOLS` list and the `Field(description=…)` of every tool
   argument mention Ingush and give Ingush examples; the `generic` profile takes titles and descriptions from
   `GENERIC_TOOL_TEXT` and the second argument of `_doc(…)`. The tool names stay the same in both profiles:
   `check_ingush_text` (and the prompt `ingush_assistant`) contain the language name. Remove from `TOOLS` (and
   from the instructions) the tools your backend does not serve; otherwise the model calls them and gets
   "temporarily unavailable".
3. **Palochka** (`ingush` profile only). `normalize_query()` (with `_PAL_LETTER`, `_PAL_DIGIT` and `PALOCHKA`)
   rewrites `I l i і І | 1` next to Cyrillic letters into `Ӏ`, and `display()` rewrites `ӏ` into `Ӏ` in all
   output. If your language uses Cyrillic with Latin `i` or `l`, or with the Cyrillic letters `і` / `І`
   (Ukrainian, Belarusian, Kazakh, Komi, …), this rule corrupts its text: those letters nearly always touch
   another Cyrillic letter and become `Ӏ`. The `generic` profile has no such rule.
4. **Letters.** `_has_whole_word` and `_whole_word_hit` decide what counts as a whole word in example
   filtering; both ask `_is_letter()`. In the `ingush` profile a letter is `[{_CYR}A-Za-z]`: letters outside
   these ranges, such as `é`, Georgian or Arabic, are word breaks, so `analyze_word` may drop all its examples
   and the corpus filter becomes too lenient. In the `generic` profile a letter is any Unicode letter (category
   L\*), a combining mark (M\*) or ZWNJ / ZWJ, and the comparison is in NFC (`é` and `e` + U+0301 match). In both
   profiles digits, `_`, `-` and `'` next to a word are word breaks: `слово1` contains the whole word `слово`,
   and `м'ясо` contains the whole word `ясо`. In the `generic` profile `_has_whole_word` looks the word up as a
   substring and checks only its two neighbours (`_occurs_as_word`), so a word that itself contains `-`, `'`,
   `’` or a Hebrew geresh (`м'ясо`, `будь-який`, `aujourd'hui`, `צה״ל`) keeps its examples; in the `ingush`
   profile such a word gets no `analyze_word` examples. Scripts written without spaces between words (names
   starting with CJK, IDEOGRAPHIC, HIRAGANA, KATAKANA, HALFWIDTH KATAKANA, THAI, LAO, KHMER, MYANMAR —
   `_NO_SPACE_SCRIPTS`) have no visible word boundaries: when the neighbour or the edge of the match is such a
   character, the neighbour does not join, so the filter is off for them and every hit is kept (`房子` in
   `我的房子很大`), as in the `ingush` profile. Widen `_is_letter()` or `_NO_SPACE_SCRIPTS` in a fork if your
   spelling needs it. **Do not
   add letters to `_CYR`**: it is also the context class of `_PAL_LETTER` and `_PAL_DIGIT`, so `i l I | 1` next
   to the added letters would become `Ӏ` (`élan` → `éӀan`).
5. **Noun classes.** `shape_paradigm` keeps only `cls` keys among `в й б д` and adds an Ingush `cls_note`.
   `number_to_words` accepts `noun_class` only from `в, й, б, д`. `shape_numbers` warns when the class is not
   `д` and names the Ingush source of the numbers page. `MAIN_SLOTS["verb"]` and `POS_HINT` fix the slot codes
   and the `NOUN`/`VERB`/`ADJ` hint.
6. **Directions and field names.** `search` and `search-batch` take `ing_to_rus` / `rus_to_ing`;
   `translate-draft` takes `ru2inh` / `inh2ru`. Example rows use `ing` and `ru`. These literals are in the
   tool signatures and the shapers. You can keep them as fixed protocol names, or rename them throughout.
7. **The Ozdoev block.** `ozdoev` in `search` and `context` is a specific Russian–Ingush dictionary. Your
   backend can leave it out; the name stays in the code.
8. **Notes and legends in Russian.** These are all Russian strings: `TRANSLATION_LEGEND`, `TIER_LEGEND`,
   `WORD_VERDICTS`, `DRAFT_TRANSLATION_NOTE`, `MT_DRAFT_NOTE`, `DID_YOU_MEAN`, every `note` in the `shape_*`
   functions and in `report_error`, the `order` text in `shape_context`, the `Источник: PaydaDosh — <url>`
   line in `source_line()` and the resource-link description in `as_result()`. Translate them into the
   language your users' models should answer in.
9. **The site itself.** `_OWN_HOSTS` lists `paydadosh.ru` (used to recognise your own links in corpus results).
   The defaults of `MCP_ALLOWED_HOSTS` and `MCP_ALLOWED_ORIGINS` name it too: on your own public host you
   **must** set both (see the table in [How it works](#how-it-works)), or every request is rejected. Some notes contain the literal `https://paydadosh.ru/#feedback-form` or "paydadosh.ru". The
   browser redirect in `Gateway` goes to `MCP_PUBLIC_SITE + "/developers"`. The User-Agent is
   `paydadosh-mcp/<VERSION>`, and the registry files `server.json` and `glama.json` describe PaydaDosh.

Source codes such as `TOY26` are opaque strings: the server passes them through, and only the texts in item 1
name the Ingush ones.

## Testing a backend

`tests/test_example_backend.py` calls the real tool functions of `server.py` against the example backend
through `httpx.ASGITransport`, with no network. Copy it and point it at your own app to check your response
shapes. To run the whole suite: `python -m pytest`.
