#!/usr/bin/env python3
"""QQ 音乐时长管理 - 后端启动入口"""
import sys
from pathlib import Path
import uvicorn

if __name__ == "__main__":
    # 确保 backend 包可被导入
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    print("=" * 50)
    print("  QQ 音乐时长管理系统")
    print("  Web 端地址: http://localhost:5800")
    print("=" * 50)
    uvicorn.run("backend.server:app", host="0.0.0.0", port=5800, reload=True)