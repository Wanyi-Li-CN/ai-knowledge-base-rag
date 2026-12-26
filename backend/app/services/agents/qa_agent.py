from typing import List, Dict, Any
import requests
from app.services.agents.base_agent import BaseAgent, AgentContext
from app.core.config import settings


class QAAgent(BaseAgent):
    """
    问答 Agent
    负责：构建 Prompt → 结合多轮上下文 → 调用 LLM → 生成带引用编号的回答
    """

    def __init__(self):
        super().__init__(name="QAAgent", priority=3)
        self.temperature = 0.1
        self.max_tokens = 2048

    async def run(self, context: AgentContext, **kwargs) -> AgentContext:
        query = kwargs.get('query', context.user_query)
        contexts = kwargs.get('contexts', context.metadata.get('contexts', []))
        sources = kwargs.get('sources', context.metadata.get('sources', []))
        history = kwargs.get('history', context.metadata.get('history', []))

        if not query:
            raise ValueError("缺少查询内容")

        if not contexts:
            context.answer = "知识库中暂无相关内容，请先上传文档。"
            return context

        prompt = self._build_prompt(query, contexts, sources, history)
        answer = await self._call_llm(prompt, history)

        context.answer = answer
        context.metadata['prompt_length'] = len(prompt)
        return context

    def _build_prompt(
        self,
        query: str,
        contexts: List[str],
        sources: List[Dict[str, Any]],
        history: List[Dict[str, Any]],
    ) -> str:
        numbered = []
        for index, content in enumerate(contexts):
            source_name = "未知来源"
            if index < len(sources):
                source_name = sources[index].get("source") or source_name
            numbered.append(f"[{index + 1}] 来源：{source_name}\n{content}")
        context_text = "\n\n---\n\n".join(numbered)

        history_text = self._format_history(history)
        history_block = f"对话历史：\n{history_text}\n\n" if history_text else ""

        return f"""你是一个基于私有知识库的问答助手，请严格遵循以下规则：

1. 只基于以下提供的文档片段回答问题
2. 如果文档片段中没有相关信息，请直接说"根据当前知识库，我无法回答这个问题"
3. 不要编造任何不在文档中的信息
4. 回答要简洁、准确
5. 在引用某条依据的句子末尾标注对应编号，例如[1] 或 [2]
6. 如果当前问题是对上一轮的追问，请结合对话历史理解指代，但仍只能依据文档片段作答

{history_block}文档片段：
{context_text}

问题：{query}

回答："""

    def _format_history(self, history: List[Dict[str, Any]]) -> str:
        lines = []
        for item in (history or [])[-6:]:
            role = item.get("role") or item.get("speaker") or "user"
            content = (item.get("content") or item.get("text") or "").strip()
            if not content:
                continue
            label = "用户" if role == "user" else "助手"
            lines.append(f"{label}：{content[:300]}")
        return "\n".join(lines)

    async def _call_llm(self, prompt: str, history: List[Dict[str, Any]]) -> str:
        api_url = f"{settings.OPENAI_BASE_URL}/chat/completions"

        headers = {
            "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
            "Content-Type": "application/json"
        }

        messages = [
            {"role": "system", "content": "你是一个基于私有知识库的问答助手，只根据提供的文档回答问题，并在依据后标注引用编号。"}
        ]
        for item in (history or [])[-6:]:
            role = item.get("role")
            content = (item.get("content") or "").strip()
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content[:500]})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": settings.LLM_MODEL,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }

        response = requests.post(
            api_url,
            headers=headers,
            json=payload,
            timeout=45
        )

        if response.status_code != 200:
            raise Exception(f"LLM API 错误: {response.status_code} - {response.text}")

        result = response.json()
        return result["choices"][0]["message"]["content"]
