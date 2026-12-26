from typing import List, Dict, Any, Optional
import asyncio
from enum import Enum
from app.services.agents.base_agent import BaseAgent, AgentContext, AgentPriority, AgentStatus


class SchedulerAgent:
    """
    任务调度 Agent
    负责：Agent 注册 → 任务编排 → 执行调度 → 结果汇总
    """
    
    def __init__(self):
        self.agents: Dict[str, BaseAgent] = {}
        self.execution_history: List[Dict] = []
    
    def register_agent(self, agent: BaseAgent) -> None:
        """
        注册 Agent
        """
        self.agents[agent.name] = agent
        print(f"✅ 注册 Agent: {agent.name}")
    
    def register_agents(self, agents: List[BaseAgent]) -> None:
        """
        批量注册 Agent
        """
        for agent in agents:
            self.register_agent(agent)
    
    def get_agent(self, name: str) -> Optional[BaseAgent]:
        """
        获取 Agent
        """
        return self.agents.get(name)
    
    async def run_single_agent(
        self, 
        agent_name: str, 
        context: AgentContext,
        **kwargs
    ) -> AgentContext:
        """
        运行单个 Agent
        """
        agent = self.get_agent(agent_name)
        if not agent:
            raise ValueError(f"Agent '{agent_name}' 未注册")
        
        print(f"🔄 执行 Agent: {agent_name}")
        result = await agent.execute(context, **kwargs)
        
        self.execution_history.append({
            'agent': agent_name,
            'status': agent.status.value,
        })
        
        return result
    
    async def run_sequential(
        self,
        agent_names: List[str],
        context: AgentContext,
        **kwargs
    ) -> AgentContext:
        """
        顺序执行多个 Agent
        前一个的输出作为后一个的输入
        """
        for agent_name in agent_names:
            context = await self.run_single_agent(agent_name, context, **kwargs)
            # 更新 kwargs 以便后续 Agent 使用
            if agent_name == 'DocParserAgent':
                kwargs['chunks'] = context.chunks
            elif agent_name == 'RetrieverAgent':
                kwargs['contexts'] = context.metadata.get('contexts', [])
        
        return context
    
    async def run_parallel(
        self,
        agent_names: List[str],
        context: AgentContext,
        **kwargs
    ) -> Dict[str, AgentContext]:
        """
        并行执行多个 Agent
        """
        tasks = []
        for agent_name in agent_names:
            task = self.run_single_agent(agent_name, context, **kwargs)
            tasks.append(task)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        result_map = {}
        for i, agent_name in enumerate(agent_names):
            result_map[agent_name] = results[i]
        
        return result_map
    
    def get_history(self) -> List[Dict]:
        """
        获取执行历史
        """
        return self.execution_history
    
    def clear_history(self) -> None:
        """
        清空执行历史
        """
        self.execution_history = []

    def reset_status(self) -> None:
        """
        将所有 Agent 恢复为待命，便于下一轮问答重新展示进度
        """
        for agent in self.agents.values():
            agent.status = AgentStatus.IDLE
            agent._error = None
    
    def get_agent_status(self) -> Dict[str, str]:
        """
        获取所有 Agent 状态
        """
        return {
            name: agent.status.value 
            for name, agent in self.agents.items()
        }