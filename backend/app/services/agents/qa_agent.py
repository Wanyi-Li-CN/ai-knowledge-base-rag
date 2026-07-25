from typing import Optional, List
import requests
from app.services.agents.base_agent import BaseAgent, AgentContext
from app.core.config import settings


class QAAgent(BaseAgent):
    """
    问答 Agent
    负责：构建 Prompt → 调用 LLM → 生成回答
    """
    
    def __init__(self):
        super().__init__(name="QAAgent", priority=3)  # HIGH priority
        
        self.temperature = 0.1
        self.max_tokens = 2048
    
    async def run(self, context: AgentContext, **kwargs) -> AgentContext:
        """
        执行问答生成
        """
        query = kwargs.get('query', context.user_query)
        contexts = kwargs.get('contexts', context.metadata.get('contexts', []))
        
        if not query:
            raise ValueError("缺少查询内容")
        
        if not contexts:
            # 如果没有检索结果，直接返回
            context.answer = "知识库中暂无相关内容，请先上传文档。"
            return context
        
        # 1. 构建 Prompt
        prompt = self._build_prompt(query, contexts)
        
        # 2. 调用 LLM
        answer = await self._call_llm(prompt)
        
        # 3. 保存结果
        context.answer = answer
        context.metadata['prompt_length'] = len(prompt)
        
        return context
    
    def _build_prompt(self, query: str, contexts: List[str]) -> str:
        """
        构建 Prompt
        """
        context_text = "\n\n---\n\n".join(contexts)
        
        return f"""你是一个基于私有知识库的问答助手，请严格遵循以下规则：

1. 只基于以下提供的文档片段回答问题
2. 如果文档片段中没有相关信息，请直接说"根据当前知识库，我无法回答这个问题"
3. 不要编造任何不在文档中的信息
4. 回答要简洁、准确

文档片段：
{context_text}

问题：{query}

回答："""
    
    async def _call_llm(self, prompt: str) -> str:
        """
        调用 DeepSeek API
        """
        api_url = f"{settings.OPENAI_BASE_URL}/chat/completions"
        
        headers = {
            "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": "deepseek-v4-pro",  # ← 直接写死，不再用 settings.LLM_MODEL
            "messages": [
                {"role": "system", "content": "你是一个基于私有知识库的问答助手，只根据提供的文档回答问题。"},
                {"role": "user", "content": prompt}
            ],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        
        response = requests.post(
            api_url,
            headers=headers,
            json=payload,
            timeout=30
        )
        
        if response.status_code != 200:
            raise Exception(f"LLM API 错误: {response.status_code} - {response.text}")
        
        result = response.json()
        return result["choices"][0]["message"]["content"]