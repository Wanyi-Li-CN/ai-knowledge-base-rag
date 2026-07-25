from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from enum import Enum
from dataclasses import dataclass, field
from datetime import datetime
import uuid


class AgentStatus(Enum):
    """Agent 状态"""
    IDLE = "idle"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class AgentPriority(Enum):
    """Agent 优先级"""
    LOW = 0
    MEDIUM = 1
    HIGH = 2
    CRITICAL = 3


@dataclass
class AgentContext:
    """Agent 执行上下文"""
    task_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    user_query: Optional[str] = None
    documents: list = field(default_factory=list)
    chunks: list = field(default_factory=list)
    retrieved_docs: list = field(default_factory=list)
    answer: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)


class BaseAgent(ABC):
    """
    Agent 基类
    所有 Agent 必须继承此类并实现 run 方法
    """
    
    def __init__(self, name: str, priority: AgentPriority = AgentPriority.MEDIUM):
        self.name = name
        self.priority = priority
        self.status = AgentStatus.IDLE
        self.context = AgentContext()
        self._result = None
        self._error = None
    
    @abstractmethod
    async def run(self, context: AgentContext, **kwargs) -> AgentContext:
        """
        执行 Agent 核心逻辑
        子类必须实现此方法
        """
        pass
    
    async def execute(self, context: AgentContext, **kwargs) -> AgentContext:
        """
        执行 Agent（带状态管理）
        """
        try:
            self.status = AgentStatus.RUNNING
            self.context = context
            self.context.updated_at = datetime.now()
            
            # 调用子类的 run 方法
            result = await self.run(context, **kwargs)
            
            self.status = AgentStatus.COMPLETED
            self._result = result
            return result
            
        except Exception as e:
            self.status = AgentStatus.FAILED
            self._error = str(e)
            raise e
    
    def get_result(self):
        """获取执行结果"""
        return self._result
    
    def get_error(self):
        """获取错误信息"""
        return self._error
    
    def is_completed(self) -> bool:
        """检查是否完成"""
        return self.status == AgentStatus.COMPLETED
    
    def is_failed(self) -> bool:
        """检查是否失败"""
        return self.status == AgentStatus.FAILED
    
    def __repr__(self):
        return f"<{self.__class__.__name__}(name={self.name}, status={self.status.value})>"