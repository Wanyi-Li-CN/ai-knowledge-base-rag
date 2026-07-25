'use client';

import { useState, useEffect, useRef } from 'react';
import { getAgentStatus } from '@/lib/api';

interface AgentStatusData {
  [key: string]: string;
}

interface AgentHistoryItem {
  agent: string;
  status: string;
}

interface AgentStatusProps {
  externalStatus?: AgentStatusData;
}

export default function AgentStatus({ externalStatus }: AgentStatusProps) {
  const [agents, setAgents] = useState<AgentStatusData>({});
  const [history, setHistory] = useState<AgentHistoryItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [lastUpdated, setLastUpdated] = useState<string>('');
  const [highlightedAgent, setHighlightedAgent] = useState<string | null>(null);
  const [completedAgents, setCompletedAgents] = useState<string[]>([]);
  const [statusHistory, setStatusHistory] = useState<{agent: string, from: string, to: string}[]>([]);
  const prevAgentsRef = useRef<AgentStatusData>({});

  const fetchStatus = async () => {
    try {
      setLoading(true);
      const data = await getAgentStatus();
      const newAgents = data.agents || {};
      const oldAgents = prevAgentsRef.current;

      // 检测状态变化并记录
      const changes: {agent: string, from: string, to: string}[] = [];
      Object.entries(newAgents).forEach(([name, status]) => {
        if (oldAgents[name] && oldAgents[name] !== status) {
          changes.push({ agent: name, from: oldAgents[name], to: status });
          // 状态变化时触发高亮
          setHighlightedAgent(name);
          
          // 延迟清除高亮（让用户看清变化）
          setTimeout(() => {
            setHighlightedAgent(null);
          }, 1500);
          
          // 如果是完成状态，记录到完成列表
          if (status === 'completed' && oldAgents[name] === 'running') {
            setCompletedAgents(prev => {
              if (!prev.includes(name)) {
                return [...prev, name];
              }
              return prev;
            });
          }
        }
      });

      if (changes.length > 0) {
        setStatusHistory(prev => [...prev, ...changes].slice(-10));
      }

      setAgents(newAgents);
      setHistory(data.history || []);
      setLastUpdated(new Date().toLocaleTimeString());
      
      // 更新 prev 引用
      prevAgentsRef.current = newAgents;
      
    } catch (error) {
      console.error('获取 Agent 状态失败:', error);
    } finally {
      setLoading(false);
    }
  };

  // 如果有外部状态传入，优先使用
  useEffect(() => {
    if (externalStatus && Object.keys(externalStatus).length > 0) {
      setAgents(externalStatus);
      setLastUpdated(new Date().toLocaleTimeString());
      prevAgentsRef.current = externalStatus;
    }
  }, [externalStatus]);

  useEffect(() => {
    fetchStatus();
    const interval = setInterval(fetchStatus, 1000); // 1秒刷新一次，更敏感
    return () => clearInterval(interval);
  }, []);

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'idle': return 'bg-gray-300';
      case 'running': return 'bg-yellow-500 animate-pulse';
      case 'completed': return 'bg-green-500';
      case 'failed': return 'bg-red-500';
      default: return 'bg-gray-300';
    }
  };

  const getStatusText = (status: string) => {
    switch (status) {
      case 'idle': return '⏸️ 待命';
      case 'running': return '🔄 运行中';
      case 'completed': return '✅ 已完成';
      case 'failed': return '❌ 失败';
      default: return status;
    }
  };

  const getStatusBg = (status: string) => {
    switch (status) {
      case 'idle': return 'bg-gray-50 border-gray-200';
      case 'running': return 'bg-yellow-50 border-yellow-300';
      case 'completed': return 'bg-green-50 border-green-300';
      case 'failed': return 'bg-red-50 border-red-300';
      default: return 'bg-gray-50 border-gray-200';
    }
  };

  const getHighlightBg = (status: string) => {
    switch (status) {
      case 'idle': return 'bg-gray-100 border-gray-400 ring-2 ring-gray-400';
      case 'running': return 'bg-yellow-100 border-yellow-500 ring-4 ring-yellow-400 animate-pulse';
      case 'completed': return 'bg-green-100 border-green-500 ring-4 ring-green-400';
      case 'failed': return 'bg-red-100 border-red-500 ring-4 ring-red-400';
      default: return 'bg-gray-100 border-gray-400 ring-2 ring-gray-400';
    }
  };

  const runningCount = Object.values(agents).filter(s => s === 'running').length;
  const completedCount = Object.values(agents).filter(s => s === 'completed').length;
  const totalAgents = Object.keys(agents).length || 1;

  // 获取状态变化的动画类型
  const getChangeAnimation = (agentName: string, status: string) => {
    const change = statusHistory.find(h => h.agent === agentName && h.to === status);
    if (!change) return '';
    if (change.from === 'idle' && change.to === 'running') return 'slide-in';
    if (change.from === 'running' && change.to === 'completed') return 'pop-complete';
    return '';
  };

  return (
    <div className="bg-white border border-gray-200 rounded-lg p-4 shadow-sm">
      {/* 头部 */}
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm font-semibold text-gray-700 flex items-center gap-2">
          🤖 Agent 状态
          {runningCount > 0 && (
            <span className="inline-flex items-center gap-1 text-xs bg-yellow-100 text-yellow-700 px-2 py-0.5 rounded-full animate-pulse">
              <span className="w-1.5 h-1.5 bg-yellow-500 rounded-full animate-ping" />
              {runningCount} 个执行中
            </span>
          )}
        </h3>
        <div className="flex items-center gap-2">
          <span className="text-xs text-gray-400">{lastUpdated}</span>
          <button
            onClick={fetchStatus}
            className="text-xs text-blue-500 hover:text-blue-600 transition-colors"
            disabled={loading}
          >
            {loading ? '⏳' : '🔄'}
          </button>
        </div>
      </div>

      {/* Agent 列表 - 带高亮动画 */}
      <div className="space-y-2">
        {Object.entries(agents).map(([name, status]) => {
          const isHighlighted = highlightedAgent === name;
          const bgClass = isHighlighted ? getHighlightBg(status) : getStatusBg(status);
          
          return (
            <div
              key={name}
              className={`
                flex items-center justify-between text-sm px-3 py-2.5 rounded-lg border 
                transition-all duration-500 ease-in-out
                ${bgClass}
                ${isHighlighted ? 'scale-[1.02] shadow-lg' : 'scale-100'}
                ${status === 'running' ? 'animate-pulse' : ''}
              `}
              style={{
                transitionProperty: 'all',
                transitionDuration: '500ms',
              }}
            >
              <span className="font-medium text-gray-700 flex items-center gap-2">
                {name}
                {isHighlighted && status === 'completed' && (
                  <span className="text-sm text-green-500 animate-bounce">✓</span>
                )}
                {isHighlighted && status === 'running' && (
                  <span className="text-sm text-yellow-500 animate-spin">⟳</span>
                )}
                {isHighlighted && status === 'idle' && (
                  <span className="text-sm text-gray-400">-</span>
                )}
                {isHighlighted && status === 'failed' && (
                  <span className="text-sm text-red-500 animate-pulse">✗</span>
                )}
              </span>
              <div className="flex items-center gap-2">
                <span className={`
                  w-2.5 h-2.5 rounded-full 
                  ${getStatusColor(status)} 
                  transition-all duration-500
                  ${isHighlighted ? 'scale-150' : 'scale-100'}
                `} />
                <span className={`
                  text-xs min-w-[68px] transition-all duration-500
                  ${isHighlighted ? 'font-semibold' : 'text-gray-500'}
                `}>
                  {getStatusText(status)}
                </span>
              </div>
            </div>
          );
        })}
      </div>

      {/* 进度条 */}
      {Object.keys(agents).length > 0 && (
        <div className="mt-3">
          <div className="flex justify-between text-xs text-gray-400 mb-1">
            <span>执行进度</span>
            <span>{completedCount}/{totalAgents}</span>
          </div>
          <div className="w-full bg-gray-200 rounded-full h-2 overflow-hidden">
            <div
              className="h-2 rounded-full transition-all duration-1000 ease-out"
              style={{
                width: `${(completedCount / totalAgents) * 100}%`,
                background: runningCount > 0 
                  ? 'linear-gradient(90deg, #fbbf24, #f59e0b)' 
                  : completedCount === totalAgents 
                    ? 'linear-gradient(90deg, #34d399, #10b981)'
                    : 'linear-gradient(90deg, #60a5fa, #3b82f6)'
              }}
            />
          </div>
        </div>
      )}

      {/* 状态变化历史 */}
      {statusHistory.length > 0 && (
        <div className="mt-3 pt-2 border-t border-gray-100">
          <p className="text-xs text-gray-400 mb-1">📋 状态变化</p>
          <div className="flex flex-wrap gap-1">
            {statusHistory.slice(-5).map((item, idx) => (
              <span
                key={idx}
                className={`text-xs px-2 py-0.5 rounded transition-all duration-300 ${
                  item.to === 'running' 
                    ? 'bg-yellow-100 text-yellow-700 animate-pulse' 
                    : item.to === 'completed'
                    ? 'bg-green-100 text-green-700'
                    : item.to === 'failed'
                    ? 'bg-red-100 text-red-700'
                    : 'bg-gray-100 text-gray-600'
                }`}
              >
                {item.agent}: {item.from} → {item.to}
              </span>
            ))}
          </div>
        </div>
      )}

      {Object.keys(agents).length === 0 && (
        <p className="text-xs text-gray-400">等待 Agent 初始化...</p>
      )}

      {/* CSS 动画 */}
      <style jsx>{`
        @keyframes slide-in {
          from {
            opacity: 0;
            transform: translateX(-10px);
          }
          to {
            opacity: 1;
            transform: translateX(0);
          }
        }
        @keyframes pop-complete {
          0% { transform: scale(1); }
          50% { transform: scale(1.08); }
          100% { transform: scale(1); }
        }
        .slide-in {
          animation: slide-in 0.3s ease-out;
        }
        .pop-complete {
          animation: pop-complete 0.5s ease-in-out;
        }
      `}</style>
    </div>
  );
}