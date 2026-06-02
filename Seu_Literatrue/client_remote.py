"""调用部署在 HF Spaces / 任意 HTTP 服务器上的 Literature MCP。

用法:
    # 本地连本机起的 HTTP 实例:
    export MCP_URL=http://localhost:7860/mcp/
    export MCP_AUTH_TOKEN=dev-token
    python client_remote.py

    # 连 HF Spaces:
    export MCP_URL=https://<user>-<space>.hf.space/mcp/
    export MCP_AUTH_TOKEN=<your-token>
    python client_remote.py
"""
import asyncio
import json
import os

from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport


def _short(s, n=240):
    s = s if isinstance(s, str) else json.dumps(s, ensure_ascii=False)
    return s if len(s) <= n else s[:n] + "..."


async def main():
    url = os.getenv("MCP_URL", "http://localhost:7860/mcp")
    token = os.getenv("MCP_AUTH_TOKEN", "")

    # FastMCP 把 MCP 路由挂在 /mcp (无斜杠)。若 URL 以 / 结尾会触发 307 跳转;
    # HF Spaces 反向代理处理 307 时会把 POST 改成 GET → 协议崩。这里强制去尾斜杠。
    url = url.rstrip("/")

    # 用 StreamableHttpTransport 显式传 headers,跨 FastMCP 版本最稳
    headers = {"Authorization": f"Bearer {token}"} if token else None
    transport = StreamableHttpTransport(url=url, headers=headers)
    client = Client(transport)

    async with client:
        # 1) 列工具
        tools = await client.list_tools()
        print(f"== Connected to {url}  ({len(tools)} tools) ==")
        for t in tools:
            print(f"  - {t.name}")

        # 2) 端到端检索 + 抽取(只期刊,top_k=10)
        print("\n== retrieve_and_extract (journal-only, top_k=10) ==")
        r = await client.call_tool(
            "retrieve_and_extract",
            {
                "query": "diffusion models for molecular generation",
                "top_k": 10,
                "venue_filter": "journal",
                "download": False,
            },
        )
        for i, p in enumerate(r.data["papers"], 1):
            print(f"  [{i:>2}] {p['title'][:80]}")
            print(f"       doi={p.get('doi') or '-'}  year={p.get('published')}")

        # 3) 单 DOI 抽取
        print("\n== fetch_paper_by_doi ==")
        r = await client.call_tool(
            "fetch_paper_by_doi",
            {"doi": "10.1038/s42004-024-01233-z",
             "query": "diffusion molecule generation",
             "download": True},
        )
        d = r.data
        if d.get("ok"):
            p = d["paper"]; ext = p.get("extract") or {}
            print(f"  title:        {p['title']}")
            print(f"  doi:          {p['doi']}")
            print(f"  pdf_url:      {p.get('pdf_url')}")
            print(f"  full_text_len:{ext.get('full_text_len')}")
            print(f"  images:       {len(ext.get('images') or [])}")
            print(f"  snippet head: {_short(ext.get('snippet',''), 180)}")
        else:
            print(f"  failed: {d}")


if __name__ == "__main__":
    asyncio.run(main())
