---
title: Literature MCP
emoji: 📚
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
short_description: Literature search + DOI lookup + PDF extract
---

# Literature MCP Server

FastMCP server exposing literature search + PDF extraction tools over **Streamable-HTTP** transport.

## Tools (6)

| Tool | Purpose |
|---|---|
| `parse_query_to_topics` | natural-language query → English search topics (LLM) |
| `search_literature` | search papers via OpenAlex / arXiv / Semantic Scholar |
| `extract_paper_content` | download a single PDF by URL + extract text/images |
| `retrieve_and_extract` | end-to-end pipeline (query → topics → search → LLM filter → download → extract) |
| `fetch_paper_by_doi` | resolve one paper by DOI + download/extract |
| `fetch_papers_by_dois` | batch DOI lookup + download/extract |

## Deploy to HF Spaces

1. Create a new **Space → SDK: Docker** on huggingface.co
2. Push this whole folder to the Space's git repo
3. Open **Settings → Variables and secrets** and add:

| Variable | Required | Example / Notes |
|---|---|---|
| `MCP_AUTH_TOKEN` | ✅ | a long random string — clients must send `Authorization: Bearer <token>` |
| `LLM_BASE_URL` | ✅ | `https://api.deepseek.com` (or any OpenAI-compatible endpoint) |
| `LLM_API_KEY` | ✅ | your LLM provider API key |
| `LLM_MODEL` | ✅ | `deepseek-chat` |
| `CONTACT_EMAIL` | recommended | your email — activates Unpaywall fallback + OpenAlex polite pool |
| `SEARCH_TOP_K` | optional | default `10` |
| `SEARCH_CHAIN` | optional | default `openalex,arxiv` |
| `MAX_CHARS_PER_PAPER` | optional | default `8000` |
| `MAX_IMAGES_PER_PAPER` | optional | default `5` |

Save and the Space will auto-rebuild. You'll get:

- **Health check**: `https://<user>-<space>.hf.space/`
- **MCP endpoint**: `https://<user>-<space>.hf.space/mcp/`

## Remote client example

```python
import asyncio
from fastmcp import Client

async def main():
    client = Client(
        "https://<user>-<space>.hf.space/mcp/",
        headers={"Authorization": "Bearer YOUR_TOKEN"},
    )
    async with client:
        r = await client.call_tool(
            "retrieve_and_extract",
            {"query": "diffusion models for molecule generation",
             "top_k": 10,
             "venue_filter": "journal",
             "download": False},
        )
        for p in r.data["papers"]:
            print(p["title"], p.get("doi"))

asyncio.run(main())
```

See [`client_remote.py`](client_remote.py) for a complete runnable example.

## Local development (no Docker)

```bash
pip install -r requirements.txt

# stdio (default; for Claude Desktop / Cursor / MCP Inspector)
python server.py

# HTTP (for remote clients / debugging the same path HF Spaces uses)
export MCP_TRANSPORT=http
export MCP_AUTH_TOKEN=dev-token
export LLM_BASE_URL=https://api.deepseek.com
export LLM_API_KEY=sk-...
export LLM_MODEL=deepseek-chat
python server.py
# Now: curl http://localhost:7860/  → {"status":"ok"}
#      python client_remote.py
```

## Build & run with Docker locally

```bash
docker build -t literature-mcp .
docker run -p 7860:7860 --env-file .env literature-mcp
```

## Architecture

```
Client (Claude Desktop / Cursor / your Agent)
  │ HTTP + Bearer token
  ▼
FastMCP Streamable-HTTP   (Starlette + uvicorn on :7860)
  │
  ├── auth middleware                     (server.py)
  ├── retrieve_and_extract  ─┐
  ├── fetch_paper_by_doi    │
  └── ... (6 tools)         │
                            ▼
  ┌─────────────────────────────────────────────────────┐
  │ OpenAlex / arXiv / Semantic Scholar  (searcher.py) │
  │ DeepSeek / OpenAI compatible LLM    (llm_client.py)│
  │ PyMuPDF + Unpaywall + citation_pdf_url meta        │
  │   (extractor.py)                                    │
  └─────────────────────────────────────────────────────┘
```

## Cache & persistence

- PDFs and extracted images are cached under `$CACHE_DIR` (default `/tmp/cache_pdf`)
- **HF Spaces free tier has no persistent disk** — cache resets on rebuild. This is fine; cache exists only for de-duplicating within a session.

## License

MIT
