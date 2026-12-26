'use client';

import { useState, useEffect, useRef } from 'react';
import { getAgentStatus } from '@/lib/api';

interface AgentStatusData {
  [key: string]: string;
}

interface AgentStatusProps {
  externalStatus?: AgentStatusData;
}

const AGENT_LABELS: Record<string, string> = {
  DocParserAgent: '文档解析',
  RetrieverAgent: '检索',
  QAAgent: '问答',
  HallucinationDetector: '幻觉检测',
  ProcessorAgent: '文档加工',
  ConflictAgent: '冲突检测',
  ComplianceAgent: '合规核对',
  CompareAgent: '文档对比',
};

export default function AgentStatus({ externalStatus }: AgentStatusProps) {
  const [agents, setAgents] = useState<AgentStatusData>({});
  const [lastUpdated, setLastUpdated] = useState<string>('');
  const prevAgentsRef = useRef<AgentStatusData>({});

  const fetchStatus = async () => {
    try {
      const data = await getAgentStatus();
      const newAgents: AgentStatusData = data.agents || {};
      setAgents(newAgents);
      setLastUpdated(new Date().toLocaleTimeString());
      prevAgentsRef.current = newAgents;
    } catch {
      // 后端重启或短暂不可用时保持上一次状态
    }
  };

  useEffect(() => {
    if (externalStatus && Object.keys(externalStatus).length > 0) {
      setAgents(externalStatus);
      setLastUpdated(new Date().toLocaleTimeString());
      prevAgentsRef.current = externalStatus;
    }
  }, [externalStatus]);

  useEffect(() => {
    fetchStatus();
    const interval = setInterval(fetchStatus, 1000);
    return () => clearInterval(interval);
  }, []);

  const statusText = (status: string) => {
    switch (status) {
      case 'idle': return '待命';
      case 'running': return '进行中';
      case 'completed': return '完成';
      case 'failed': return '失败';
      default: return status;
    }
  };

  const statusColor = (status: string) => {
    switch (status) {
      case 'running': return 'bg-[#0071e3]';
      case 'completed': return 'bg-[#34c759]';
      case 'failed': return 'bg-[#ff3b30]';
      default: return 'bg-[#d2d2d7]';
    }
  };

  const runningCount = Object.values(agents).filter((status) => status === 'running').length;
  const completedCount = Object.values(agents).filter((status) => status === 'completed').length;
  const totalAgents = Object.keys(agents).length || 1;

  return (
    <section className="rounded-[22px] bg-white/80 p-4 shadow-[0_1px_2px_rgba(0,0,0,0.04)] ring-1 ring-black/5">
      <div className="mb-3 flex items-end justify-between">
        <div>
          <h3 className="text-[15px] font-semibold tracking-tight text-[#1d1d1f]">处理进度</h3>
          <p className="mt-0.5 text-[12px] text-[#6e6e73]">
            {runningCount > 0 ? `${runningCount} 项进行中` : '当前空闲'}
          </p>
        </div>
        <span className="text-[11px] text-[#86868b]">{lastUpdated}</span>
      </div>

      <div className="overflow-hidden rounded-2xl bg-[#f5f5f7]">
        {Object.entries(agents).map(([name, status], index, list) => (
          <div
            key={name}
            className={`flex items-center justify-between px-3 py-2.5 ${index < list.length - 1 ? 'border-b border-black/5' : ''}`}
          >
            <span className="text-[13px] text-[#1d1d1f]">{AGENT_LABELS[name] || name}</span>
            <span className="flex items-center gap-2 text-[12px] text-[#6e6e73]">
              <span className={`h-1.5 w-1.5 rounded-full ${statusColor(status)} ${status === 'running' ? 'animate-pulse' : ''}`} />
              {statusText(status)}
            </span>
          </div>
        ))}
        {Object.keys(agents).length === 0 && (
          <p className="px-3 py-3 text-[12px] text-[#86868b]">正在连接服务</p>
        )}
      </div>

      {Object.keys(agents).length > 0 && (
        <div className="mt-3 h-1 overflow-hidden rounded-full bg-[#e8e8ed]">
          <div
            className="h-full rounded-full bg-[#0071e3] transition-all duration-500"
            style={{ width: `${(completedCount / totalAgents) * 100}%` }}
          />
        </div>
      )}
    </section>
  );
}
