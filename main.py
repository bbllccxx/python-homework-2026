#!/usr/bin/env python3
"""本地大模型命令行对话助手 —— 程序入口。

职责：
1. 打印启动信息，维护“输入 → 请求模型 → 打印回复”的循环；
2. 解析 /clear、/load、/list、/status、/exit 等命令；
3. 把每一轮完整对话交给 chat_store 保存；
4. 把模型侧异常翻译成用户看得懂的提示，保证程序不崩溃。

运行：
    python main.py
"""

from __future__ import annotations

import os
import sys
import traceback

import chat_store
import config
from llm_client import LLMError, OllamaClient

LINE = "=" * 66
THIN = "-" * 66

HELP_TEXT = """可用命令：
  /help            显示本帮助
  /clear           清空上下文，开始一段新会话
  /load <文件名>   载入历史记录并继续对话（可省略 .md）
  /list            查看最近的历史记录
  /status          查看当前模型与会话状态
  /exit            保存并退出（也可用 /quit、/q）
直接输入问题即可与模型对话；直接回车不会发送空消息。"""


def _setup_console() -> None:
    """Windows 控制台遇到无法编码的字符时用 ? 代替，避免打印回复时崩溃。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass


def _show_path(path) -> str:
    """优先显示相对项目根目录的短路径。"""
    try:
        return str(path.relative_to(config.PROJECT_ROOT))
    except ValueError:
        return str(path)


def _banner(client: OllamaClient) -> None:
    print(LINE)
    print("  本地大模型命令行对话助手")
    print(f"  模型：{client.model}")
    print(f"  服务：{client.base_url}")
    print(f"  超时：{client.timeout:g} 秒")
    print(f"  记录：{_show_path(config.HISTORY_DIR)}")
    print("  输入 /help 查看命令，/exit 退出")
    print(LINE)


def _build_context(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    """拼出发给模型的消息列表：system + 最近若干条历史。

    截断时保证第一条是 user，避免上下文从 assistant 的半句话开始。
    """
    trimmed = messages[-config.MAX_CONTEXT_MESSAGES :]
    while trimmed and trimmed[0].get("role") != "user":
        trimmed.pop(0)
    return [{"role": "system", "content": config.SYSTEM_PROMPT}] + trimmed


def _save_and_report(session: chat_store.ChatSession) -> None:
    """保存当前会话；失败时只提示，不影响继续聊天。"""
    try:
        path = chat_store.save_session(session)
    except chat_store.StorageError as exc:
        print(f"[警告] 回复已生成，但记录保存失败：{exc}")
        if exc.hint:
            print(f"        {exc.hint}")
        return
    print(f"（记录已保存：{_show_path(path)}）")


def _finish(session: chat_store.ChatSession) -> int:
    """退出前保存并打印本次记录路径，返回进程退出码。"""
    print()
    if not session.messages:
        print("本次没有产生对话记录，程序退出。")
        return 0
    try:
        path = chat_store.save_session(session)
    except chat_store.StorageError as exc:
        print(f"[错误] 退出前保存记录失败：{exc}")
        if exc.hint:
            print(f"        {exc.hint}")
        return 1
    print(f"本次对话共 {session.rounds} 轮，记录保存路径：")
    print(f"  {path}")
    print("再见。")
    return 0


def _handle_load(client: OllamaClient, argument: str) -> chat_store.ChatSession | None:
    """处理 /load：读取文件 → 新建续接会话 → 恢复消息。"""
    if not argument.strip():
        print("用法：/load 20261208_1030（可省略 .md；输入 /list 查看文件）")
        return None
    try:
        loaded = chat_store.load_session(argument)
    except chat_store.StorageError as exc:
        print(f"[提示] {exc}")
        if exc.hint:
            print(f"        {exc.hint}")
        return None

    session = chat_store.new_session(client.model, continued_from=loaded.session_id)
    session.messages = list(loaded.messages)
    print(
        f"已载入 {loaded.file_path.name}，共 {session.rounds} 轮对话，"
        "上下文已恢复，可以接着聊。"
    )
    print("（之后的对话会保存到一个新的记录文件，原文件保持不变。）")
    return session


def _handle_list() -> None:
    """处理 /list：打印最近的历史记录。"""
    try:
        rows = chat_store.list_sessions(limit=8)
    except chat_store.StorageError as exc:
        print(f"[提示] {exc}")
        return
    if not rows:
        print("还没有历史记录。先聊一轮，程序会自动保存。")
        return
    print("最近的历史记录：")
    for index, row in enumerate(rows, start=1):
        print(
            f"  {index}. {row['file']}  {row['updated_at']}  "
            f"{row['rounds']} 轮  {row['title']}"
        )
    print("用 /load 文件名 载入，例如：/load " + rows[0]["file"])


def _handle_status(client: OllamaClient, session: chat_store.ChatSession) -> None:
    """处理 /status：显示当前配置和会话状态。"""
    print(f"模型：{client.model}")
    print(f"服务：{client.base_url}")
    print(f"超时：{client.timeout:g} 秒")
    print(f"上下文：{len(session.messages)} 条消息 / {session.rounds} 轮")
    print(f"记录文件：{_show_path(session.file_path) if session.file_path else '尚未保存'}")
    if session.continued_from:
        print(f"续接自：{session.continued_from}")


def run() -> int:
    """主循环：读输入 → 判断命令 → 请求模型 → 保存 → 继续。"""
    _setup_console()
    client = OllamaClient()
    session = chat_store.new_session(client.model)
    _banner(client)

    online, note = client.ping()
    if not online:
        print("[提示] 暂时没有连上本地模型服务，仍可输入问题；")
        print(f"        {note}")
        print("        启动服务后无需重启本程序，直接继续提问即可。")
    elif note:
        print(f"[提示] {note}")
    print()

    while True:
        try:
            raw = input("你 > ")
            if not sys.stdin.isatty():
                # 从管道/文件读取时终端不会回显输入，补一行方便日志和截图阅读
                print(raw)
        except (EOFError, KeyboardInterrupt):
            print()
            return _finish(session)

        text = raw.strip()
        if not text:
            print("（输入为空，没有发送。请输入问题，或输入 /help 查看命令。）")
            continue

        # ---------------- 命令分发 ----------------
        if text.startswith("/"):
            command, _, argument = text.partition(" ")
            command = command.lower()
            if command in {"/exit", "/quit", "/q"}:
                return _finish(session)
            if command == "/help":
                print(HELP_TEXT)
                continue
            if command == "/clear":
                session = chat_store.new_session(client.model)
                print("上下文已清空，之后的提问不会带上之前的对话。")
                print("（旧记录仍保留在 data/chat_history/ 中，可用 /list 查看。）")
                continue
            if command == "/load":
                loaded_session = _handle_load(client, argument)
                if loaded_session is not None:
                    session = loaded_session
                continue
            if command == "/list":
                _handle_list()
                continue
            if command == "/status":
                _handle_status(client, session)
                continue
            print(f"未知命令：{command}。输入 /help 查看可用命令。")
            continue

        # ---------------- 正常问答 ----------------
        session.messages.append({"role": "user", "content": text})
        try:
            reply = client.chat(_build_context(session.messages))
        except LLMError as exc:
            # 失败的一轮不进入上下文，用户可以直接重试
            session.messages.pop()
            print(f"\n[错误] {exc}")
            if exc.hint:
                print(f"[建议] {exc.hint}")
            continue
        except KeyboardInterrupt:
            session.messages.pop()
            print("\n[提示] 已取消本次请求。")
            continue

        session.messages.append({"role": "assistant", "content": reply})
        print(f"\n助手 > {reply}\n")
        _save_and_report(session)


def main() -> int:
    """带兜底异常处理的入口。"""
    try:
        return run()
    except Exception as exc:  # 兜底，保证不会直接抛出一大段 traceback
        print(f"\n[错误] 程序遇到未预期的问题：{exc}")
        if os.getenv("CHAT_DEBUG"):
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
