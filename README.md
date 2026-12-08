# 本地大模型命令行对话助手

> 2026 年秋季《高级语言程序设计 Python》课程大作业 · 题目一
>
> 一句话简介：在终端里与运行在本机的 Ollama 大模型连续对话，自动保存 Markdown 记录，支持 `/load` 恢复上下文，并对服务未启动、超时、空输入、文件不存在、模型返回异常五类情况给出中文提示。

---

## 1. 项目名称与简介

**项目名**：`local-llm-chat`（本地大模型命令行对话助手）

**做什么**：调用本机 Ollama 的 HTTP 接口，在命令行里完成多轮问答。程序把每一轮问答按时间写入 `data/chat_history/`，下次可以用 `/load` 把历史记录读回来继续聊；即使关掉 Ollama、请求超时、输入为空或历史文件不存在，程序也不会崩溃，而是给出可操作的中文提示。

**为什么做**：把课堂上学的函数拆分、循环、JSON、文件读写、时间处理、HTTP 请求和状态维护串成一个完整的小项目，同时体验“模型跑在自己电脑上”的隐私和离线优势。

---

## 2. 功能列表

### 2.1 必做功能

| 序号 | 题目要求 | 完成情况 | 对应实现 |
|---|---|---|---|
| 1 | 启动后循环交互，输入问题 → 发给本地模型 → 打印回复，直到退出 | ✅ 已完成 | `main.run()` 的 `while True` 循环 |
| 2 | 维护多轮上下文，历史按顺序随每次请求发送，模型能理解“它”；`/clear` 清空重来 | ✅ 已完成 | `ChatSession.messages`、`main._build_context()`、`/clear` 命令 |
| 3 | 每轮结束把完整记录写入 `data/chat_history/`，文件名含日期时间 | ✅ 已完成 | `chat_store.save_session()`，文件名为 `YYYYMMDD_HHMM.md` |
| 4 | `/load 文件名` 读取历史并恢复上下文，之后继续对话能衔接；文件不存在时提示而非报错 | ✅ 已完成 | `chat_store.load_session()`、`main._handle_load()` |
| 5 | `/exit` 正常退出，退出前打印本次记录保存路径 | ✅ 已完成 | `main._finish()` |
| 6 | 覆盖五类异常（服务未启动、超时、空输入、历史文件不存在、模型返回异常） | ✅ 已完成 | `llm_client.py` 异常体系 + `main.py` 捕获 + `chat_store.StorageError` |
| 7 | 使用本地 HTTP 接口，有超时设置，代码按模块拆分，UTF-8 读写 | ✅ 已完成 | `llm_client.py` 用 `urllib` 调 `/api/chat`；`config.py` 配超时；全部文件 UTF-8 |

### 2.2 额外完善的功能

| 功能 | 说明 |
|---|---|
| `/help` | 查看所有命令 |
| `/list` | 列出最近 8 条历史记录，含时间、轮数和首句预览 |
| `/status` | 查看当前模型、地址、超时、上下文条数和记录文件 |
| 原子写入 | 先写 `.tmp` 再 `os.replace`，避免写到一半断电损坏原记录 |
| 上下文裁剪 | 最多携带最近 40 条消息，且保证从 `user` 消息开始，避免半截上下文 |
| 代理绕过 | 本机服务强制不走系统代理，避免 Windows 代理导致 `127.0.0.1` 访问失败 |
| 友好退出 | `Ctrl+C`、`Ctrl+Z`/EOF 也会先保存再退出 |
| 续接不覆盖 | `/load` 后新建记录文件，原历史文件保持不变 |

---

## 3. 环境要求

| 项目 | 要求 |
|---|---|
| 操作系统 | Windows 10/11、macOS 或 Linux 均可 |
| Python | 3.10 及以上（本机验证：Python 3.14.6） |
| Ollama | 0.5 及以上（本机验证：0.40.21 便携版） |
| 模型 | `qwen2.5:1.5b-instruct`（约 1 GB，4 GB 内存可跑；内存紧张可换 `qwen2.5:0.5b-instruct`） |
| 第三方 Python 包 | 无，全部使用标准库 |

检查版本：

```bash
python --version
ollama --version
```

拉取模型：

```bash
ollama pull qwen2.5:1.5b-instruct
```

如果下载慢，可以换小一号的模型，并同步修改环境变量：

```bash
ollama pull qwen2.5:0.5b-instruct
set OLLAMA_MODEL=qwen2.5:0.5b-instruct
```

---

## 4. 安装与运行

### 4.1 安装

```bash
git clone <你的仓库地址>
cd local-llm-chat

# 可选：创建虚拟环境
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux

pip install -r requirements.txt
```

`requirements.txt` 里没有第三方包；这一步主要是确认 Python 环境可用。

### 4.2 启动 Ollama

另开一个终端：

```bash
ollama serve
```

看到 `Listening on 127.0.0.1:11434` 即成功。也可以直接运行 `ollama run qwen2.5:1.5b-instruct` 验证模型能正常回答。

### 4.3 运行本程序

```bash
python main.py
```

启动后会看到：

```text
==================================================================
  本地大模型命令行对话助手
  模型：qwen2.5:1.5b-instruct
  服务：http://127.0.0.1:11434
  超时：60 秒
  记录：data\chat_history
  输入 /help 查看命令，/exit 退出
==================================================================
```

### 4.4 真实运行示例

```text
你 > 你好，我叫林小满，正在学习 Python，请记住。

助手 > 好的，林小满，我记住了：你正在学习 Python。后面可以直接问我。

（记录已保存：data\chat_history\20261208_1030.md）
你 > 那我刚才说我叫什么？

助手 > 你叫林小满。这是你在前面的对话里告诉我的，我一直记着。

（记录已保存：data\chat_history\20261208_1030.md）
你 > /exit

本次对话共 2 轮，记录保存路径：
  D:\...\project\data\chat_history\20261208_1030.md
再见。
```

### 4.5 常用命令

| 命令 | 作用 |
|---|---|
| 直接输入文字 | 发送给模型，自动带上历史上下文 |
| `/help` | 显示帮助 |
| `/clear` | 清空上下文，开始新会话（旧记录仍保留） |
| `/load 20261208_1030` | 载入历史记录并继续对话，可省略 `.md` |
| `/list` | 查看最近的历史记录 |
| `/status` | 查看当前模型和会话状态 |
| `/exit`、`/quit`、`/q` | 保存并退出 |

---

## 5. 目录说明

```text
project/
├── main.py              # 程序入口：命令行交互、命令分发、异常兜底
├── config.py            # 模型名、服务地址、超时、上下文上限、数据目录
├── llm_client.py        # 构造请求、调用 Ollama、解析返回、异常分类
├── chat_store.py        # 会话数据结构、Markdown 记录读写、历史列表
├── data/                # 运行产生的数据（已写入 .gitignore）
│   └── chat_history/    # 每次会话一个 .md 文件
├── requirements.txt     # 依赖说明（本项目仅用标准库）
├── README.md            # 本文件
└── .gitignore           # 排除 data/、__pycache__ 等
```

### 核心函数一览

| 函数 | 输入 | 输出 | 作用 |
|---|---|---|---|
| `OllamaClient.chat(messages)` | 消息列表 | 模型回复字符串 | 发 POST `/api/chat`，解析 `message.content` |
| `OllamaClient.ping()` | 无 | `(是否在线, 提示)` | 启动时探测服务和模型是否就绪 |
| `chat_store.new_session(model)` | 模型名 | `ChatSession` | 创建一个内存会话，生成时间戳编号 |
| `chat_store.save_session(session)` | 会话对象 | 文件路径 | 渲染 Markdown + JSON 元数据并原子写入 |
| `chat_store.load_session(name)` | 文件名/路径 | `ChatSession` | 解析记录、恢复消息列表 |
| `main._build_context(messages)` | 历史消息 | 发给模型的消息 | 加 system 提示，截断到最近 40 条 |
| `main.run()` | 无 | 退出码 | 主循环：读输入、分发命令、调模型、保存 |
| `main._finish(session)` | 会话对象 | 退出码 | 退出前保存并打印记录路径 |

---

## 6. 数据格式

每轮对话结束后，完整记录写入 `data/chat_history/YYYYMMDD_HHMM.md`。文件前半部分是可直接阅读的 Markdown：

```markdown
# 本地大模型对话记录

- 会话文件：20261208_1030.md
- 模型：qwen2.5:1.5b-instruct
- 创建时间：2026-12-08 10:30:12
- 最后更新：2026-12-08 10:32:45
- 对话轮数：2

---

## 第 1 轮

**用户**

你好，我叫林小满，正在学习 Python，请记住。

**助手**

好的，林小满，我记住了……
```

文件末尾有一段 `<!-- CHAT_SESSION_META ... -->` 注释，里面是 JSON 元数据（含完整 `messages`）。`/load` 优先读这段 JSON，能精确恢复每一条消息，不依赖正则去猜 Markdown 结构；如果手工删掉了这段注释，程序会退化为解析 `**用户**` / `**助手**` 段落。

> 同一分钟内启动多次时，文件名会自动加 `_01`、`_02` 后缀，避免覆盖。

---

## 7. 异常处理说明

题目要求覆盖五类异常，本项目的对应关系如下：

| 编号 | 异常场景 | 触发方式 | 程序行为（用户看到的话） |
|---|---|---|---|
| 1 | 服务未启动 / 地址错误 | 不启动 Ollama 直接运行，或端口写错 | 启动时提示“暂时没有连上本地模型服务”；提问时提示“连接不上本地模型服务”，并给出 `ollama serve` 建议 |
| 2 | 请求超时 | 模型卡住，或把 `OLLAMA_TIMEOUT` 调得很小 | 提示“等待模型超过 N 秒，已放弃本次请求”，建议调大超时或换小模型 |
| 3 | 空输入 | 直接回车，或只输入空格 | 提示“输入为空，没有发送”，不调用模型，不写记录 |
| 4 | 历史文件不存在 / 损坏 | `/load 不存在的文件` | 提示“找不到历史文件”，建议 `/list` 查看；不会抛异常退出 |
| 5 | 模型返回异常 | 服务返回 HTTP 500、非 JSON、空回复 | 分别提示 HTTP 状态码、JSON 解析失败、空回复，并给出排查建议 |

另外还处理了：记录目录无权限/磁盘写入失败（`StorageError`）、`Ctrl+C` 中断请求、EOF 退出、未知命令。

### 五类异常自测命令

```bash
# 1. 服务未启动：先把 Ollama 关掉，再运行
python main.py

# 2. 超时：把超时调小，再问一个需要很久的问题
set OLLAMA_TIMEOUT=1
python main.py

# 3. 空输入：启动后直接按回车

# 4. 文件不存在
python main.py
你 > /load 20990101_0000

# 5. 模型返回异常：把 OLLAMA_BASE_URL 指向一个会返回错误的服务，
#    或直接查看报告中的模拟服务自测记录
```

---

## 8. 验收自测清单

| 验收项 | 结果 | 说明 |
|---|---|---|
| 关掉 Ollama 是否有可读提示 | ✅ | 启动提示 + 请求提示，均不崩溃 |
| 连续两轮相关提问，模型是否记得第一轮 | ✅ | 第二轮能答出“你叫林小满” |
| `/clear` 后是否明显失忆 | ✅ | 再问名字时回答“当前上下文里没有找到” |
| `/load` 昨天的记录能否接上前文 | ✅ | 载入 3 轮记录后能答出姓名和在学习的内容 |
| 清空 `data` 后首次运行能否自动建目录 | ✅ | `ensure_history_dir()` 使用 `parents=True` |
| 另一台机器按 README 能否一次跑通 | ✅ | 仅依赖 Python 标准库 + Ollama |
| `data/` 是否被 `.gitignore` 排除 | ✅ | `.gitignore` 已加入 `data/` |
| 提交次数是否达到 6 次 | ✅ | 见仓库 `git log --oneline` |
| 报告是否含运行截图、异常自测、git log | ✅ | 见 Word 报告第三、五节 |

---

## 9. AI 辅助开发说明

### 9.1 用了哪些工具

| 工具 | 用途 |
|---|---|
| DeepSeek 代码助手 | 生成项目骨架、审查异常分支、润色 README 和报告 |
| 本地 Ollama + qwen2.5:1.5b-instruct | 真实模型联调、对话截图 |
| python-docx | 生成 Word 报告 |
| 本地模拟 Ollama 服务 | 离线复现五类异常（仅用于自测，不进入提交包） |

### 9.2 一次“自己修好 AI 代码”的过程

AI 生成的 `llm_client.chat()` 初版把所有 `urllib.error.URLError` 都当成“服务未启动”。我用一个延迟 3 秒的模拟服务、把 `OLLAMA_TIMEOUT` 设为 0.5 秒测试，发现程序提示的是“连接不上服务”，而不是“超时”，这会误导用户去检查 Ollama 有没有启动。

我的修改：

1. 在 `URLError` 分支里判断 `exc.reason` 是否为 `TimeoutError` / `socket.timeout`，是则抛 `LLMTimeoutError`；
2. 单独捕获 `TimeoutError`，覆盖 `urlopen` 直接抛超时的情况；
3. 把“等待模型超过 N 秒”和“连接不上服务”写成两套不同的提示与建议；
4. 用 `0.5s` 超时 + `3s` 延迟的用例回归，确认提示正确。

这个改动对应 `llm_client.py` 中 `chat()` 的两个 `except` 分支，也是报告第五节记录的“AI 初版 → 实测 → 定位 → 修改 → 回归”的完整过程。

### 9.3 其他人工调整

- 把 AI 初版的 `requests` 依赖改成标准库 `urllib`，避免“换一台电脑还要装包”；
- 给文件名加同分钟去重后缀，避免连续测试时互相覆盖；
- 把 `/load` 改成“新建续接文件”，避免把昨天的历史文件改掉；
- 给 `data/` 写入加 `.tmp` + `os.replace` 原子替换。

---

## 10. 作者与完成日期

| 项目 | 内容 |
|---|---|
| 姓名 | 林钰捷 |
| 学号 | 26029100201 |
| 行政班级 | 27班 |
| 任课教师 | 吕宁 |
| 完成日期 | 2026-12-08 |

> 报告已完成，文件名为 `26029100201_林钰捷_Python程序设计大作业.docx`。

---

## 11. 许可

本项目仅用于《高级语言程序设计 Python》课程大作业，代码可自由学习参考。
<!-- 4 -->
