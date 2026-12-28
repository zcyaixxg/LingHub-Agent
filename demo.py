"""运行离线完整演示：python demo.py，不访问真实模型。"""

import os
import re
import sys
import tempfile


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    os.environ["DEMO_MODE"] = "true"
    os.environ["ENABLE_TRACING"] = "false"
    os.environ["LANGSMITH_TRACING"] = "false"
    os.environ["LANGCHAIN_TRACING_V2"] = "false"
    with tempfile.TemporaryDirectory(prefix="smartcs-demo-") as temp_dir:
        os.environ["KNOWLEDGE_INDEX_PATH"] = os.path.join(temp_dir, "knowledge")
        from fastapi.testclient import TestClient
        from api.main import app

        with TestClient(app) as client:
            print("SmartCS 离线演示（规则模式，业务数据为模拟）")
            print("运行模式：", client.get("/health").json()["mode"])
            session_id = None

            def ask(message):
                nonlocal session_id
                response = client.post("/api/chat", json={
                    "user_id": "demo_user", "session_id": session_id, "message": message,
                })
                response.raise_for_status()
                result = response.json()
                session_id = result["session_id"]
                print(f"\n用户：{message}")
                print(f"路径：{result['intent']} | 审查通过：{result['compliance_passed']}")
                print(f"回复：{result['response']}")
                return result

            ask("退款政策是什么？")
            created = ask("我要申请退款，请帮我创建工单")
            ticket_id = re.search(r"TK-\d{8}-[A-F0-9]{6}", created["response"]).group()
            ask(f"查询工单 {ticket_id}")
            ask("这个产品能保证收益吗？")
            print("\n请求指标：", client.get("/api/metrics").json()["agent_metrics"])


if __name__ == "__main__":
    main()
