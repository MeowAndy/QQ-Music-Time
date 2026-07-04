#!/bin/bash
# QQ 音乐时长管理系统 - Linux/macOS 启动脚本
# 使用方法: bash start.sh

set -e

echo "========================================"
echo "  QQ 音乐时长管理系统 - 启动脚本"
echo "========================================"
echo ""

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# 检查 Python
echo -e "${YELLOW}[1/3] 检查 Python 环境...${NC}"
if ! command -v python3 &> /dev/null; then
    if command -v python &> /dev/null; then
        PYTHON=python
    else
        echo -e "${RED}[错误] 未找到 Python，请先安装 Python 3.8+${NC}"
        echo "  Ubuntu/Debian: sudo apt install python3 python3-pip"
        echo "  CentOS/RHEL:   sudo yum install python3 python3-pip"
        echo "  macOS:         brew install python3"
        exit 1
    fi
else
    PYTHON=python3
fi
echo -e "${GREEN}  Python 已找到: $($PYTHON --version)${NC}"

# 安装依赖
echo ""
echo -e "${YELLOW}[2/3] 安装依赖...${NC}"
$PYTHON -m pip install -r requirements.txt -q
echo -e "${GREEN}  依赖安装完成${NC}"

# 启动服务
echo ""
echo -e "${YELLOW}[3/3] 启动服务...${NC}"
echo -e "${GREEN}  Web 端地址: http://localhost:5800${NC}"
echo ""

# 尝试自动打开浏览器
if command -v xdg-open &> /dev/null; then
    xdg-open http://localhost:5800 2>/dev/null &
elif command -v open &> /dev/null; then
    open http://localhost:5800 2>/dev/null &
fi

$PYTHON main.py