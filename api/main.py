"""
FastAPI 入口：Python 智能客服 Demo 的 REST API。
"""

from __future__ import annotations

import os
import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
import time

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from agents.supervisor import create_supervisor_graph
from memory.working_memory import WorkingMemory
from memory.short_term import ShortTermMemory
from memory.long_term import LongTermMemory
from mcp.mcp_server import MCPToolServer, create_default_tools
from tracing.otel_config import init_tracer, AgentMetrics

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
DEMO_MODE = os.getenv("DEMO_MODE", "true").lower() in {"true", "1", "yes"}


working_memory = WorkingMemory()
short_term_memory = ShortTermMemory(redis_url="" if DEMO_MODE else os.getenv("REDIS_URL", ""))
long_term_memory = LongTermMemory(index_path=os.getenv("KNOWLEDGE_INDEX_PATH", "./vector_store/knowledge"))
mcp_server = create_default_tools(MCPToolServer())
metrics = AgentMetrics()
graph = None
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    global graph

    if os.getenv("ENABLE_TRACING", "false").lower() == "true":
        init_tracer(
            service_name=os.getenv("OTEL_SERVICE_NAME", "smart-cs-demo"),
            otlp_endpoint=os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"),
        )

    graph = create_supervisor_graph(
        working_memory=working_memory,
        short_term_memory=short_term_memory,
        long_term_memory=long_term_memory,
        demo_mode=DEMO_MODE,
    )

    long_term_memory.add_document(
        content="物流配送说明：订单发货后通常在3-5个工作日内送达。物流延误可联系官方客服核实。此为虚构演示数据。",
        source="delivery_faq_demo",
    )
    long_term_memory.add_document(
        content="退款政策：用户在购买后7天内可申请无理由退款，超过7天需提供合理原因。退款将在3-5个工作日内原路退回。",
        source="refund_policy_demo",
    )
    long_term_memory.add_document(
        content="开户流程：1.准备身份证原件 2.填写开户申请表 3.进行视频认证 4.设置交易密码 5.完成风险评估问卷。整个流程约需15-30分钟。",
        source="account_guide_demo",
    )

    yield
    long_term_memory.save()


app = FastAPI(
    title="SmartCS · Python 多智能体客服 Demo",
    description="个人演示项目：意图路由、知识检索、工单处理与合规检查。默认离线规则模式，业务数据均为模拟。",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    user_id: str = Field(default="anonymous", min_length=1, max_length=100)
    session_id: str | None = Field(default=None, min_length=1, max_length=100)


class ChatResponse(BaseModel):
    response: str
    session_id: str
    intent: str
    compliance_passed: bool


@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """主聊天接口"""
    if graph is None:
        raise HTTPException(status_code=503, detail="系统初始化中")

    if not request.message.strip():
        raise HTTPException(status_code=422, detail="消息不能为空白")
    session_id = request.session_id or str(uuid.uuid4())

    await short_term_memory.add_message(session_id, "user", request.message)

    from langchain_core.messages import HumanMessage

    initial_state = {
        "messages": [HumanMessage(content=request.message)],
        "user_id": request.user_id,
        "session_id": session_id,
        "intent": "",
        "sub_results": {},
        "compliance_passed": True,
        "final_response": "",
        "current_agent": "",
        "retry_count": 0,
    }

    config = {"configurable": {"thread_id": f"{request.user_id}:{session_id}"}}

    started = time.perf_counter()
    try:
        result = await graph.ainvoke(initial_state, config=config)
    except Exception:
        logger.exception("Chat workflow failed")
        metrics.record_call("chat", (time.perf_counter() - started) * 1000, False)
        raise HTTPException(status_code=500, detail="处理失败，请检查模型配置或服务日志")
    metrics.record_call("chat", (time.perf_counter() - started) * 1000, True)

    final_response = result.get("final_response", "系统处理异常，请稍后重试")

    await short_term_memory.add_message(session_id, "assistant", final_response)

    return ChatResponse(
        response=final_response,
        session_id=session_id,
        intent=result.get("intent", "unknown"),
        compliance_passed=result.get("compliance_passed", True),
    )


@app.get("/api/history/{session_id}")
async def get_history(session_id: str):
    """获取对话历史"""
    history = await short_term_memory.get_history(session_id)
    return {"session_id": session_id, "messages": history}


@app.get("/api/tools")
async def list_tools():
    """MCP工具发现接口"""
    return {"tools": mcp_server.list_tools()}


@app.post("/api/tools/call")
async def call_tool(request: dict):
    """MCP工具调用接口"""
    result = await mcp_server.call_tool(
        name=request.get("name", ""),
        arguments=request.get("arguments", {}),
    )
    return {
        "success": result.success,
        "result": result.result,
        "error": result.error,
        "duration_ms": result.duration_ms,
    }


@app.get("/api/metrics")
async def get_metrics():
    """获取系统指标"""
    return {
        "agent_metrics": metrics.get_summary(),
        "tool_call_log": mcp_server.get_call_log(last_n=20),
    }


@app.get("/health")
async def health_check():
    return {"status": "healthy", "version": "1.0.0", "mode": "offline_demo" if DEMO_MODE else "llm"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "api.main:app",
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8000")),
        reload=True,
    )
