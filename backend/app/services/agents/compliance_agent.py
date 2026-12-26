import requests
from app.services.agents.base_agent import BaseAgent, AgentContext
from app.core.config import settings


class ComplianceAgent(BaseAgent):
    """
    合规核对 Agent
    负责：把用户给出的说法或报销描述，对照知识库判断是否成立
    """

    def __init__(self):
        super().__init__(name="ComplianceAgent", priority=2)

    async def run(self, context: AgentContext, **kwargs) -> AgentContext:
        statement = kwargs.get("statement", context.user_query)
        contexts = kwargs.get("contexts", context.metadata.get("contexts", []))
        sources = kwargs.get("sources", context.metadata.get("sources", []))

        if not contexts:
            context.answer = "当前知识库不足以核对该说法。"
            context.metadata["compliance"] = {
                "verdict": "insufficient",
                "reason": "没有检索到相关制度或文档依据",
            }
            return context

        numbered = []
        for index, content in enumerate(contexts):
            source_name = sources[index].get("source") if index < len(sources) else "未知来源"
            numbered.append(f"[{index + 1}] {source_name}\n{content}")

        prompt = f"""你是制度合规核对助手。请只根据知识库判断用户说法是否成立。

用户说法：
{statement}

知识库：
{chr(10).join(numbered)}

请按下面格式回答，不要写其他内容：
结论：成立 / 不成立 / 依据不足
说明：用一两句话指出依据，并在句末标注引用编号，例如[1]
"""
        raw = self._call_llm(prompt)
        verdict = "insufficient"
        if "结论：成立" in raw or raw.startswith("成立"):
            verdict = "supported"
        elif "结论：不成立" in raw or "不成立" in raw[:20]:
            verdict = "contradicted"

        context.answer = raw
        context.metadata["compliance"] = {
            "verdict": verdict,
            "reason": raw,
        }
        return context

    def _call_llm(self, prompt: str) -> str:
        response = requests.post(
            f"{settings.OPENAI_BASE_URL}/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.LLM_MODEL,
                "messages": [
                    {"role": "system", "content": "你只根据给定知识库做合规判断。"},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.1,
                "max_tokens": 800,
            },
            timeout=45,
        )
        if response.status_code != 200:
            raise Exception(f"LLM API 错误: {response.status_code} - {response.text}")
        return response.json()["choices"][0]["message"]["content"]
