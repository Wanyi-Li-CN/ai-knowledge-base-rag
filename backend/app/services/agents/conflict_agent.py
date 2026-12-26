import re
from typing import Any, Dict, List

from app.services.agents.base_agent import BaseAgent, AgentContext


class ConflictAgent(BaseAgent):
    """
    跨文档冲突检测 Agent
    负责：从不同来源抽出关键数字和规则，发现互相矛盾的说法
    """

    def __init__(self):
        super().__init__(name="ConflictAgent", priority=2)

    async def run(self, context: AgentContext, **kwargs) -> AgentContext:
        sources = kwargs.get("sources", context.metadata.get("sources", []))
        conflicts = self.detect(sources)
        context.metadata["conflicts"] = conflicts
        return context

    def detect(self, sources: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        facts_by_source: Dict[str, List[Dict[str, str]]] = {}
        for item in sources or []:
            name = item.get("source") or "未知"
            text = item.get("full_content") or item.get("content") or ""
            facts_by_source.setdefault(name, []).extend(self._extract_facts(text))

        names = list(facts_by_source.keys())
        conflicts: List[Dict[str, Any]] = []
        for i, left in enumerate(names):
            for right in names[i + 1:]:
                conflicts.extend(self._compare(left, facts_by_source[left], right, facts_by_source[right]))
        return conflicts

    def _extract_facts(self, text: str) -> List[Dict[str, str]]:
        facts = []
        patterns = [
            (r"(一线城市|二线城市|其他城市|省会城市).{0,12}?(\d+)\s*元", "住宿限额"),
            (r"(高铁|飞机|火车).{0,10}?(二等座|一等座|经济舱|商务舱|硬卧|软卧)", "交通标准"),
            (r"(普通员工|部门经理).{0,16}?(部门经理审批|分管副总审批|审批)", "审批流程"),
        ]
        for pattern, topic in patterns:
            for match in re.finditer(pattern, text):
                facts.append({
                    "topic": topic,
                    "subject": match.group(1),
                    "value": match.group(2),
                    "snippet": match.group(0),
                })
        return facts

    def _compare(
        self,
        left_name: str,
        left_facts: List[Dict[str, str]],
        right_name: str,
        right_facts: List[Dict[str, str]],
    ) -> List[Dict[str, Any]]:
        conflicts = []
        right_index = {(item["topic"], item["subject"]): item for item in right_facts}
        for item in left_facts:
            other = right_index.get((item["topic"], item["subject"]))
            if other and other["value"] != item["value"]:
                conflicts.append({
                    "topic": item["topic"],
                    "subject": item["subject"],
                    "left_source": left_name,
                    "left_value": item["value"],
                    "right_source": right_name,
                    "right_value": other["value"],
                    "summary": (
                        f"{item['subject']}的{item['topic']}不一致："
                        f"{left_name}为{item['value']}，{right_name}为{other['value']}"
                    ),
                })
        return conflicts
