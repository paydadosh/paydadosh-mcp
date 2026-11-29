# Minimal backend: a template for another language

This is a tiny backend that `server.py` can run against. It serves the five endpoints a small dictionary needs
from a toy word list in `words.json`:

- `GET /api/mcp-feed/v1/search`: `search_dictionary`
- `POST /api/mcp-feed/v1/search-batch`: `search_terms`
- `GET /api/mcp-feed/v1/razbor`: `analyze_word` and `get_paradigm`
- `POST /api/mcp-feed/v1/check-text`: `check_ingush_text`
- `POST /api/mcp-feed/v1/spell`: `check_spelling`

The language is **Toyish**. It is made up, and every word in `words.json` is invented. The backend also serves
bare HTML pages at `/word/<id>-<lemma>` and `/?q=…`, so the links in tool results open. Any other `/api/…` path
answers 404. The response shapes follow [`docs/API.md`](../../docs/API.md). The backend needs nothing beyond
`requirements.txt`, because Starlette and uvicorn come with `mcp`.

## Run it

All commands run from the repository root, in two terminals.

```bash
# 1. the backend, on 127.0.0.1:8001
.venv/bin/python examples/minimal_backend/app.py

# 2. the MCP server, on 127.0.0.1:8010/mcp, with links pointing at the backend's pages
MCP_TEXT_PROFILE=generic MCP_SITE_API=http://127.0.0.1:8001 MCP_PUBLIC_SITE=http://127.0.0.1:8001 MCP_IP_SALT=dev .venv/bin/python server.py
```

On Windows PowerShell, use `.venv\Scripts\python.exe` and set each variable first, for example
`$env:MCP_SITE_API="http://127.0.0.1:8001"`.

Then connect a client:

- **MCP Inspector:** run `npx @modelcontextprotocol/inspector`, choose the *Streamable HTTP* transport and the
  URL `http://127.0.0.1:8010/mcp`. Try `search_dictionary` with `mavo`, `maviri` or `water`, `get_paradigm`
  with `tasa` and `part_of_speech=verb`, and `check_ingush_text` with `Ota mavo blorp`.
- **Claude Code:** run `claude mcp add --transport http toyish http://127.0.0.1:8010/mcp`.

To require a shared key, start the backend with `EXAMPLE_FEED_KEY=secret` and the server with
`MCP_FEED_KEY=secret`. A request without the key gets 403, and the tool reports "temporarily unavailable".

The tests in `tests/test_example_backend.py` run the same calls without a network, through
`httpx.ASGITransport`.

## What to replace

1. **`words.json`** holds the data. Replace it with your dictionary, or replace the helpers at the top of
   `app.py` (`readings`, `by_gloss`, `suggest`, `entry`, `paradigm`) with queries to your database. Each word
   has an `id`, a `lemma`, a `pos`, a `gloss`, `sources` and `forms`; nouns may have a `class`, and some words
   have `examples`.
2. **`norm()`** is the normalization of your language: letter variants, apostrophes and diacritics. Make it
   match how your words are stored.
3. **Pages.** `word_page` and `query_page` stand in for your real site. Set `MCP_PUBLIC_SITE` to your public
   address, and make sure `/word/<id>-<slug>` (with the `#word-report-error` form), `/`, `/razbor`, `/corpus`
   (example rows of `analyze_word` link there) and `/spellcheck` exist there. The full list of linked pages is in
   [docs/API.md: Links](../../docs/API.md#links).
4. **Allowed hosts.** On a public host other than `paydadosh.ru`, start `server.py` with
   `MCP_ALLOWED_HOSTS=dict.example.org` (and `MCP_ALLOWED_ORIGINS=https://dict.example.org` for browser
   clients). The MCP SDK's DNS-rebinding protection rejects every request whose `Host` is not on the list; the
   defaults cover only `paydadosh.ru` and localhost.
5. **The rest of `server.py`.** `MCP_TEXT_PROFILE=generic` (above) turns off the palochka handling and gives
   neutral instructions and tool descriptions; `MCP_INSTRUCTIONS_FILE` sets your own instructions. The prompt,
   notes and legends are still written for Ingush: remove the tools you do not serve and translate the texts in
   a fork. The list of places to change is in
   [docs/API.md: What is Ingush-specific](../../docs/API.md#what-is-ingush-specific).

The field names `ing` / `ru` (examples) and the directions `ing_to_rus` / `rus_to_ing` are fixed by
`server.py`. Here they mean "the language" and "the contact language" (English in this toy).
