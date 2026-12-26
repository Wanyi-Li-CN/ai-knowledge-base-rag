import json
import re
from typing import Any, Dict, List

import requests

from app.services.agents.base_agent import BaseAgent, AgentContext
from app.core.config import settings


class ProcessorAgent(BaseAgent):
    """
    文档加工 Agent
    负责：生成摘要、提取要点，供文档列表和后续问答使用
    """

    def __init__(self):
        super().__init__(name="ProcessorAgent", priority=2)
        self.max_chars = 6000

    async def run(self, context: AgentContext, **kwargs) -> AgentContext:
        text = kwargs.get('text') or "\n".join(context.chunks or [])
        filename = kwargs.get('filename', context.metadata.get('filename', ''))

        if not text or not text.strip():
            context.metadata['summary'] = ""
            context.metadata['key_points'] = []
            return context

        excerpt = text.strip()[: self.max_chars]
        processed = await self._summarize(filename, excerpt)
        context.metadata['summary'] = processed.get('summary', '')
        context.metadata['key_points'] = processed.get('key_points', [])
        return context

    async def _summarize(self, filename: str, text: str) -> Dict[str, Any]:
        prompt = f"""请阅读下面的文档内容，输出 JSON，不要输出其他文字。
字段：
- summary: 不超过 120 字的中文摘要
- key_points: 3 到 5 条要点，每条不超过 40 字

文档名：{filename}

文档内容：
{text}
"""
        try:
            raw = await self._call_llm(prompt)
            parsed = self._parse_json(raw)
            summary = str(parsed.get('summary', '')).strip()
            points = parsed.get('key_points') or []
            key_points = [str(item).strip() for item in points if str(item).strip()][:5]
            if summary:
                return {'summary': summary, 'key_points': key_points}
        except Exception as exc:
            print(f"文档加工失败，改用摘录: {exc}")

        fallback = re.sub(r'\s+', ' ', text).strip()
        return {
            'summary': fallback[:120],
            'key_points': [],
        }

    def _parse_json(self, raw: str) -> Dict[str, Any]:
        text = raw.strip()
        if text.startswith("```"):
            text = re.sub(r'^```(?:json)?', '', text).strip()
            text = re.sub(r'```$', '', text).strip()
        start = text.find('{')
        end = text.rfind('}')
        if start == -1 or end == -1:
            raise ValueError("模型未返回 JSON")
        return json.loads(text[start:end + 1])

    async def _call_llm(self, prompt: str) -> str:
        api_url = f"{settings.OPENAI_BASE_URL}/chat/completions"
        headers = {
            "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": settings.LLM_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
            "max_tokens": 512,
        }
        response = requests.post(api_url, headers=headers, json=payload, timeout=40)
        if response.status_code != 200:
            raise Exception(f"LLM API 错误: {response.status_code}")
        result = response.json()
        return result["choices"][0]["message"]["content"]
