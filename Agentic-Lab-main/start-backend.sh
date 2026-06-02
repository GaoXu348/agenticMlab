#!/bin/bash
# 快速启动脚本 - 跳过 pip install（假设依赖已安装）

cd "$(dirname "$0")/backend"

# 检查是否已安装（检查 .egg-info 目录）
if [ ! -d "app.egg-info" ]; then
    echo "首次运行，安装依赖..."
    pip install -e .
fi

# 运行数据库迁移
alembic upgrade head

# 启动服务
python -m app.main
