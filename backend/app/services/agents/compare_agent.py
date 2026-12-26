import requests
from app.services.agents.base_agent import BaseAgent, AgentContext
from app.core.config import settings


class CompareAgent(BaseAgent):
    """
    文档对比 Agent
    负责：对照两份文档，指出一致点和差异点
    """

    def __init__(self):
        super().__init__(name="CompareAgent", priority=2)

    async def run(self, context: AgentContext, **kwargs) -> AgentContext:
        question = kwargs.get("query", context.user_query) or "请对比这两份文档的主要差异"
        left_name = kwargs.get("left_name")
        right_name = kwargs.get("right_name")
        left_contexts = kwargs.get("left_contexts", [])
        right_contexts = kwargs.get("right_contexts", [])

        prompt = f"""请对比两份文档，只根据给出的片段回答。

对比问题：{question}

文档A：{left_name}
{chr(10).join(left_contexts) or "没有检索到相关片段"}

文档B：{right_name}
{chr(10).join(right_contexts) or "没有检索到相关片段"}

请按下面结构回答：
一致点：
差异点：
结论：
"""
        context.answer = self._call_llm(prompt)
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
                    {"role": "system", "content": "你只根据给定文档片段做对比，不补充外部信息。"},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.1,
                "max_tokens": 1200,
            },
            timeout=45,
        )
        if response.status_code != 200:
            raise Exception(f"LLM API 错误: {response.status_code} - {response.text}")
        return response.json()["choices"][0]["message"]["content"]
