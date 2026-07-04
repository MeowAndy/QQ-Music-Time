@echo off
chcp 65001 >nul
title QQ 音乐时长管理系统
echo ========================================
echo   QQ 音乐时长管理系统 - 一键启动脚本
echo          QQ-Music-Time
echo ========================================
echo.

:: ── 1. 检查 Python ──────────────────────────
echo [1/3] 正在检查 Python 环境...
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [错误] 未找到 Python，请先安装 Python 3.8+
    echo   下载地址: https://www.python.org/downloads/
    echo   安装时请勾选 "Add Python to PATH"
    pause
    exit /b 1
)
echo   Python 版本: 
python --version
echo.

:: ── 2. 安装依赖 ──────────────────────────
echo [2/3] 正在安装依赖（首次运行较慢）...
python -m pip install -r requirements.txt -q
if %errorlevel% neq 0 (
    echo [错误] 依赖安装失败，请检查网络连接
    pause
    exit /b 1
)
echo   依赖安装完成
echo.

:: ── 3. 启动服务 ──────────────────────────
echo [3/3] 正在启动服务...
echo.
echo   Web 端地址: http://localhost:5800
echo   按 Ctrl+C 停止服务
echo.
start http://localhost:5800
python main.py

pause