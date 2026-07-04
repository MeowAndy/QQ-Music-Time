import json
import logging
import asyncio
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .account_store import AccountStore, StoredAccount, AccountNotFoundError, AccountSelectionError, AccountStoreError
from .credential_utils import parse_credential, CredentialParseError
from .qqyy import (
    QQMusicClient, QQMusicAuth, QQMusicClientError,
    fetch_qr_code, poll_qr_status, refresh_credential,
    report_play_time, save_data_url_image,
    format_play_time, search_songs,
)
from .auto_play import (
    AutoPlayManager, calculate_auto_play_interval,
    estimate_play_seconds_from_report_count,
    format_auto_play_interval,
)
from .batch_utils import run_blocking, run_blocking_batch

logger = logging.getLogger("qqyy")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

# 内存日志 —— 供前端实时查看
LOG_RING_MAX = 200
log_ring: deque[str] = deque(maxlen=LOG_RING_MAX)

class RingBufferHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        msg = self.format(record)
        log_ring.append(msg)

_ring_handler = RingBufferHandler()
_ring_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
logger.addHandler(_ring_handler)

# 初始化
BASE_DIR = Path(__file__).resolve().parent.parent
store = AccountStore(BASE_DIR / "backend" / "data" / "qqyy_accounts.json")
temp_dir = BASE_DIR / "backend" / "tmp"
temp_dir.mkdir(parents=True, exist_ok=True)

auto_play_manager = AutoPlayManager()

# 专用 QR 轮询线程池，防止长时间阻塞默认线程池
_qr_poll_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="qr_poll")

# 默认用户 key（单用户模式，web 端所有账号归到一个用户下）
DEFAULT_USER_KEY = "web_admin"

# ------ FastAPI ------
app = FastAPI(title="QQ 音乐时长管理", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ------ API 模型 ------

class BindRequest(BaseModel):
    alias: str
    uin: str
    qqmusic_key: str

class SwitchRequest(BaseModel):
    alias: str

class DeleteRequest(BaseModel):
    alias: str

class RefreshKeyRequest(BaseModel):
    alias: str = ""

class PlayTimeRequest(BaseModel):
    alias: str = ""

class AutoPlayRequest(BaseModel):
    alias: str = ""

class StopAutoPlayRequest(BaseModel):
    alias: str

class ReportRequest(BaseModel):
    report_type: str  # 年报/月报/周报/日报
    alias: str = ""

class SearchSongRequest(BaseModel):
    keyword: str
    limit: int = 20

class SetSongRequest(BaseModel):
    alias: str
    song_id: str
    song_name: str
    singer: str = ""

class SetGlobalSongRequest(BaseModel):
    song_id: str
    song_name: str
    singer: str = ""


# ------ 辅助函数 ------

def _make_client(account: StoredAccount) -> QQMusicClient:
    return QQMusicClient(QQMusicAuth(uin=account.uin, qqmusic_key=account.qqmusic_key))


def _resolve_account(alias: str = "") -> StoredAccount:
    return store.resolve_account(DEFAULT_USER_KEY, alias or None)


def _get_accounts() -> list[StoredAccount]:
    return store.list_accounts(DEFAULT_USER_KEY)


# ------ API 路由 ------

@app.get("/api/accounts")
async def api_list_accounts():
    """获取所有账号列表"""
    accounts = _get_accounts()
    default_alias = store.get_default_alias(DEFAULT_USER_KEY)
    running_aliases = auto_play_manager.get_running_accounts(DEFAULT_USER_KEY)
    global_song = store.get_global_song(DEFAULT_USER_KEY)
    return {
        "accounts": [
            {
                "alias": a.alias,
                "uin": a.uin,
                "is_default": a.alias == default_alias,
                "is_auto_playing": a.alias in running_aliases,
                "updated_at": a.updated_at,
                "song_id": a.song_id,
                "song_name": a.song_name,
                "singer": a.singer,
            }
            for a in accounts
        ],
        "default_alias": default_alias,
        "global_song": global_song,
    }


@app.post("/api/accounts/bind")
async def api_bind_account(req: BindRequest):
    """手动绑定账号"""
    try:
        store.upsert_account(DEFAULT_USER_KEY, req.alias, req.uin, req.qqmusic_key)
        return {"success": True, "message": f"已绑定账号 {req.alias}"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/accounts/switch")
async def api_switch_account(req: SwitchRequest):
    """切换默认账号"""
    try:
        store.set_default_account(DEFAULT_USER_KEY, req.alias)
        return {"success": True, "message": f"已切换默认账号为 {req.alias}"}
    except AccountNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/api/accounts/delete")
async def api_delete_account(req: DeleteRequest):
    """删除账号"""
    try:
        store.delete_account(DEFAULT_USER_KEY, req.alias)
        return {"success": True, "message": f"已删除账号 {req.alias}"}
    except AccountNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ------ 二维码登录 ------

@app.get("/api/auth/qrcode")
async def api_get_qrcode(alias: str = ""):
    """获取登录二维码"""
    if not alias:
        alias = "大号"
        existing = _get_accounts()
        if any(a.alias == alias for a in existing):
            raise HTTPException(status_code=400, detail='账号 "大号" 已存在，请指定别名')

    try:
        logger.info(f"获取二维码, alias={alias}")
        base64_image, identifier = await run_blocking(fetch_qr_code)
        qr_path = temp_dir / f"qr_{identifier}.png"
        save_data_url_image(f"data:image/png;base64,{base64_image}", qr_path)
        logger.info(f"二维码获取成功, identifier={identifier}")
        return {
            "success": True,
            "identifier": identifier,
            "qr_image": f"/api/qrcode/{identifier}",
            "alias": alias,
        }
    except Exception as e:
        logger.warning(f"获取二维码失败: {e}")
        raise HTTPException(status_code=500, detail="获取二维码失败，请稍后重试")


@app.get("/api/qrcode/{identifier}")
async def api_get_qrcode_image(identifier: str):
    """获取二维码图片"""
    qr_path = temp_dir / f"qr_{identifier}.png"
    if not qr_path.exists():
        raise HTTPException(status_code=404, detail="二维码已过期")
    return FileResponse(str(qr_path), media_type="image/png")


@app.get("/api/auth/poll")
async def api_poll_qr(identifier: str, alias: str = ""):
    """轮询二维码状态——后台持续轮询，前端只管读缓存状态"""
    # 检查二维码是否有效
    qr_path = temp_dir / f"qr_{identifier}.png"
    if not qr_path.exists():
        return {"success": False, "status": "expired", "message": "二维码已过期，请重新获取"}
    
    qr_age = time.time() - qr_path.stat().st_mtime
    if qr_age > 180:
        _clean_qr_image(identifier)
        return {"success": False, "status": "expired", "message": "二维码已过期，请重新获取"}

    # 启动后台持续轮询（如果尚未启动）
    asyncio.ensure_future(_start_continuous_qr_poll(identifier))

    # 直接从内存状态读取最新结果
    state = _qr_poll_state.get(identifier, {})
    status = state.get("status", "waiting")

    if status == "scanned":
        return {"success": False, "status": "scanned", "message": "已扫码，请在手机上确认"}

    if status == "confirmed":
        result = state["result"]
        credential_raw = result.get("credential")
        if not credential_raw:
            logger.warning("登录失败: 未获取到凭证")
            _clean_qr_image(identifier)
            _clear_qr_poll_state(identifier)
            return {"success": False, "status": "failed", "message": "登录失败，未获取到凭证"}

        try:
            parsed = parse_credential(credential_raw, require_uin=True)
        except CredentialParseError as e:
            logger.warning(f"凭证解析失败: {e}")
            _clean_qr_image(identifier)
            _clear_qr_poll_state(identifier)
            return {"success": False, "status": "failed", "message": "登录失败，凭证中缺少必要字段"}

        if not alias:
            alias = "大号"

        store.upsert_account(
            DEFAULT_USER_KEY,
            alias,
            parsed.uin or "",
            parsed.musickey,
            parsed.credential_str,
        )
        logger.info(f"扫码登录成功, alias={alias}")
        _clean_qr_image(identifier)
        _clear_qr_poll_state(identifier)
        return {
            "success": True,
            "status": "success",
            "message": f'扫码登录成功，已绑定账号 "{alias}"',
            "alias": alias,
        }

    if status == "expired":
        _clean_qr_image(identifier)
        _clear_qr_poll_state(identifier)
        return {"success": False, "status": "expired", "message": "二维码已过期，请重新获取"}

    return {"success": False, "status": "waiting", "message": "等待扫码..."}


# 二维码持续轮询状态
_qr_poll_state: dict[str, dict] = {}
_qr_poll_in_progress: dict[str, bool] = {}


def _clear_qr_poll_state(identifier: str) -> None:
    _qr_poll_state.pop(identifier, None)
    _qr_poll_in_progress.pop(identifier, None)


async def _start_continuous_qr_poll(identifier: str) -> None:
    """后台轮询：持续最多 70 秒，遇到 API 偶发错误自动重试"""
    if _qr_poll_in_progress.get(identifier):
        return
    _qr_poll_in_progress[identifier] = True

    loop = asyncio.get_running_loop()
    start_time = time.time()
    max_duration = 70
    logger.info(f"二维码后台轮询开始, identifier={identifier}")

    while time.time() - start_time < max_duration:
        remaining = max(10, int(max_duration - (time.time() - start_time)))
        try:
            result = await loop.run_in_executor(
                _qr_poll_executor,
                partial(poll_qr_status, identifier, min(remaining, 10), 12)
            )
        except Exception as e:
            logger.warning(f"二维码轮询异常(将重试): {e}")
            await asyncio.sleep(1)
            continue

        if result is None:
            # API 返回异常结果，稍后重试
            await asyncio.sleep(1)
            continue

        event = result.get("event", "")
        credential = result.get("credential")
        logger.info(f"二维码结果: event={event}, credential={'有' if credential else '无'}, identifier={identifier}")

        if credential:
            _qr_poll_state[identifier] = {"status": "confirmed", "result": result}
            _qr_poll_in_progress.pop(identifier, None)
            return

        if event == "scanned":
            _qr_poll_state[identifier] = {"status": "scanned"}
            # 已扫码，继续等待确认
            continue

        # TIMEOUT — 继续下一轮等待
        continue

    # 总超时
    logger.info(f"二维码轮询总体超时, identifier={identifier}")
    _qr_poll_state[identifier] = {"status": "expired"}
    _qr_poll_in_progress.pop(identifier, None)


def _clean_qr_image(identifier: str) -> None:
    """清理二维码图片"""
    qr_path = temp_dir / f"qr_{identifier}.png"
    if qr_path.exists():
        qr_path.unlink(missing_ok=True)


@app.post("/api/auth/refresh")
async def api_refresh_key(req: RefreshKeyRequest):
    """刷新账号密钥"""
    try:
        account = _resolve_account(req.alias)
    except (AccountNotFoundError, AccountSelectionError) as e:
        raise HTTPException(status_code=404, detail=str(e))

    if not account.credential:
        raise HTTPException(status_code=400, detail="没有缓存的凭证，无法刷新，请重新扫码登录")

    try:
        resp = await run_blocking(refresh_credential, account.credential)
    except Exception as e:
        logger.warning(f"刷新密钥失败: {e}")
        raise HTTPException(status_code=500, detail="刷新密钥失败，请稍后重试")

    parsed = _parse_refreshed_credential(resp)
    if parsed is None:
        raise HTTPException(status_code=500, detail="刷新失败，新凭证格式异常或缺少 musickey")

    musickey, credential_str = parsed
    try:
        store.update_account_key(DEFAULT_USER_KEY, account.alias, musickey, credential_str)
    except AccountStoreError as e:
        raise HTTPException(status_code=500, detail=str(e))

    return {"success": True, "message": f'账号 "{account.alias}" 密钥刷新成功'}


@app.post("/api/auth/refresh-all")
async def api_refresh_all_keys():
    """一键刷新所有账号密钥"""
    accounts = _get_accounts()
    if not accounts:
        raise HTTPException(status_code=400, detail="还没有绑定 QQ 音乐账号")

    def _refresh(account: StoredAccount) -> tuple[str, bool, str]:
        if not account.credential:
            return account.alias, False, "没有缓存的凭证"
        try:
            resp = refresh_credential(account.credential)
        except Exception as e:
            return account.alias, False, f"刷新失败: {e}"
        parsed = _parse_refreshed_credential(resp)
        if parsed is None:
            return account.alias, False, "凭证格式异常"
        musickey, credential_str = parsed
        try:
            store.update_account_key(DEFAULT_USER_KEY, account.alias, musickey, credential_str)
            return account.alias, True, "成功"
        except AccountStoreError as e:
            return account.alias, False, str(e)

    done = await run_blocking_batch(accounts, _refresh, return_exceptions=True)
    results = []
    for account, item in zip(accounts, done):
        if isinstance(item, BaseException):
            results.append({"alias": account.alias, "success": False, "message": "刷新异常"})
        else:
            alias, ok, msg = item
            results.append({"alias": alias, "success": ok, "message": msg})

    success_count = sum(1 for r in results if r["success"])
    return {
        "success": True,
        "success_count": success_count,
        "total": len(results),
        "results": results,
    }


def _parse_refreshed_credential(resp: dict[str, Any]) -> tuple[str, str] | None:
    data = resp.get("data", {})
    credential_raw = data.get("credential") if isinstance(data, dict) else None
    credential_raw = credential_raw or resp.get("credential")
    if not credential_raw:
        return None
    try:
        parsed = parse_credential(credential_raw, require_uin=False)
    except CredentialParseError:
        return None
    return parsed.musickey, parsed.credential_str


# ------ 信息查询 ------

@app.get("/api/account/info")
async def api_account_info(alias: str = ""):
    """查询账号信息"""
    try:
        account = _resolve_account(alias)
    except (AccountNotFoundError, AccountSelectionError) as e:
        raise HTTPException(status_code=404, detail=str(e))

    client = _make_client(account)
    try:
        info = await run_blocking(client.get_account_info, account.alias)
        return {"success": True, "info": info}
    except QQMusicClientError:
        raise HTTPException(status_code=500, detail="QQ 音乐接口请求失败，请检查 uin 或 qqmusic_key 是否有效")


@app.get("/api/accounts/info-all")
async def api_all_account_info():
    """查询所有账号信息"""
    accounts = _get_accounts()
    if not accounts:
        raise HTTPException(status_code=400, detail="还没有绑定 QQ 音乐账号")

    def _fetch(account: StoredAccount) -> tuple[str, dict | None]:
        client = _make_client(account)
        try:
            info = client.get_account_info(account.alias)
            return account.alias, info
        except QQMusicClientError:
            return account.alias, None

    done = await run_blocking_batch(accounts, _fetch, return_exceptions=True)
    results = []
    for account, item in zip(accounts, done):
        if isinstance(item, BaseException):
            results.append({"alias": account.alias, "success": False, "info": None})
        else:
            alias, info = item
            results.append({"alias": alias, "success": info is not None, "info": info})

    return {"success": True, "results": results}


# ------ 歌曲搜索 ------ 

@app.post("/api/song/search")
async def api_search_songs(req: SearchSongRequest):
    """搜索 QQ 音乐歌曲"""
    try:
        results = await run_blocking(search_songs, req.keyword, req.limit)
        return {"success": True, "results": results}
    except Exception as e:
        logger.warning(f"搜索歌曲失败: {e}")
        raise HTTPException(status_code=500, detail="搜索歌曲失败")


@app.post("/api/song/set")
async def api_set_song(req: SetSongRequest):
    """设置账号刷歌的歌曲"""
    try:
        store.update_account_song(DEFAULT_USER_KEY, req.alias, req.song_id, req.song_name, req.singer)
        logger.info(f'设置账号 "{req.alias}" 刷歌歌曲: {req.song_name} ({req.song_id})')
        return {"success": True, "message": f'已设置账号 "{req.alias}" 刷歌歌曲为 "{req.song_name}"'}
    except AccountNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/song/global-set")
async def api_set_global_song(req: SetGlobalSongRequest):
    """设置全局默认刷歌歌曲"""
    try:
        store.set_global_song(DEFAULT_USER_KEY, req.song_id, req.song_name, req.singer)
        name = req.song_name or "默认歌曲（硬编码）"
        logger.info(f'设置全局默认刷歌歌曲: {req.song_name} ({req.song_id})')
        return {"success": True, "message": f'已设置全局默认刷歌歌曲为 "{name}"'}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/song/global-clear")
async def api_clear_global_song():
    """清除全局默认歌曲，恢复为硬编码默认"""
    try:
        store.set_global_song(DEFAULT_USER_KEY, "", "", "")
        logger.info("已清除全局默认刷歌歌曲，恢复为硬编码默认")
        return {"success": True, "message": "已清除全局默认歌曲，恢复为硬编码默认"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ------ 刷时长 ------

@app.post("/api/play/report")
async def api_report_play_time(req: PlayTimeRequest):
    """刷一次时长（10分钟）"""
    try:
        account = _resolve_account(req.alias)
    except (AccountNotFoundError, AccountSelectionError) as e:
        raise HTTPException(status_code=404, detail=str(e))

    sid, sname, ssinger = store.get_effective_song(DEFAULT_USER_KEY, account)
    try:
        await auto_play_manager.report_once(account, sid, sname, ssinger)
        return {"success": True, "message": f'账号 "{account.alias}" 刷时长成功（10 分钟）'}
    except Exception as e:
        logger.warning(f"刷时长失败: {e}")
        raise HTTPException(status_code=500, detail="刷时长失败，请稍后重试")


@app.post("/api/play/auto-start")
async def api_auto_start(req: AutoPlayRequest):
    """启动自动刷时长"""
    try:
        account = _resolve_account(req.alias)
    except (AccountNotFoundError, AccountSelectionError) as e:
        raise HTTPException(status_code=404, detail=str(e))

    if auto_play_manager.is_running(DEFAULT_USER_KEY, account.alias):
        raise HTTPException(status_code=400, detail=f'账号 "{account.alias}" 自动刷时长已在运行中')

    sid, sname, ssinger = store.get_effective_song(DEFAULT_USER_KEY, account)
    try:
        await auto_play_manager.report_once(account, sid, sname, ssinger)
    except Exception as e:
        logger.warning(f"自动刷时长首刷失败: {e}")
        raise HTTPException(status_code=500, detail=f'账号 "{account.alias}" 自动刷时长首刷失败')

    interval_text = format_auto_play_interval(calculate_auto_play_interval(estimate_play_seconds_from_report_count(1)))
    try:
        client = _make_client(account)
        current_play_seconds = await run_blocking(client.get_account_play_time_seconds)
        interval_text = format_auto_play_interval(calculate_auto_play_interval(current_play_seconds))
    except Exception:
        pass

    if not auto_play_manager.start(DEFAULT_USER_KEY, account, initial_count=1, initial_delay=True,
                                   song_id=sid, song_name=sname, singer=ssinger):
        raise HTTPException(status_code=400, detail=f'账号 "{account.alias}" 自动刷时长已在运行中')

    return {
        "success": True,
        "message": f'账号 "{account.alias}" 自动刷时长已启动',
        "interval": interval_text,
    }


@app.post("/api/play/auto-stop")
async def api_auto_stop(req: StopAutoPlayRequest):
    """停止自动刷时长"""
    ok = auto_play_manager.stop(DEFAULT_USER_KEY, req.alias)
    if not ok:
        raise HTTPException(status_code=400, detail=f'账号 "{req.alias}" 没有正在运行的自动刷时长任务')
    return {"success": True, "message": f'账号 "{req.alias}" 自动刷时长已停止'}


@app.post("/api/play/auto-start-all")
async def api_auto_start_all():
    """所有账号启动自动刷时长"""
    accounts = _get_accounts()
    if not accounts:
        raise HTTPException(status_code=400, detail="还没有绑定 QQ 音乐账号")

    started = []
    running = []
    for account in accounts:
        sid, sname, ssinger = store.get_effective_song(DEFAULT_USER_KEY, account)
        if auto_play_manager.start(DEFAULT_USER_KEY, account, song_id=sid, song_name=sname, singer=ssinger):
            started.append(account.alias)
        else:
            running.append(account.alias)

    return {
        "success": True,
        "started": started,
        "running": running,
        "message": f"已启动 {len(started)} 个，已在运行 {len(running)} 个",
    }


@app.post("/api/play/report-all")
async def api_report_all():
    """所有账号刷一次时长"""
    accounts = _get_accounts()
    if not accounts:
        raise HTTPException(status_code=400, detail="还没有绑定 QQ 音乐账号")

    def _report(account: StoredAccount) -> tuple[str, bool]:
        try:
            sid, sname, ssinger = store.get_effective_song(DEFAULT_USER_KEY, account)
            report_play_time(account.uin, account.qqmusic_key, song_id=sid, song_name=sname, singer=ssinger)
            return account.alias, True
        except Exception:
            return account.alias, False

    done = await run_blocking_batch(accounts, _report, submit_delay_seconds=3, return_exceptions=True)
    results = []
    for account, item in zip(accounts, done):
        if isinstance(item, BaseException):
            results.append({"alias": account.alias, "success": False})
        else:
            alias, ok = item
            results.append({"alias": alias, "success": ok})

    return {"success": True, "results": results, "total": len(results)}


@app.get("/api/play/auto-status")
async def api_auto_status():
    """获取自动刷时长状态"""
    running = auto_play_manager.get_all_running_tasks()
    return {
        "success": True,
        "running_tasks": running,
        "count": len(running),
    }


# ------ 日志 ------（前面的queue import已添加）

@app.get("/api/logs")
async def api_get_logs():
    """获取最近的日志"""
    return {"success": True, "logs": list(log_ring)}


# ------ 报告图片 ------

@app.get("/api/report/detail")
async def api_get_detail_image(alias: str = ""):
    """获取详情图片"""
    try:
        account = _resolve_account(alias)
    except (AccountNotFoundError, AccountSelectionError) as e:
        raise HTTPException(status_code=404, detail=str(e))

    client = _make_client(account)
    try:
        image_path = await run_blocking(client.download_detail_image, temp_dir)
        return FileResponse(str(image_path), media_type="image/jpeg", filename=image_path.name)
    except QQMusicClientError as e:
        raise HTTPException(status_code=500, detail=f"生成详情图片失败: {e}")


@app.get("/api/report/{report_type}")
async def api_get_report(report_type: str, alias: str = ""):
    """获取听歌报告图片"""
    report_map = {"year": 4, "month": 3, "week": 2, "day": 1}
    type_id = report_map.get(report_type)
    if type_id is None:
        raise HTTPException(status_code=400, detail="无效的报告类型，请使用 year/month/week/day")

    try:
        account = _resolve_account(alias)
    except (AccountNotFoundError, AccountSelectionError) as e:
        raise HTTPException(status_code=404, detail=str(e))

    client = _make_client(account)
    try:
        image_path = await run_blocking(client.download_summary_image, type_id, temp_dir)
        return FileResponse(str(image_path), media_type="image/jpeg", filename=image_path.name)
    except QQMusicClientError as e:
        raise HTTPException(status_code=500, detail=f"生成总结图片失败: {e}")


# ------ 静态文件服务（前端） ------

frontend_dir = BASE_DIR / "frontend"
if frontend_dir.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")


# ------ 启动 / 关闭 ------

@app.on_event("startup")
async def startup():
    logger.info("QQ 音乐时长管理服务启动")


@app.on_event("shutdown")
async def shutdown():
    await auto_play_manager.shutdown()
    _qr_poll_executor.shutdown(wait=False)