# 🎵 QQ-Music-Time

> **QQ 音乐时长管理系统** — 本地化 Web 管理端，支持多账号管理、自动挂机时长、听歌报告一键生成。

![Python](https://img.shields.io/badge/Python-3.8%2B-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.104+-green)
![Vue 3](https://img.shields.io/badge/Vue-3-4fc08d)
![License](https://img.shields.io/badge/License-MIT-orange)

---

## 📖 项目介绍

**QQ-Music-Time** 是一个本地化的 QQ 音乐 Web 管理工具，基于 [astrbot_plugin_qqyy](https://github.com/27xk/astrbot_plugin_qqyy) 的核心逻辑，重构为独立的 Web 应用。

### 🎯 它能做什么？

| 功能 | 说明 |
|------|------|
| 🔐 **QQ 扫码登录** | 浏览器生成二维码，手机 QQ 扫码即可登录 |
| 👥 **多账号管理** | 同时管理多个 QQ 音乐账号，随时切换 |
| ⏱ **时长挂机** | 自动为账号上报播放时长，后台静默运行 |
| 📊 **听歌报告** | 一键生成年度/月度听歌报告图片 |
| 📜 **实时日志** | Web 界面实时查看后端运行日志，方便排查问题 |

### 💡 适用场景

- QQ 音乐重度用户，想要查看/管理自己的听歌时长
- 需要为多个 QQ 音乐账号上报听歌时长的用户
- 想生成个性化听歌报告分享到社交平台
- 了解 QQ 音乐 API 交互的技术爱好者

---

## 🚀 快速开始

### 环境要求

- **Python 3.8 或更高版本**
- 稳定的网络连接（用于调用 QQ 音乐 API）

### 📦 Windows 一键启动

```batch
# 双击 start.bat 即可，或命令行执行：
start.bat
```

脚本会自动完成：
1. ✅ 检查 Python 环境
2. ✅ 自动安装所有依赖
3. ✅ 启动 Web 服务并打开浏览器

### 🐧 Linux / macOS 一键启动

```bash
# 给予执行权限（首次）
chmod +x start.sh

# 运行
bash start.sh
```

脚本会自动完成：
1. ✅ 检查 Python3 环境
2. ✅ 自动安装所有依赖
3. ✅ 启动 Web 服务并自动打开浏览器

### 🛠 手动安装（通用）

```bash
# 1. 克隆或下载项目
git clone https://github.com/<你的用户名>/QQ-Music-Time.git
cd QQ-Music-Time

# 2. 安装依赖
pip install -r requirements.txt

# 3. 启动服务
python main.py

# 4. 打开浏览器访问
#    http://localhost:5800
```

---

## 🖥 使用指南

### 第一步：登录账号

1. 打开浏览器访问 `http://localhost:5800`
2. 点击 **「添加账号」** 按钮
3. 弹出二维码后，打开手机 **QQ** 扫码
4. 手机端确认登录，浏览器自动获取登录态
5. 给账号设置一个备注名（如"我的主号"）

### 第二步：管理账号

- 在账号列表中可以看到所有已登录的账号
- 每个账号显示：昵称、状态、最后活跃时间
- 可以 **删除** 不再使用的账号

### 第三步：自动挂机

1. 在 **「挂机刷时长」** 页面选择一个账号
2. 设置挂机参数（间隔时间等）
3. 点击 **「开始挂机」**
4. 系统会在后台自动上报播放时长
5. 可以随时 **「停止挂机」**

### 第四步：生成报告

1. 在 **「音乐报告」** 页面选择一个账号
2. 点击 **「生成年度报告」** 或 **「生成月度报告」**
3. 系统自动生成报告图片并展示

---

## 🏗 技术架构

```
QQ-Music-Time/
├── backend/                    # Python 后端
│   ├── server.py              # FastAPI Web 服务 + REST API 路由
│   ├── qqyy.py                # QQ 音乐核心 API（签名、认证、上报）
│   ├── account_store.py       # 账号数据持久化（JSON 文件）
│   ├── auto_play.py           # 自动挂机管理器（后台任务）
│   ├── credential_utils.py    # 登录凭证解析
│   └── batch_utils.py         # 异步工具函数
├── frontend/
│   └── index.html             # Vue 3 SPA 单页应用（CDN 加载）
├── main.py                    # 应用入口（启动 Uvicorn 服务器）
├── requirements.txt           # Python 依赖清单
├── start.bat                  # Windows 一键启动脚本
├── start.sh                   # Linux/macOS 一键启动脚本
└── README.md                  # 本文件
```

### 技术栈

| 层级 | 技术 | 说明 |
|------|------|------|
| **前端** | Vue 3 (CDN) + Tailwind CSS (CDN) | 无需构建工具，即改即用 |
| **后端** | Python FastAPI | 高性能异步 Web 框架 |
| **API 通信** | RESTful JSON API | 前后端分离 |
| **数据持久化** | JSON 文件存储 | 轻量无需数据库 |
| **QQ 音乐 API** | 逆向工程 HTTP 接口 | 签名算法 + 登录态维护 |

### API 概览

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/qrcode` | POST | 生成 QQ 扫码二维码 |
| `/api/qrcode/poll` | GET | 轮询二维码扫码状态 |
| `/api/accounts` | GET | 获取所有已保存账号 |
| `/api/accounts` | POST | 保存账号信息 |
| `/api/accounts/{key}` | DELETE | 删除指定账号 |
| `/api/play-time` | POST | 上报播放时长 |
| `/api/auto-play` | POST | 启动自动挂机 |
| `/api/auto-play/stop` | POST | 停止自动挂机 |
| `/api/report` | POST | 生成听歌报告 |
| `/api/logs` | GET | 获取实时日志 |

---

## ⚙️ 配置说明

所有配置在 `backend/server.py` 中集中管理：

```python
# 服务器端口（默认 5800）
port = 5800

# 二维码轮询超时（秒）
QR_POLL_TIMEOUT = 70

# 日志环形缓冲区大小
LOG_RING_MAX = 200

# 通用线程池大小
THREAD_POOL_SIZE = 8
```

> 💡 **提示**：如需修改端口，编辑 `main.py` 中的 `port` 参数即可。

---

## 🔧 常见问题

<details>
<summary><b>❓ 启动报错 "Python 未找到"</b></summary>

**Windows**: 前往 [python.org](https://www.python.org/downloads/) 下载安装，安装时**务必勾选** "Add Python to PATH"。
**Ubuntu/Debian**: `sudo apt install python3 python3-pip`
**CentOS/RHEL**: `sudo yum install python3 python3-pip`
**macOS**: `brew install python3`
</details>

<details>
<summary><b>❓ 二维码无法加载或扫码后无反应</b></summary>

1. 检查网络连接是否正常
2. 二维码登录依赖外部 API 服务 `tk.27xk.cn`，偶尔可能不稳定
3. 刷新页面重新获取二维码重试
4. 查看 Web 界面 **「日志」** 面板获取详细错误信息
</details>

<details>
<summary><b>❓ 端口 5800 被占用</b></summary>

可以修改 `main.py` 中的端口号：
```python
# 将 5800 改为其他端口，如 8080
uvicorn.run("backend.server:app", host="0.0.0.0", port=8080, reload=True)
```
</details>

<details>
<summary><b>❓ 数据存在哪里？可以迁移吗？</b></summary>

所有账号数据保存在 `backend/data/qqyy_accounts.json`，直接复制该文件即可迁移到其他设备。
</details>

<details>
<summary><b>❓ Linux 下提示 "权限不足"</b></summary>

```bash
chmod +x start.sh
# 或手动指定 Python
python3 main.py
```
</details>

---

## 📸 界面预览

| 页面 | 说明 |
|------|------|
| **仪表盘** | 概览：账号总数、在线数、挂机状态 |
| **账号管理** | 扫码登录、多账号列表、删除账号 |
| **挂机刷时长** | 选择账号、启动/停止自动上报 |
| **音乐报告** | 一键生成年度/月度听歌报告 |
| **实时日志** | 查看后端运行日志，便于调试 |

> 打开浏览器访问 `http://localhost:5800` 即可体验完整界面。

---

## 📄 许可证

本项目基于 **MIT 许可证** 开源。

```
MIT License

Copyright (c) 2025 QQ-Music-Time

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions...
```

---

## 🙏 致谢

- [astrbot_plugin_qqyy](https://github.com/27xk/astrbot_plugin_qqyy) — 原始 QQ 音乐插件，提供核心 API 逻辑参考
- [FastAPI](https://fastapi.tiangolo.com/) — 高性能 Web 框架
- [Vue 3](https://vuejs.org/) — 渐进式前端框架
- [Tailwind CSS](https://tailwindcss.com/) — 实用优先的 CSS 框架

---

## ⭐ 支持项目

如果这个项目对你有帮助，欢迎在 GitHub 上 **Star** ⭐ 支持！

也欢迎提交 [Issues](https://github.com/<你的用户名>/QQ-Music-Time/issues) 和 [Pull Requests](https://github.com/<你的用户名>/QQ-Music-Time/pulls)。