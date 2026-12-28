"""离线演示适配器：以确定性规则替代模型调用，不访问外部服务。"""

from __future__ import annotations

import json
import re

from langchain_core.messages import AIMessage


class OfflineDemoModel:
    """仅用于走通同一套 Agent 图，不能用于评估大模型效果。"""

    async def ainvoke(self, messages):
        system = str(messages[0].content)
        text = str(messages[-1].content)

        if "意图识别Agent" in system:
            query = text.removeprefix("用户消息: ")
            if any(word in query for word in ("被盗", "欺诈", "资金安全", "保证收益", "零风险")):
                primary, route = "compliance", "compliance_checker"
            elif any(word in query for word in ("工单", "投诉", "申请退款", "我要退款", "办理开户")):
                primary, route = "transaction", "ticket_handler"
            else:
                primary, route = "consultation", "knowledge_rag"
            return self._json({
                "primary_intent": primary, "secondary_intent": "demo_rule",
                "confidence": 1.0, "entities": {}, "suggested_agent": route,
            })

        if "工单处理Agent" in system:
            query = text.removeprefix("用户消息: ")
            ticket = re.search(r"TK-\d{8}-[A-Fa-f0-9]{6}", query)
            if ticket:
                return self._json({"action": "query", "ticket_id": ticket.group().upper()})
            return self._json({
                "action": "create", "ticket_type": "refund" if "退款" in query else "general",
                "priority": "medium", "summary": query[:100], "details": query,
            })

        if "合规审查Agent" in system:
            return self._json({"passed": True, "risk_level": "low", "violations": [], "suggestions": []})

        if "文档相关性排序专家" in system:
            indices = re.findall(r"^\[(\d+)\]", text, flags=re.MULTILINE)
            return AIMessage(content=",".join(indices[:3]))

        if "知识库问答Agent" in system:
            context = text.split("检索到的参考文档:\n", 1)[-1]
            docs = re.findall(r"来源: ([^\n]+)\n内容: (.*?)(?=\n\n---\n\n|$)", context, re.DOTALL)
            if docs:
                return AIMessage(content=f"{docs[0][1]}\n\n参考来源：{docs[0][0]}")
            return AIMessage(content="演示知识库中没有相关信息，请联系人工客服。")

        if "用户原始问题:" in text:
            return AIMessage(content=text.split("用户原始问题:", 1)[1].strip())

        raise ValueError("离线演示适配器收到未支持的任务，请检查 Agent 提示词。")

    @staticmethod
    def _json(value):
        return AIMessage(content=json.dumps(value, ensure_ascii=False))
