"""AI-DM 一键启动器（PyInstaller 打包入口；开发环境亦可直接运行）。

启动 Web 服务并自动打开浏览器。运行数据（存档/数据库）写入 EXE 所在目录。
"""

from __future__ import annotations

import os
import shutil
import sys
import threading
import time
import webbrowser

HOST = "127.0.0.1"
PORT = 8000


def _force_utf8() -> None:
    """Windows 控制台默认 GBK，emoji/符号 print 会 UnicodeEncodeError。

    将 stdout/stderr 重配为 UTF-8，避免打包 EXE 启动即崩溃。
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass


def _prepare_runtime() -> None:
    """首启准备：把打包资源内的 config.yaml 复制到 EXE 旁（可编辑），
    并确保运行数据目录存在。开发模式两者同目录，跳过复制。"""
    from engine.app_paths import app_dir, data_dir, resource_dir

    os.chdir(app_dir())  # .env / 相对路径解析以 EXE 目录为准
    external_config = os.path.join(app_dir(), "config.yaml")
    bundled_config = os.path.join(resource_dir(), "config.yaml")
    if (
        os.path.isfile(bundled_config)
        and not os.path.isfile(external_config)
        and os.path.abspath(bundled_config) != os.path.abspath(external_config)
    ):
        shutil.copy2(bundled_config, external_config)
        print(f"[启动器] 已生成可编辑配置: {external_config}")
    os.makedirs(data_dir(), exist_ok=True)


def _health_warning() -> None:
    """启动自检（非阻塞，仅打印未通过项）。"""
    try:
        from scripts.check_health import run_checks, warn_failures

        warn_failures(run_checks())
    except Exception:  # noqa: BLE001 - 自检失败不阻断启动
        pass


def _open_browser(url: str, delay: float = 2.0) -> None:
    def _do() -> None:
        time.sleep(delay)
        webbrowser.open(url)

    threading.Thread(target=_do, daemon=True).start()


def main() -> None:
    _force_utf8()
    _prepare_runtime()
    from api.server import app
    import uvicorn

    url = f"http://{HOST}:{PORT}"
    print("=" * 54)
    print("  AI Dungeon Master")
    print(f"  服务地址: {url}")
    print("  关闭此窗口即停止服务。")
    print("=" * 54)

    _health_warning()
    _open_browser(url)
    uvicorn.run(app, host=HOST, port=PORT, log_level="info")


if __name__ == "__main__":
    main()
