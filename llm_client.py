"""本地 Ollama HTTP 客户端。

设计目标：
1. 只依赖 Python 标准库（urllib），换一台电脑也不用额外装包；
2. 把底层异常翻译成用户看得懂的中文提示；
3. 区分“服务没开”“超时”“HTTP 错误”“返回格式异常”四类模型侧故障，
   方便 main.py 分别处理，也方便验收时逐项测试。

Ollama 原生接口：
    POST /api/chat
    {"model": "...", "messages": [...], "stream": false, "options": {"temperature": 0.7}}
返回：
    {"message": {"role": "assistant", "content": "..."}, "done": true}
"""

from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request
from typing import Mapping, Sequence

import config


class LLMError(Exception):
    """所有模型调用异常的基类。

    参数：
        message: 直接展示给用户的中文说明；
        hint:    可选的排查建议，main.py 会单独打印。
    """

    def __init__(self, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint

    def __str__(self) -> str:  # 让 print(exc) 直接得到中文说明
        return self.message


class LLMConnectionError(LLMError):
    """服务未启动、地址写错、网络不通。"""


class LLMTimeoutError(LLMError):
    """请求超过配置的 REQUEST_TIMEOUT。"""


class LLMHTTPError(LLMError):
    """服务返回了非 200 的 HTTP 状态码。"""


class LLMResponseError(LLMError):
    """返回内容不是合法 JSON，或缺少回复字段。"""


def _short(text: str, limit: int = 200) -> str:
    """把服务端返回的长文本截断，避免刷屏。"""
    text = " ".join(text.split())
    return text[:limit] + ("…" if len(text) > limit else "")


def _http_error_detail(exc: urllib.error.HTTPError) -> str:
    """从 HTTP 错误响应里尽量提取 Ollama 的 error 字段。"""
    try:
        raw = exc.read().decode("utf-8", errors="replace")
    except Exception:  # 读取失败不影响主流程
        return ""
    try:
        data = json.loads(raw)
        if isinstance(data, dict) and data.get("error"):
            return _short(str(data["error"]))
    except json.JSONDecodeError:
        pass
    return _short(raw)


class OllamaClient:
    """封装与 Ollama 的一次问答请求。

    参数：
        base_url: 服务根地址，如 http://127.0.0.1:11434；
        model:    模型名，如 qwen2.5:1.5b-instruct；
        timeout:  单次请求超时时间（秒）。
    """

    def __init__(
        self,
        base_url: str = config.BASE_URL,
        model: str = config.MODEL,
        timeout: float = config.REQUEST_TIMEOUT,
        temperature: float = config.TEMPERATURE,
        ping_timeout: float = config.PING_TIMEOUT,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.temperature = temperature
        self.ping_timeout = ping_timeout
        # 本机服务不应走系统代理（Windows 上系统代理经常导致 127.0.0.1 访问失败）
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    # ------------------------------------------------------------------
    # 服务探测
    # ------------------------------------------------------------------
    def ping(self) -> tuple[bool, str]:
        """探测服务是否在线，并顺便检查模型是否已拉取。

        返回：
            (True, "")                服务与模型都正常；
            (True, "提示文字")        服务在线，但模型可能没拉取；
            (False, "提示文字")       服务不可用，附带排查建议。
        """
        url = f"{self.base_url}/api/tags"
        try:
            with self._opener.open(url, timeout=self.ping_timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            return False, f"服务返回 HTTP {exc.code}，请确认地址是否正确：{self.base_url}"
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            return False, (
                f"连接不上本地模型服务（{self.base_url}）：{exc}。\n"
                "  请先启动 Ollama（命令行执行 ollama serve），再重新运行本程序。"
            )

        try:
            data = json.loads(raw)
            names = [str(item.get("name", "")) for item in data.get("models", [])]
        except (json.JSONDecodeError, AttributeError, TypeError):
            # 服务能连通，但 /api/tags 返回格式不认识：不阻塞对话
            return True, ""

        if names and not any(
            name == self.model or name.startswith(self.model + ":") for name in names
        ):
            return True, (
                f"服务在线，但没有找到模型 {self.model}。\n"
                f"  请执行：ollama pull {self.model}"
            )
        return True, ""

    # ------------------------------------------------------------------
    # 对话
    # ------------------------------------------------------------------
    def chat(
        self,
        messages: Sequence[Mapping[str, str]],
        temperature: float | None = None,
    ) -> str:
        """发送一次多轮对话请求。

        参数：
            messages:    [{"role": "system|user|assistant", "content": "..."}]；
            temperature: 可选，覆盖默认生成温度。

        返回：
            模型回复的纯文本（已去掉首尾空白）。

        异常：
            LLMConnectionError / LLMTimeoutError / LLMHTTPError / LLMResponseError
        """
        payload = {
            "model": self.model,
            "messages": list(messages),
            "stream": False,
            "options": {"temperature": self.temperature if temperature is None else temperature},
        }
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=body,
            method="POST",
            headers={"Content-Type": "application/json; charset=utf-8"},
        )

        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = _http_error_detail(exc)
            message = f"模型服务返回 HTTP {exc.code}。"
            if detail:
                message += f"服务端说明：{detail}"
            raise LLMHTTPError(
                message,
                hint="请检查模型名是否写对（ollama list），或查看 Ollama 窗口中的报错。",
            ) from exc
        except urllib.error.URLError as exc:
            reason = exc.reason
            if isinstance(reason, (TimeoutError, socket.timeout)):
                raise LLMTimeoutError(
                    f"等待模型超过 {self.timeout:g} 秒，已放弃本次请求。",
                    hint="可以调大 config.py 的 REQUEST_TIMEOUT，或换更小的模型。",
                ) from exc
            raise LLMConnectionError(
                f"连接不上本地模型服务（{self.base_url}）。",
                hint="请确认 Ollama 已启动（ollama serve），并检查地址和端口。",
            ) from exc
        except (TimeoutError, socket.timeout) as exc:
            raise LLMTimeoutError(
                f"等待模型超过 {self.timeout:g} 秒，已放弃本次请求。",
                hint="可以调大 config.py 的 REQUEST_TIMEOUT，或换更小的模型。",
            ) from exc
        except (ConnectionError, OSError) as exc:
            raise LLMConnectionError(
                f"与模型服务的连接中断：{exc}",
                hint="请确认 Ollama 仍在运行，然后重试。",
            ) from exc

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise LLMResponseError(
                "模型返回的内容不是合法 JSON，无法解析。",
                hint=f"原始内容：{_short(raw)}",
            ) from exc

        if not isinstance(data, dict):
            raise LLMResponseError("模型返回的 JSON 结构不符合预期。")

        if data.get("error"):
            raise LLMResponseError(
                f"模型服务返回错误：{_short(str(data['error']))}",
                hint="请检查模型是否已正确加载。",
            )

        # 兼容 /api/chat 的 message.content 和 /api/generate 的 response 字段
        message = data.get("message")
        content = ""
        if isinstance(message, dict):
            content = message.get("content", "")
        if not content and isinstance(data.get("response"), str):
            content = data["response"]

        if not isinstance(content, str) or not content.strip():
            raise LLMResponseError(
                "模型返回了空回复。",
                hint="可以换一个模型，或把问题描述得更具体一些。",
            )
        return content.strip()

    def describe(self) -> str:
        """返回一行配置摘要，供启动横幅和 /status 使用。"""
        return f"{self.model} @ {self.base_url}（超时 {self.timeout:g}s）"
