"""覆盖实际演示链路与已修复问题，不调用外部模型。"""

import os
import re
import tempfile
import unittest

temp_knowledge = tempfile.TemporaryDirectory(prefix="smartcs-test-")
os.environ["DEMO_MODE"] = "true"
os.environ["ENABLE_TRACING"] = "false"
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"
os.environ["KNOWLEDGE_INDEX_PATH"] = os.path.join(temp_knowledge.name, "knowledge")

from fastapi.testclient import TestClient
from api.main import app
from memory.long_term import LongTermMemory


class DemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        temp_knowledge.cleanup()

    def ask(self, message, user_id="test_user", session_id=None):
        result = self.client.post("/api/chat", json={
            "message": message, "user_id": user_id, "session_id": session_id,
        })
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()

    def test_knowledge_answer_and_no_message_duplication(self):
        result = self.ask("退款政策是什么？")
        self.assertEqual(result["intent"], "knowledge_rag")
        self.assertTrue(result["compliance_passed"])
        self.assertIn("refund_policy_demo", result["response"])
        self.assertIn("7天", result["response"])
        self.ask("物流配送要多久？", session_id=result["session_id"])
        import api.main as api_module
        state = api_module.graph.get_state({"configurable": {"thread_id": f"test_user:{result['session_id']}"}})
        self.assertEqual(len(state.values["messages"]), 4)
        history = self.client.get(f"/api/history/{result['session_id']}").json()["messages"]
        self.assertEqual(len(history), 4)

    def test_ticket_create_query_and_other_user(self):
        created = self.ask("我要申请退款，请创建工单")
        ticket_id = re.search(r"TK-\d{8}-[A-F0-9]{6}", created["response"]).group()
        queried = self.ask(f"查询工单 {ticket_id}", session_id=created["session_id"])
        self.assertIn("已创建", queried["response"])
        self.assertIn(ticket_id, queried["response"])
        other = self.ask(f"查询工单 {ticket_id}", user_id="other_user")
        self.assertIn("未找到工单", other["response"])

    def test_compliance_blocks_and_does_not_claim_escalation(self):
        result = self.ask("这个产品能保证收益吗？")
        self.assertFalse(result["compliance_passed"])
        self.assertIn("拦截", result["response"])
        self.assertNotIn("已自动生成", result["response"])

    def test_no_knowledge_does_not_invent_answer(self):
        result = self.ask("火星探测器燃料是什么？")
        self.assertIn("暂未找到", result["response"])

    def test_empty_and_oversize_input(self):
        for message in ("", "   ", "x" * 4001):
            response = self.client.post("/api/chat", json={"message": message})
            self.assertEqual(response.status_code, 422)

    def test_tools_and_metrics(self):
        names = {tool["name"] for tool in self.client.get("/api/tools").json()["tools"]}
        self.assertIn("order_query", names)
        called = self.client.post("/api/tools/call", json={"name": "order_query", "arguments": {}})
        self.assertTrue(called.json()["success"])
        self.assertFalse(self.client.post("/api/tools/call", json={"name": "unknown"}).json()["success"])
        self.ask("物流配送说明")
        self.assertGreater(self.client.get("/api/metrics").json()["agent_metrics"]["chat"]["total_calls"], 0)

    def test_knowledge_persistence_and_deduplication(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = os.path.join(temp_dir, "index")
            memory = LongTermMemory(path)
            memory.add_document("退款政策：七天内申请退款。", "refund")
            memory.add_document("退款政策：七天内申请退款。", "refund")
            memory.save()
            loaded = LongTermMemory(path)
            self.assertEqual(len(loaded.search("退款")), 1)
            self.assertEqual(loaded.search("退款")[0]["source"], "refund")


if __name__ == "__main__":
    unittest.main()
