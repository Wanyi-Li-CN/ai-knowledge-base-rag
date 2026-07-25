from typing import Optional, List
from app.services.agents.base_agent import BaseAgent, AgentContext
from app.services.parser import parse_pdf, parse_txt, parse_docx
from app.services.parser.chunker import chunk_text
from app.core.config import settings
import os


class DocParserAgent(BaseAgent):
    """
    文档解析 Agent
    负责：文档解析 → 文本提取 → 智能分块
    """
    
    def __init__(self):
        super().__init__(name="DocParserAgent", priority=3)  # HIGH priority
        
        # 解析器映射
        self.parser_map = {
            '.pdf': parse_pdf,
            '.txt': parse_txt,
            '.docx': parse_docx,
        }
        
        # 分块配置
        self.chunk_size = 1024
        self.chunk_overlap = 200
    
    async def run(self, context: AgentContext, **kwargs) -> AgentContext:
        """
        执行文档解析
        """
        file_path = kwargs.get('file_path')
        filename = kwargs.get('filename', '')
        
        if not file_path:
            raise ValueError("缺少 file_path 参数")
        
        # 1. 判断文件类型
        ext = os.path.splitext(filename)[1].lower()
        if ext not in self.parser_map:
            raise ValueError(f"不支持的文件类型: {ext}")
        
        # 2. 解析文档
        parser = self.parser_map[ext]
        text = parser(file_path)
        
        if not text or len(text.strip()) == 0:
            raise ValueError("文档解析结果为空")
        
        # 3. 智能分块
        chunks = chunk_text(
            text, 
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap
        )
        
        # 4. 保存到上下文
        context.metadata['file_path'] = file_path
        context.metadata['filename'] = filename
        context.metadata['file_type'] = ext
        context.metadata['text_length'] = len(text)
        context.metadata['chunk_count'] = len(chunks)
        context.chunks = chunks
        
        return context