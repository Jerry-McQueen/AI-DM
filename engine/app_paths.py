"""应用路径解析（PyInstaller 打包支持）。

- resource_dir(): 只读资源（模块/配置/前端产物/规则索引）。
  开发模式 = 项目根；打包后 = PyInstaller 解包目录 sys._MEIPASS。
- app_dir(): 可写数据（存档/数据库/记忆）。
  开发模式 = 项目根；打包后 = EXE 所在目录。
- data_dir(): app_dir/data

设计：开发模式下二者相等 → 现有行为零变化；打包后读写分离，
运行数据落在 EXE 旁边，不写进临时解包目录。
"""

from __future__ import annotations

import os
import sys


def _is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_dir() -> str:
    """只读资源目录。"""
    if _is_frozen():
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return _project_root_from_source()


def app_dir() -> str:
    """可写数据目录。"""
    if _is_frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    return resource_dir()


def data_dir() -> str:
    return os.path.join(app_dir(), "data")


def _project_root_from_source() -> str:
    # engine/app_paths.py 的上上级 = 项目根
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
