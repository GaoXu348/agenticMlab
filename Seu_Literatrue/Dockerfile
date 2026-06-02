# =============================================================================
# Literature MCP Server — HF Spaces Docker SDK ready
# =============================================================================
# Build:  docker build -t literature-mcp .
# Run:    docker run -p 7860:7860 --env-file .env literature-mcp
# Deploy: 直接 push 整个文件夹到 HF Spaces (SDK: docker)
# =============================================================================

FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# 系统层依赖。PyMuPDF wheel 已自带 mupdf libs,只需要 ca-certs 走 HTTPS。
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# HF Spaces 推荐非 root 用户,UID 1000 是惯例
RUN useradd -m -u 1000 user
USER user
ENV PATH=/home/user/.local/bin:$PATH

WORKDIR /home/user/app

# 先装依赖,利用 Docker layer 缓存
COPY --chown=user:user requirements.txt .
RUN pip install --user -r requirements.txt

# 拷代码
COPY --chown=user:user . .

# HF Spaces 默认要求应用监听 7860
ENV MCP_TRANSPORT=http \
    MCP_HOST=0.0.0.0 \
    MCP_PORT=7860 \
    CACHE_DIR=/tmp/cache_pdf

EXPOSE 7860

CMD ["python", "server.py"]
