"""对话记录的保存、读取与索引。

文件放在 data/chat_history/ 下，文件名由 datetime 生成：
    20261208_1030.md

内容分两部分：
1. 人可以直接阅读的 Markdown 对话正文；
2. 文件末尾一段 HTML 注释中的 JSON（程序恢复上下文用）。
   JSON 里的 "--> " 会被转义，避免聊天内容中的符号提前结束注释。

这样既满足“记录是 .md、能直接看”的要求，也能让 /load 精确恢复
每一条 user / assistant 消息，而不是靠正则去猜 Markdown 结构。
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import config

META_START = "<!-- CHAT_SESSION_META"
META_END = "-->"
META_VERSION = 1


class StorageError(Exception):
    """记录读写失败，message 可直接展示给用户。"""

    def __init__(self, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint

    def __str__(self) -> str:
        return self.message


class HistoryNotFound(StorageError):
    """指定的历史文件不存在。"""


@dataclass
class ChatSession:
    """一次会话的内存状态。

    字段：
        session_id:     会话编号，默认与文件名主干相同；
        created_at:     创建时间字符串；
        model:          使用的模型名；
        messages:       [{"role": "user|assistant", "content": "..."}]；
        updated_at:     最后一次保存时间；
        continued_from: 由 /load 续接时，记录原文件名；
        file_path:      已经保存到的文件路径（未保存为 None）。
    """

    session_id: str
    created_at: str
    model: str
    messages: list[dict[str, str]] = field(default_factory=list)
    updated_at: str = ""
    continued_from: str = ""
    file_path: Path | None = None

    @property
    def rounds(self) -> int:
        """已完成的问答轮数（按 user 消息计数）。"""
        return sum(1 for item in self.messages if item.get("role") == "user")

    @property
    def title(self) -> str:
        """取第一条用户消息作为列表预览。"""
        for item in self.messages:
            if item.get("role") == "user":
                text = " ".join(str(item.get("content", "")).split())
                return text[:40] + ("…" if len(text) > 40 else "")
        return "（空会话）"


def _now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def ensure_history_dir() -> Path:
    """确保 data/chat_history/ 存在，返回目录路径。

    清空整个 data 目录后首次运行也能自动创建，满足验收要求。
    """
    try:
        config.HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise StorageError(
            f"无法创建记录目录：{config.HISTORY_DIR}",
            hint=f"请检查目录权限。系统错误：{exc}",
        ) from exc
    return config.HISTORY_DIR


def new_session(model: str, continued_from: str = "") -> ChatSession:
    """创建一份新的内存会话。

    参数：
        model:          当前模型名；
        continued_from: /load 续接时的原文件名，普通新会话为空。

    返回：
        ChatSession 实例，此时还没有写文件。
    """
    now = datetime.now()
    return ChatSession(
        session_id=now.strftime("%Y%m%d_%H%M"),
        created_at=now.strftime("%Y-%m-%d %H:%M:%S"),
        model=model,
        continued_from=continued_from,
    )


def _unique_stem(base: str) -> str:
    """同一分钟内多次启动时，给文件名加 _01、_02 后缀，避免覆盖。"""
    candidate = base
    index = 1
    while (config.HISTORY_DIR / f"{candidate}.md").exists():
        candidate = f"{base}_{index:02d}"
        index += 1
    return candidate


def _render_markdown(session: ChatSession) -> str:
    """把会话渲染成 Markdown 文本（含末尾的 JSON 元数据）。"""
    lines: list[str] = [
        "# 本地大模型对话记录",
        "",
        f"- 会话文件：{session.session_id}.md",
        f"- 模型：{session.model}",
        f"- 创建时间：{session.created_at}",
        f"- 最后更新：{session.updated_at or _now_text()}",
        f"- 对话轮数：{session.rounds}",
    ]
    if session.continued_from:
        lines.append(f"- 续接自：{session.continued_from}")
    lines += ["", "---", ""]

    round_no = 0
    for item in session.messages:
        role = item.get("role")
        content = str(item.get("content", ""))
        if role == "user":
            round_no += 1
            lines += [f"## 第 {round_no} 轮", "", "**用户**", "", content, ""]
        elif role == "assistant":
            lines += ["**助手**", "", content, "", "---", ""]

    meta: dict[str, Any] = {
        "version": META_VERSION,
        "session_id": session.session_id,
        "model": session.model,
        "created_at": session.created_at,
        "updated_at": session.updated_at,
        "continued_from": session.continued_from,
        "messages": session.messages,
    }
    meta_text = json.dumps(meta, ensure_ascii=False, indent=2)
    # JSON 字符串里的 --> 可能被误认为 HTML 注释结束，转义成 \u003e
    meta_text = meta_text.replace("-->", "--\\u003e")
    lines += [
        META_START,
        meta_text,
        META_END,
        "",
    ]
    return "\n".join(lines)


def save_session(session: ChatSession) -> Path:
    """把完整会话写入 data/chat_history/，返回文件绝对路径。

    每轮对话结束后调用一次；如果文件已存在则整体覆盖（先写临时文件
    再 os.replace，避免写到一半断电导致原记录损坏）。
    """
    if not session.messages:
        raise StorageError("当前没有对话内容，不需要保存。")

    ensure_history_dir()
    session.updated_at = _now_text()

    if session.file_path is None:
        stem = _unique_stem(session.session_id)
        session.session_id = stem
        session.file_path = config.HISTORY_DIR / f"{stem}.md"

    text = _render_markdown(session)
    temp_path = session.file_path.with_name(session.file_path.name + ".tmp")
    try:
        temp_path.write_text(text, encoding="utf-8", newline="\n")
        os.replace(temp_path, session.file_path)
    except OSError as exc:
        # 清理可能残留的临时文件，避免下次误判
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise StorageError(
            f"记录写入失败：{session.file_path}",
            hint=f"请检查磁盘空间和文件权限。系统错误：{exc}",
        ) from exc
    return session.file_path


def _resolve_path(name: str) -> Path:
    """把用户输入的“文件名”解析为真实路径。

    支持：
        /load 20261208_1030
        /load 20261208_1030.md
        /load data/chat_history/20261208_1030.md
        /load C:\\...\\20261208_1030.md
    """
    raw = name.strip().strip('"').strip("'")
    if not raw:
        raise HistoryNotFound("没有提供文件名。", hint="用法：/load 20261208_1030")

    given = Path(raw)
    candidates: list[Path] = []
    if given.is_absolute():
        candidates.append(given)
    else:
        candidates.append(Path.cwd() / given)
        candidates.append(config.HISTORY_DIR / given)
    if given.suffix.lower() != ".md":
        candidates.extend(item.with_suffix(".md") for item in list(candidates))

    for candidate in candidates:
        if candidate.is_file():
            return candidate

    raise HistoryNotFound(
        f"找不到历史文件：{raw}",
        hint=f"请确认文件在 {config.HISTORY_DIR} 下，或输入 /list 查看可用记录。",
    )


def _extract_meta(text: str) -> dict[str, Any] | None:
    """从文件末尾的 HTML 注释中提取 JSON；没有则返回 None。"""
    start = text.rfind(META_START)
    if start < 0:
        return None
    start += len(META_START)
    end = text.find(META_END, start)
    if end < 0:
        return None
    raw = text[start:end].strip()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _parse_markdown_fallback(text: str) -> list[dict[str, str]]:
    """兼容手工编写、没有 JSON 元数据的 Markdown 记录。

    只识别本程序生成的 “**用户** / **助手**” 结构；解析失败返回空列表。
    """
    messages: list[dict[str, str]] = []
    current_role = ""
    buffer: list[str] = []

    def flush() -> None:
        nonlocal buffer
        if current_role and buffer:
            content = "\n".join(buffer).strip()
            if content:
                messages.append({"role": current_role, "content": content})
        buffer = []

    for line in text.splitlines():
        stripped = line.strip()
        if stripped in {"**用户**", "### 用户", "用户："}:
            flush()
            current_role = "user"
            continue
        if stripped in {"**助手**", "### 助手", "助手："}:
            flush()
            current_role = "assistant"
            continue
        if stripped.startswith("## 第 ") or stripped == META_START:
            flush()
            current_role = ""
            break
        if current_role:
            buffer.append(line)
    flush()
    return messages


def load_session(name: str) -> ChatSession:
    """读取历史文件并恢复成 ChatSession。

    参数：
        name: 文件名或路径（可省略 .md）。

    返回：
        带 messages 与 file_path 的 ChatSession，可直接继续对话。

    异常：
        HistoryNotFound: 文件不存在；
        StorageError:    文件读取失败或内容损坏。
    """
    path = _resolve_path(name)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise StorageError(f"读取历史文件失败：{path}", hint=str(exc)) from exc
    except UnicodeDecodeError as exc:
        raise StorageError(f"历史文件不是 UTF-8 编码：{path}", hint=str(exc)) from exc

    if not text.strip():
        raise StorageError(f"历史文件是空的：{path.name}")

    meta = _extract_meta(text)
    if meta:
        raw_messages = meta.get("messages")
        messages: list[dict[str, str]] = []
        if isinstance(raw_messages, list):
            for item in raw_messages:
                if not isinstance(item, dict):
                    continue
                role = item.get("role")
                content = item.get("content")
                if role in {"user", "assistant"} and isinstance(content, str) and content.strip():
                    messages.append({"role": role, "content": content})
        if not messages:
            raise StorageError(f"历史文件里没有可恢复的对话：{path.name}")
        return ChatSession(
            session_id=str(meta.get("session_id") or path.stem),
            created_at=str(meta.get("created_at") or ""),
            model=str(meta.get("model") or config.MODEL),
            messages=messages,
            updated_at=str(meta.get("updated_at") or ""),
            continued_from=str(meta.get("continued_from") or ""),
            file_path=path,
        )

    # 没有元数据：尝试解析 Markdown 正文
    messages = _parse_markdown_fallback(text)
    if not messages:
        raise StorageError(
            f"无法解析历史文件：{path.name}",
            hint="文件可能不是本程序生成的，或内容已被破坏。",
        )
    return ChatSession(
        session_id=path.stem,
        created_at=datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        model=config.MODEL,
        messages=messages,
        file_path=path,
    )


def list_sessions(limit: int = 8) -> list[dict[str, Any]]:
    """列出最近的历史记录，供 /list 使用。

    返回：
        [{"file": 文件名, "updated_at": ..., "rounds": ..., "title": ...}]
    """
    ensure_history_dir()
    files = sorted(
        config.HISTORY_DIR.glob("*.md"),
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    )[:limit]

    rows: list[dict[str, Any]] = []
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        meta = _extract_meta(text)
        title = ""
        rounds = 0
        updated_at = datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
        if meta and isinstance(meta.get("messages"), list):
            for item in meta["messages"]:
                if isinstance(item, dict) and item.get("role") == "user":
                    rounds += 1
                    if not title:
                        title = " ".join(str(item.get("content", "")).split())
            updated_at = str(meta.get("updated_at") or updated_at)
        if not title:
            title = "（无预览）"
        rows.append(
            {
                "file": path.name,
                "updated_at": updated_at,
                "rounds": rounds,
                "title": title[:36] + ("…" if len(title) > 36 else ""),
            }
        )
    return rows
