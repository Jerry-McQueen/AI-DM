from __future__ import annotations

import json
import os
import random
from typing import Any
from urllib.parse import urlsplit
from urllib.parse import quote

import requests
import streamlit as st
from websocket import WebSocketException, create_connection
from websocket._exceptions import WebSocketBadStatusException


DEFAULT_API_BASE = "http://127.0.0.1:8000"


def _init_state() -> None:
    if "api_base" not in st.session_state:
        st.session_state.api_base = os.getenv("AIDM_API_BASE", DEFAULT_API_BASE)
    if "modules" not in st.session_state:
        st.session_state.modules = []
    if "active_module" not in st.session_state:
        st.session_state.active_module = None
    if "game_state" not in st.session_state:
        st.session_state.game_state = None
    if "chapter_info" not in st.session_state:
        st.session_state.chapter_info = None
    if "gates_status" not in st.session_state:
        st.session_state.gates_status = None
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "error" not in st.session_state:
        st.session_state.error = None
    if "status" not in st.session_state:
        st.session_state.status = None
    if "character_name" not in st.session_state:
        st.session_state.character_name = ""
    if "character_meta" not in st.session_state:
        st.session_state.character_meta = {"races": [], "classes": [], "backgrounds": []}
    if "characters" not in st.session_state:
        st.session_state.characters = []
    if "ability_method" not in st.session_state:
        st.session_state.ability_method = "roll"
    if "roll_scores" not in st.session_state:
        st.session_state.roll_scores = [10, 10, 10, 10, 10, 10]
    if "point_buy_scores" not in st.session_state:
        st.session_state.point_buy_scores = [15, 14, 13, 12, 10, 8]
    if "history" not in st.session_state:
        st.session_state.history = []
    if "ui_language" not in st.session_state:
        st.session_state.ui_language = "zh-Hans"


def _ws_url_from_api(api_base: str) -> str:
    parsed = urlsplit((api_base or "").strip())
    if not parsed.scheme or not parsed.netloc:
        return "ws://127.0.0.1:8000/ws/game"
    ws_scheme = "wss" if parsed.scheme == "https" else "ws"
    return f"{ws_scheme}://{parsed.netloc}/ws/game"


def _api_request(method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    parsed = urlsplit((st.session_state.api_base or "").strip())
    if parsed.scheme and parsed.netloc:
        base = f"{parsed.scheme}://{parsed.netloc}"
    else:
        base = DEFAULT_API_BASE
    url = f"{base.rstrip('/')}{path}"
    try:
        resp = requests.request(method=method, url=url, json=payload, timeout=30)
        data = {}
        if resp.content:
            data = resp.json()
        if not resp.ok:
            detail = data.get("detail") if isinstance(data, dict) else None
            raise RuntimeError(str(detail or f"HTTP {resp.status_code}"))
        return data if isinstance(data, dict) else {}
    except requests.RequestException as err:
        raise RuntimeError(f"API request failed: {err}") from err


def _ws_request(payload: dict[str, Any]) -> dict[str, Any]:
    ws_url = _ws_url_from_api(st.session_state.api_base)
    try:
        ws = create_connection(ws_url, timeout=30)
        try:
            ws.send(json.dumps(payload, ensure_ascii=False))
            raw = ws.recv()
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8", errors="replace")
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {"type": "error", "message": "invalid websocket response"}
        finally:
            ws.close()
    except WebSocketBadStatusException as err:
        if "404" in str(err):
            raise RuntimeError(
                f"WebSocket 404: {ws_url}。后端可能运行在未安装 websockets/wsproto 的环境，"
                "请在后端环境安装 requirements.txt 并重启 run_web.py。"
            ) from err
        raise RuntimeError(f"WebSocket handshake failed: {err}") from err
    except WebSocketException as err:
        raise RuntimeError(f"WebSocket error: {err}") from err
    except OSError as err:
        raise RuntimeError(f"WebSocket connection failed: {err}") from err


def _apply_start_payload(data: dict[str, Any]) -> None:
    st.session_state.game_state = data.get("game_state")
    st.session_state.chapter_info = data.get("chapter_info")
    st.session_state.gates_status = data.get("gates_status")
    st.session_state.active_module = data.get("module_info")
    st.session_state.messages = []


def _handle_ws_message(msg: dict[str, Any]) -> None:
    msg_type = msg.get("type")

    if msg_type == "game_response":
        st.session_state.messages.append(
            {
                "role": "dm",
                "content": msg.get("answer_text", ""),
                "answer_code": msg.get("answer_code"),
                "narration": msg.get("narration"),
                "hint": msg.get("hint"),
                "gate_triggered": msg.get("gate_triggered"),
            }
        )
        st.session_state.game_state = msg.get("game_state")
        st.session_state.gates_status = msg.get("gates_status")
        if msg.get("chapter_info"):
            st.session_state.chapter_info = msg.get("chapter_info")
        return

    if msg_type == "chapter_advance":
        st.session_state.messages.append(
            {
                "role": "system",
                "content": msg.get("transition_text", ""),
            }
        )
        st.session_state.chapter_info = msg.get("new_chapter_info")
        st.session_state.game_state = msg.get("game_state")
        st.session_state.gates_status = msg.get("gates_status")
        return

    if msg_type == "state_update":
        st.session_state.game_state = msg.get("game_state")
        st.session_state.gates_status = msg.get("gates_status")
        return

    if msg_type == "error":
        raise RuntimeError(str(msg.get("message", "unknown websocket error")))

    raise RuntimeError(f"unsupported websocket message type: {msg_type}")


def _refresh_modules() -> None:
    data = _api_request("GET", "/api/modules/")
    st.session_state.modules = data.get("modules", [])


def _refresh_character_meta() -> None:
    data = _api_request("GET", "/api/characters/meta")
    st.session_state.character_meta = {
        "races": data.get("races", []),
        "classes": data.get("classes", []),
        "backgrounds": data.get("backgrounds", []),
    }


def _refresh_characters() -> None:
    data = _api_request("GET", "/api/characters/")
    st.session_state.characters = data.get("characters", [])


def _roll_4d6_drop_lowest() -> list[int]:
    scores: list[int] = []
    for _ in range(6):
        dice = [random.randint(1, 6) for _ in range(4)]
        dice.remove(min(dice))
        scores.append(sum(dice))
    return scores


def _point_buy_cost(score: int) -> int:
    table = {8: 0, 9: 1, 10: 2, 11: 3, 12: 4, 13: 5, 14: 7, 15: 9}
    return table.get(score, 99)


def _create_character(
    player_name: str,
    race: str,
    class_name: str,
    background: str,
    level: int,
    method: str,
    scores: list[int] | None,
) -> None:
    payload: dict[str, Any] = {
        "player_name": player_name,
        "race": race,
        "class_name": class_name,
        "background": background,
        "level": level,
        "method": method,
    }
    if scores is not None:
        payload["custom_scores"] = scores

    data = _api_request("POST", "/api/characters/", payload)
    st.session_state.status = data.get("message", "角色创建成功")
    st.session_state.character_name = player_name
    _refresh_characters()


def _start_game(module_id: str) -> None:
    payload: dict[str, Any] = {"language": st.session_state.ui_language}
    name = st.session_state.character_name.strip()
    if name:
        payload["character_name"] = name
    data = _api_request("POST", f"/api/modules/{quote(module_id)}/start", payload)
    _apply_start_payload(data)
    st.session_state.status = "已开始新游戏（已注入角色）" if name else "已开始新游戏"


def _load_game(module_id: str, use_backup: bool = False) -> None:
    data = _api_request(
        "POST",
        "/api/game/load",
        {
            "module_id": module_id,
            "use_backup": use_backup,
            "language": st.session_state.ui_language,
        },
    )
    _apply_start_payload(data)
    st.session_state.status = "已加载备份存档" if use_backup else "已加载存档"


def _save_game() -> None:
    _api_request("POST", "/api/game/save")
    st.session_state.status = "存档成功"


def _new_game_current() -> None:
    active = st.session_state.active_module or {}
    module_id = active.get("id")
    if not module_id:
        raise RuntimeError("no active module")

    payload: dict[str, Any] = {"module_id": module_id, "language": st.session_state.ui_language}
    name = st.session_state.character_name.strip()
    if name:
        payload["character_name"] = name

    data = _api_request("POST", "/api/game/new", payload)
    _apply_start_payload(data)
    st.session_state.status = "已开始新游戏"


def _refresh_history() -> None:
    data = _api_request("GET", "/api/game/history")
    st.session_state.history = data.get("history", [])


def _refresh_state() -> None:
    data = _api_request("GET", "/api/game/state")
    st.session_state.game_state = data.get("game_state")


def _quit_session() -> None:
    """前端会话退出：保存后清空本地状态，等价于 CLI /quit 的前端近似映射。"""
    try:
        _save_game()
    except Exception:
        pass
    st.session_state.game_state = None
    st.session_state.chapter_info = None
    st.session_state.gates_status = None
    st.session_state.messages = []
    st.session_state.history = []
    st.session_state.status = "已退出当前会话"


def _ask_question(text: str) -> None:
    content = text.strip()
    if not content:
        return
    st.session_state.messages.append({"role": "player", "content": content})
    msg = _ws_request({"type": "player_input", "content": content})
    _handle_ws_message(msg)


def _advance_chapter() -> None:
    msg = _ws_request({"type": "command", "content": "advance_chapter"})
    _handle_ws_message(msg)


def _render_sidebar() -> None:
    st.sidebar.title("AI DM 控制面板")
    st.sidebar.text_input("API Base", key="api_base")

    if st.sidebar.button("刷新模块", use_container_width=True):
        try:
            _refresh_modules()
            st.session_state.status = "模块列表已刷新"
            st.session_state.error = None
        except Exception as err:  # noqa: BLE001
            st.session_state.error = str(err)

    if st.sidebar.button("刷新角色库", use_container_width=True):
        try:
            _refresh_character_meta()
            _refresh_characters()
            st.session_state.status = "角色库已刷新"
            st.session_state.error = None
        except Exception as err:  # noqa: BLE001
            st.session_state.error = str(err)

    if st.session_state.status:
        st.sidebar.success(st.session_state.status)
    if st.session_state.error:
        st.sidebar.error(st.session_state.error)

    active = st.session_state.active_module or {}
    if active:
        st.sidebar.markdown(f"**当前模块**: {active.get('name', active.get('id', 'unknown'))}")


def _render_module_panel() -> None:
    st.subheader("模块")

    options = st.session_state.characters
    labels = [f"{c.get('player_name', '')} | {c.get('race', '')} {c.get('class_name', '')} Lv{c.get('level', 1)}" for c in options]

    selected_name = ""
    if labels:
        selected_label = st.selectbox("选择已保存角色", options=["(不使用角色)"] + labels, index=0)
        if selected_label != "(不使用角色)":
            idx = labels.index(selected_label)
            selected_name = str(options[idx].get("player_name", ""))

    manual_name = st.text_input(
        "或手动输入角色名",
        value=selected_name or st.session_state.character_name,
        placeholder="例如：艾莉亚",
    )
    st.session_state.character_name = manual_name.strip()
    st.caption("开始游戏时会把角色名透传给后端 start 接口的 character_name 字段。")

    modules = st.session_state.modules
    if not modules:
        st.info("暂无模块数据，点击左侧“刷新模块”。")
        return

    for mod in modules:
        module_id = mod.get("id", "")
        with st.container(border=True):
            st.markdown(f"**{mod.get('name', module_id)}**")
            st.caption(mod.get("description", ""))
            st.write(f"模式: {mod.get('game_mode', 'unknown')} | 版本: {mod.get('version', 'N/A')}")

            c1, c2, c3 = st.columns(3)
            if c1.button("开始新游戏", key=f"start-{module_id}", use_container_width=True):
                try:
                    _start_game(module_id)
                    st.session_state.error = None
                    st.rerun()
                except Exception as err:  # noqa: BLE001
                    st.session_state.error = str(err)

            if c2.button("加载存档", key=f"load-{module_id}", use_container_width=True):
                try:
                    _load_game(module_id, use_backup=False)
                    st.session_state.error = None
                    st.rerun()
                except Exception as err:  # noqa: BLE001
                    st.session_state.error = str(err)

            if c3.button("加载备份", key=f"loadbak-{module_id}", use_container_width=True):
                try:
                    _load_game(module_id, use_backup=True)
                    st.session_state.error = None
                    st.rerun()
                except Exception as err:  # noqa: BLE001
                    st.session_state.error = str(err)


def _render_character_panel() -> None:
    st.subheader("角色创建")

    meta = st.session_state.character_meta
    races = meta.get("races", [])
    classes = meta.get("classes", [])
    backgrounds = meta.get("backgrounds", [])

    if not races or not classes or not backgrounds:
        st.info("角色选项尚未加载，请点击左侧“刷新角色库”。")
        return

    player_name = st.text_input("角色名", key="create_player_name", value="")
    col_a, col_b, col_c, col_d = st.columns(4)
    race = col_a.selectbox("种族", options=races, key="create_race")
    class_name = col_b.selectbox("职业", options=classes, key="create_class")
    background = col_c.selectbox("背景", options=backgrounds, key="create_background")
    level = col_d.number_input("等级", min_value=1, max_value=20, value=1, step=1, key="create_level")

    method = st.radio(
        "能力值方式",
        options=["roll", "point_buy"],
        format_func=lambda x: "掷骰 (4d6 去最低)" if x == "roll" else "点数购 (27点)",
        key="ability_method",
    )

    if method == "roll":
        b1, b2 = st.columns([1, 3])
        if b1.button("重新掷骰", use_container_width=True):
            st.session_state.roll_scores = _roll_4d6_drop_lowest()
        scores = st.session_state.roll_scores
        b2.write(f"当前能力值（STR, DEX, CON, INT, WIS, CHA）: {scores}")
        chosen_scores = scores
        can_save = True
        tip = "将使用当前掷骰结果保存角色。"
    else:
        st.caption("点数购：每项 8-15，总花费不超过 27")
        keys = ["STR", "DEX", "CON", "INT", "WIS", "CHA"]
        cols = st.columns(6)
        current = []
        for idx, key in enumerate(keys):
            default_val = st.session_state.point_buy_scores[idx]
            value = cols[idx].number_input(key, min_value=8, max_value=15, value=int(default_val), step=1, key=f"pb_{key}")
            current.append(int(value))

        st.session_state.point_buy_scores = current
        cost = sum(_point_buy_cost(v) for v in current)
        st.write(f"当前点数花费: {cost} / 27")
        chosen_scores = current
        can_save = cost <= 27
        tip = "保存时会把当前点数购结果写入数据库。" if can_save else "点数超出 27，无法保存。"

    st.caption(tip)

    if st.button("保存角色到数据库", type="primary", use_container_width=True):
        if not player_name.strip():
            st.session_state.error = "角色名不能为空"
            return
        if not can_save:
            st.session_state.error = "点数购超出 27，无法保存"
            return
        try:
            _create_character(
                player_name=player_name.strip(),
                race=race,
                class_name=class_name,
                background=background,
                level=int(level),
                method="custom",
                scores=chosen_scores,
            )
            st.session_state.error = None
            st.rerun()
        except Exception as err:  # noqa: BLE001
            st.session_state.error = str(err)

    chars = st.session_state.characters
    if chars:
        with st.expander("已保存角色", expanded=False):
            for ch in chars:
                st.write(
                    f"- {ch.get('player_name', '')} | {ch.get('race', '')} {ch.get('class_name', '')} Lv{ch.get('level', 1)}"
                )


def _render_state_panel() -> None:
    st.subheader("游戏状态")
    game_state = st.session_state.game_state or {}
    chapter_info = st.session_state.chapter_info or {}
    gates_status = st.session_state.gates_status or {}

    if not game_state:
        st.info("尚未进入游戏。先在上方选择模块并启动。")
        return

    game_mode = (st.session_state.active_module or {}).get("game_mode", "")

    col1, col2, col3 = st.columns(3)
    col1.metric("章节", str(chapter_info.get("name") or game_state.get("world", {}).get("current_chapter", "-")))
    col2.metric("总回合", int(game_state.get("progress", {}).get("turn_count", 0)))
    col3.metric(
        "主 Gate",
        f"{int(gates_status.get('unlocked_required', 0))}/{int(gates_status.get('total_required', 0))}",
    )

    c1, c2, c3, c4 = st.columns(4)
    if c1.button("手动存档", use_container_width=True):
        try:
            _save_game()
            st.session_state.error = None
        except Exception as err:  # noqa: BLE001
            st.session_state.error = str(err)

    if c4.button("刷新状态 (/state)", use_container_width=True):
        try:
            _refresh_state()
            st.session_state.error = None
        except Exception as err:  # noqa: BLE001
            st.session_state.error = str(err)

    if game_mode == "lateral_thinking" and c2.button("推进章节", use_container_width=True):
        try:
            _advance_chapter()
            st.session_state.error = None
            st.rerun()
        except Exception as err:  # noqa: BLE001
            st.session_state.error = str(err)

    if game_mode == "rpg" and c2.button("开始新游戏 (/new)", use_container_width=True):
        try:
            _new_game_current()
            st.session_state.error = None
            st.rerun()
        except Exception as err:  # noqa: BLE001
            st.session_state.error = str(err)

    if game_mode == "rpg" and c3.button("刷新历史 (/history)", use_container_width=True):
        try:
            _refresh_history()
            st.session_state.error = None
        except Exception as err:  # noqa: BLE001
            st.session_state.error = str(err)

    if game_mode == "rpg" and c4.button("退出会话 (/quit)", use_container_width=True):
        _quit_session()
        st.session_state.error = None
        st.rerun()

    if gates_status:
        with st.expander("Gate 详情", expanded=True):
            for gate in gates_status.get("gates", []):
                mark = "[已解锁]" if gate.get("unlocked") else "[未解锁]"
                req = "主 Gate" if gate.get("required") else "支线 Gate"
                st.write(f"{mark} {gate.get('id', '')} ({req}) - {gate.get('semantic_target', '')}")

    if game_mode == "rpg":
        history = st.session_state.history
        with st.expander("最近历史 (/history)", expanded=False):
            if not history:
                st.caption("暂无记录，点击“刷新历史 (/history)”获取。")
            else:
                for idx, row in enumerate(history, start=1):
                    st.markdown(f"**[{idx}] 玩家**: {row.get('player_input', '')}")
                    st.caption(f"DM: {row.get('dm_response', '')[:180]}")
                    if idx < len(history):
                        st.divider()


def _render_chat_panel() -> None:
    st.subheader("对话")
    messages = st.session_state.messages

    for idx, msg in enumerate(messages):
        role = msg.get("role")
        prefix = "你" if role == "player" else ("系统" if role == "system" else "DM")
        with st.container(border=True):
            st.markdown(f"**{prefix}**")
            st.write(msg.get("content", ""))
            if msg.get("answer_code"):
                st.caption(f"Answer Code: {msg.get('answer_code')}")
            if msg.get("narration"):
                st.caption(f"旁白: {msg.get('narration')}")
            if msg.get("hint"):
                st.info(str(msg.get("hint")))
            if msg.get("gate_triggered"):
                st.success(f"触发 Gate: {msg.get('gate_triggered')}")
        if idx < len(messages) - 1:
            st.divider()

    question = st.chat_input("输入你的行动/问题...")
    if question is not None:
        try:
            _ask_question(question)
            st.session_state.error = None
            st.rerun()
        except Exception as err:  # noqa: BLE001
            st.session_state.error = str(err)

    with st.expander("命令帮助 (/help)", expanded=False):
        st.write("通用: /save, /state")
        st.write("RPG: /new, /history, /quit（已映射为按钮）")
        st.write("海龟汤: /advance（推进章节按钮）")


def main() -> None:
    st.set_page_config(page_title="AI DM Streamlit Frontend", page_icon="🎲", layout="wide")
    _init_state()

    st.title("AI Dungeon Master")
    st.caption("Streamlit 前端（统一 REST + WebSocket 接口）")

    top_l, top_r = st.columns([1, 2])
    top_l.selectbox("语言", options=["zh-Hans", "zh-Hant", "en-US"], key="ui_language")
    top_r.caption("语言会用于开始新游戏、加载存档、重开新局后的模型输出与章节文本。")

    if not st.session_state.modules:
        try:
            _refresh_modules()
        except Exception as err:  # noqa: BLE001
            st.session_state.error = str(err)
    if not st.session_state.character_meta.get("races"):
        try:
            _refresh_character_meta()
            _refresh_characters()
        except Exception as err:  # noqa: BLE001
            st.session_state.error = str(err)

    _render_sidebar()

    left, right = st.columns([1, 1])
    with left:
        _render_character_panel()
        st.divider()
        _render_module_panel()
        st.divider()
        _render_state_panel()
    with right:
        _render_chat_panel()


if __name__ == "__main__":
    main()