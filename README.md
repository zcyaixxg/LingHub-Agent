# SmartCS · Python 多智能体客服 Demo

一个面向客服场景的个人实践项目，基于 Python、LangGraph 和 FastAPI，演示从用户提问到意图路由、知识检索或工单处理，再到合规检查和最终回复的完整流程。

项目在已有开源实现基础上完成 Python 单语言整理、演示链路修复、离线运行适配和文档完善，适合用于个人作品展示、课程答辩与技术交流。原始 MIT 许可保留在 [LICENSE](LICENSE)。

## 项目目标

把“模型回答问题”扩展成一个职责清晰、可调试的客服处理流程：咨询类问题检索知识库，办理类问题创建或查询演示工单，回复统一经过规则与模型审查。

默认启用离线规则模式，不需要 API Key、Redis 或向量数据库。配置模型后可切换到真实 LLM 模式，两个模式使用同一套 LangGraph 编排。

## 已实现功能

| 模块 | 当前能力 |
| --- | --- |
| Supervisor 编排 | 调用意图分类，按条件分发，统一汇总文本回复 |
| 意图路由 | 咨询、办理、合规三条处理路径；离线模式使用固定规则 |
| 知识问答 | 查询改写 → 字符片段检索 → 重排序 → 基于资料回答，保留来源 |
| 工单处理 | 进程内创建与按编号查询，查询时检查演示用户标识 |
| 合规检查 | 敏感词、手机号等信息检测与脱敏；LLM 模式追加模型审查 |
| 分层存储 | 工作记忆、会话消息缓存、JSON 文件知识库 |
| 工具层 | 工具注册、发现、调用日志与 JSON-RPC 方法分发示例 |
| API 与观测 | Swagger 文档、历史消息、请求计数与耗时，可选 OpenTelemetry |

## 快速开始

建议使用 Python 3.12。以下命令在项目根目录执行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

已有 Python 环境也可直接执行：

```powershell
python -m pip install -r requirements.txt
python run.py
```

打开 [接口文档](http://127.0.0.1:8000/docs)，在 `POST /api/chat` 中点击 **Try it out**，提交：

```json
{
  "user_id": "demo_user",
  "message": "退款政策是什么？"
}
```

`GET /health` 返回的 `mode` 为 `offline_demo` 时，表示当前使用本地规则演示。

运行自动演示和回归检查：

```powershell
python demo.py
python -m unittest discover -s tests -v
```

`demo.py` 在本地测试客户端中启动应用并演示，无需提前启动 HTTP 服务，不会调用付费模型。

## 接入真实模型

没有 `.env` 时，将 `.env.example` 复制为 `.env`；已有配置时直接编辑。设置：

```dotenv
DEMO_MODE=false
OPENAI_API_KEY=填写你的密钥
OPENAI_BASE_URL=填写供应商的兼容接口地址
MODEL_NAME=填写可用模型名
```

重启服务后生效。真实模式会调用所配置的 API，产生供应商对应的费用。离线适配器只验证业务流程，不能代表大模型的理解能力或审查效果。

若要使用 Redis 或链路导出，安装 `requirements-optional.txt`，再配置 `REDIS_URL` 或 `ENABLE_TRACING=true`。默认无需安装这些扩展。

## 处理流程

```mermaid
flowchart TD
    A[用户消息 / FastAPI] --> B[Supervisor 调用意图分类]
    B --> C{路由}
    C -->|咨询| D[知识检索与回答]
    C -->|办理| E[内存工单创建 / 查询]
    C -->|安全类| F[合规检查]
    D --> F
    E --> F
    F --> G[汇总可展示文本]
    G --> H[返回结果与会话 ID]
```

图中的路径按条件顺序执行。LangGraph 的进程内检查点保存同一用户、同一会话的消息状态；知识库以 JSON 保存，工单与默认会话缓存随进程结束而清空。

## 接口

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| POST | `/api/chat` | 主对话入口，返回回复、意图、会话 ID 和合规结果 |
| GET | `/api/history/{session_id}` | 查询演示会话消息 |
| GET | `/api/tools` | 查看演示工具定义 |
| POST | `/api/tools/call` | 手动调用工具示例 |
| GET | `/api/metrics` | 请求指标与工具调用记录 |
| GET | `/health` | 服务状态与运行模式 |

## 项目结构

```text
.
├── run.py                     # 服务启动入口
├── demo.py                    # 离线演示脚本
├── demo_model.py              # 确定性规则适配器
├── agents/                    # 编排、意图、知识、工单、合规 Agent
├── api/                       # FastAPI 接口
├── memory/                    # 工作记忆、会话缓存、知识库
├── mcp/                       # MCP 风格的工具层示例
├── tracing/                   # 可选链路追踪与请求指标
├── tests/                     # 演示链路回归检查
├── PROJECT_INTRO.md            # 项目介绍、简历描述与演示顺序
├── requirements.txt            # 核心依赖
├── requirements-optional.txt   # 可选扩展
├── .env.example                # 配置模板
└── LICENSE                    # 原始 MIT 许可
```

## 演示边界

- 知识检索使用中英文字符片段匹配，适合小型示例库；没有接入真实语义 Embedding、FAISS 或 Milvus。
- 工单、订单、风控与知识搜索工具包含模拟数据；聊天工单与工具接口示例独立，尚未打通真实业务系统。
- 工具层展示注册与调用抽象，没有实现完整 MCP 握手和标准传输服务。
- 没有接入登录鉴权、真实人工转接、持久化工单数据库、SSE、并行 Agent 调度或人工审批恢复。
- 会话与工作记忆在演示中按 ID 区分；用户 ID 由客户端提供，不构成身份认证。历史接口也未接入访问控制。
- 合规规则与离线审查属于功能演示，不能作为真实业务的合规保障。所有业务示例均为虚构数据。

## 项目来源

本演示版基于原项目 `bcefghj/smart-cs-multi-agent` 的 Python 实现整理和改进。个人展示可以说明自己完成的整理、修复与扩展工作，保留原项目来源及 MIT 许可。
