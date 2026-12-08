"""全局配置：模型、服务地址、超时和会话数据目录。

所有配置都可以通过环境变量覆盖，方便在不同电脑上运行，例如：
    set OLLAMA_MODEL=qwen2.5:0.5b-instruct
    set OLLAMA_TIMEOUT=120
"""

from __future__ import annotations

import os
from pathlib import Path

# 项目根目录（本文件所在目录），保证从任何工作目录启动都能找到 data/
PROJECT_ROOT = Path(__file__).resolve().parent

# ---------------- Ollama 服务 ----------------
# 默认使用 Ollama 本机原生接口地址
BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
# 题目建议使用 qwen2.5:1.5b-instruct，显存/内存不足时可换 0.5b
MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b-instruct")
# 一次请求允许等待的最长时间（秒）
REQUEST_TIMEOUT = float(os.getenv("OLLAMA_TIMEOUT", "60"))
# 启动时探测服务是否在线的超时（秒），要短，避免服务没开时卡住
PING_TIMEOUT = float(os.getenv("OLLAMA_PING_TIMEOUT", "2"))
# 生成温度：0 更稳定，1 更发散
TEMPERATURE = float(os.getenv("OLLAMA_TEMPERATURE", "0.7"))

# ---------------- 对话参数 ----------------
SYSTEM_PROMPT = (
    "你是一个运行在用户本机的 AI 助手。请用简体中文回答，做到准确、简洁、有条理。"
    "如果用户的问题依赖前面的对话，请结合上下文理解代词和省略的信息；"
    "不知道的内容要直接说明，不要编造。"
)

# 单次请求最多携带的历史消息条数（user + assistant 合计）。
# 太长的上下文会拖慢小模型，这里做一个上限；超出时从最旧的消息开始丢弃。
MAX_CONTEXT_MESSAGES = int(os.getenv("CHAT_MAX_CONTEXT", "40"))

# ---------------- 数据目录 ----------------
DATA_DIR = Path(os.getenv("CHAT_DATA_DIR") or (PROJECT_ROOT / "data"))
HISTORY_DIR = DATA_DIR / "chat_history"
