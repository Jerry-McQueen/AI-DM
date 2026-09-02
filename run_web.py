#!/usr/bin/env python3
"""AI Dungeon Master Web 启动脚本。"""

from __future__ import annotations

import argparse
import os
import sys

import uvicorn


def _print_health_warnings() -> None:
    """启动自检：打印未通过项（非阻塞）。"""
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts"))
        from check_health import run_checks, warn_failures

        warn_failures(run_checks())
    except Exception:  # noqa: BLE001 - 自检失败不阻断启动
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description="AI DM Web Server")
    parser.add_argument("--mode", choices=["dev", "prod"], default="dev")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    _print_health_warnings()

    print(f"🎲 AI Dungeon Master Web Server ({args.mode})")
    print(f"   API: http://{args.host}:{args.port}")
    if args.mode == "dev":
        print("   Frontend: cd frontend && npm run dev")

    uvicorn.run(
        "api.server:app",
        host=args.host,
        port=args.port,
        reload=(args.mode == "dev"),
    )


if __name__ == "__main__":
    main()
