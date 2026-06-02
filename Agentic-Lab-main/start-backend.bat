@echo off
REM Windows 快速启动脚本

cd /d "%~dp0backend"

REM 检查是否已安装
if not exist "app.egg-info" (
    echo 首次运行，安装依赖...
    pip install -e .
)

REM 运行数据库迁移
alembic upgrade head

REM 启动服务
python -m app.main
