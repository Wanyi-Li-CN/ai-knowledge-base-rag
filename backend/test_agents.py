import asyncio
from app.services.agents.orchestration import AgentOrchestrator

async def main():
    orchestrator = AgentOrchestrator()
    
    # 查看注册的 Agent
    print("📋 已注册的 Agents:")
    for name, status in orchestrator.get_agent_status().items():
        print(f"  - {name}: {status}")
    
    # 测试问答（无文档）
    print("\n" + "="*50)
    print("测试问答（知识库为空）")
    result = await orchestrator.chat("测试问题")
    print(f"回答: {result['answer']}")
    print(f"状态: {result['status']}")
    
    print("\n" + "="*50)
    print("执行历史:")
    for item in orchestrator.get_execution_history():
        print(f"  - {item['agent']}: {item['status']}")

if __name__ == "__main__":
    asyncio.run(main())