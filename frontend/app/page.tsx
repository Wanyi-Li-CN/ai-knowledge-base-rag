'use client';

import { useState, useRef, useEffect } from 'react';
import { chat, uploadFiles, getAgentStatus } from '@/lib/api';
import AgentStatus from '@/components/AgentStatus';

interface Message {
  role: 'user' | 'assistant';
  content: string;
}

interface AgentStatusData {
  [key: string]: string;
}

// 执行步骤定义
const EXECUTION_STEPS = [
  { id: 'retrieve', label: '🔍 检索知识库', agent: 'RetrieverAgent' },
  { id: 'generate', label: '💬 生成回答', agent: 'QAAgent' },
  { id: 'verify', label: '🛡️ 幻觉检测', agent: 'HallucinationDetector' },
];

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadStatus, setUploadStatus] = useState<string>('');
  const [uploadedCount, setUploadedCount] = useState(0);
  const [agentStatus, setAgentStatus] = useState<AgentStatusData>({});
  const [activeStep, setActiveStep] = useState<number>(-1);
  const [stepStatus, setStepStatus] = useState<'idle' | 'running' | 'done'>('idle');
  const fileInputRef = useRef<HTMLInputElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const intervalRef = useRef<NodeJS.Timeout | null>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  // 轮询 Agent 状态
  const pollAgentStatus = () => {
    if (intervalRef.current) {
      clearInterval(intervalRef.current);
    }
    
    intervalRef.current = setInterval(async () => {
      try {
        const data = await getAgentStatus();
        const agents = data.agents || {};
        setAgentStatus(agents);
        
        // 根据 Agent 状态更新步骤
        let completedCount = 0;
        EXECUTION_STEPS.forEach((step) => {
          if (agents[step.agent] === 'completed') {
            completedCount++;
          }
        });
        
        // 更新当前激活的步骤
        const runningIndex = EXECUTION_STEPS.findIndex(step => agents[step.agent] === 'running');
        if (runningIndex !== -1) {
          setActiveStep(runningIndex);
          setStepStatus('running');
        } else if (completedCount === EXECUTION_STEPS.length) {
          setActiveStep(EXECUTION_STEPS.length - 1);
          setStepStatus('done');
          if (intervalRef.current) {
            clearInterval(intervalRef.current);
            intervalRef.current = null;
          }
        }
      } catch (error) {
        // 静默处理
      }
    }, 500);
  };

  // 停止轮询
  const stopPolling = () => {
    if (intervalRef.current) {
      clearInterval(intervalRef.current);
      intervalRef.current = null;
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;

    setUploading(true);
    setUploadStatus('⏳ 上传中...');

    try {
      const result = await uploadFiles(files);
      const count = result.files?.length || 0;
      const newTotal = uploadedCount + count;
      setUploadedCount(newTotal);
      
      setUploadStatus(`✅ 成功上传 ${count} 个文件（共 ${newTotal} 个文件已入库）`);

      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }

      const filteredMessages = messages.filter(msg => !msg.content.startsWith('📄'));
      setMessages([
        ...filteredMessages,
        {
          role: 'assistant',
          content: `📄 已上传 ${newTotal} 个文件，知识库已更新！`
        }
      ]);
    } catch (error) {
      setUploadStatus('❌ 上传失败，请检查后端服务');
      console.error('上传失败:', error);
    } finally {
      setUploading(false);
      setTimeout(() => setUploadStatus(''), 4000);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || loading) return;

    const userMessage = input.trim();
    setInput('');
    setMessages(prev => [...prev, { role: 'user', content: userMessage }]);
    setLoading(true);
    
    // 重置状态
    setActiveStep(-1);
    setStepStatus('idle');
    setAgentStatus({});
    
    // 添加执行中消息（带步骤）
    setMessages(prev => [...prev, { 
      role: 'assistant', 
      content: '🔄 **正在执行 Agent 协同...**\n\n' + 
        EXECUTION_STEPS.map((step) => `⏸️ ${step.label}`).join('\n')
    }]);

    // 开始轮询 Agent 状态
    pollAgentStatus();

    try {
      const result = await chat(userMessage);
      
      // 停止轮询
      stopPolling();
      
      // 构建最终回答
      let finalContent = result.answer || '未获取到回答';
      
      // 添加幻觉检测摘要
      if (result.hallucination_check) {
        const hc = result.hallucination_check;
        const levelMap: { [key: string]: string } = {
          'none': '✅ 通过',
          'low': '⚠️ 低风险',
          'medium': '⚠️ 中等风险',
          'high': '❌ 高风险'
        };
        const iconMap: { [key: string]: string } = {
          'none': '✅',
          'low': '⚠️',
          'medium': '⚠️',
          'high': '❌'
        };
        finalContent += `\n\n---\n🛡️ **幻觉检测**: ${iconMap[hc.level] || '✅'} ${levelMap[hc.level] || '未知'} (评分: ${hc.score}/10)`;
        
        if (hc.issues && hc.issues.length > 0) {
          finalContent += `\n📋 检测问题: ${hc.issues.slice(0, 2).join('; ')}`;
        }
      }
      
      // 替换占位消息
      setMessages(prev => {
        const newMessages = [...prev];
        for (let i = newMessages.length - 1; i >= 0; i--) {
          if (newMessages[i].role === 'assistant' && 
              newMessages[i].content.includes('正在执行 Agent 协同')) {
            newMessages[i] = { 
              role: 'assistant', 
              content: finalContent
            };
            break;
          }
        }
        return newMessages;
      });
      
      // 更新 Agent 状态
      if (result.agent_status) {
        setAgentStatus(result.agent_status);
      }
      
    } catch (error) {
      stopPolling();
      setMessages(prev => {
        const newMessages = [...prev];
        for (let i = newMessages.length - 1; i >= 0; i--) {
          if (newMessages[i].role === 'assistant' && 
              newMessages[i].content.includes('正在执行 Agent 协同')) {
            newMessages[i] = { 
              role: 'assistant', 
              content: '❌ 请求失败，请检查后端是否启动' 
            };
            break;
          }
        }
        return newMessages;
      });
    } finally {
      setLoading(false);
      setStepStatus('done');
    }
  };

  // 检查消息是否是步骤消息
  const isStepMessage = (content: string) => {
    return content.includes('正在执行 Agent 协同');
  };

  return (
    <div className="min-h-screen flex flex-col bg-gray-50">
      {/* 头部 */}
      <header className="bg-white border-b border-gray-200 px-6 py-4 shadow-sm flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-gray-800">📚 AI知识库智能问答</h1>
          <p className="text-sm text-gray-500">基于私有知识库的智能问答系统</p>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={() => fileInputRef.current?.click()}
            disabled={uploading}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
              uploading 
                ? 'bg-gray-300 text-gray-500 cursor-not-allowed' 
                : 'bg-green-500 text-white hover:bg-green-600'
            }`}
          >
            {uploading ? '⏳ 上传中...' : '📤 上传文档'}
          </button>
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept=".txt,.pdf,.docx"
            onChange={handleFileUpload}
            className="hidden"
          />
        </div>
      </header>

      {/* 状态提示条 */}
      {uploadStatus && (
        <div className={`px-6 py-2 text-sm text-center ${
          uploadStatus.includes('✅') ? 'bg-green-50 text-green-700' : 
          uploadStatus.includes('❌') ? 'bg-red-50 text-red-700' :
          'bg-blue-50 text-blue-700'
        }`}>
          {uploadStatus}
        </div>
      )}

      {/* 主体：消息列表 + Agent 状态侧边栏 */}
      <div className="flex-1 flex overflow-hidden">
        {/* 消息列表 */}
        <div className="flex-1 overflow-y-auto px-4 py-6 max-w-3xl mx-auto w-full">
          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-gray-400">
              <div className="text-6xl mb-4">🤖</div>
              <p className="text-lg">欢迎使用 AI 知识库问答系统</p>
              <p className="text-sm">点击「上传文档」添加知识库，然后开始提问</p>
            </div>
          ) : (
            messages.map((msg, idx) => {
              const isStepMsg = msg.role === 'assistant' && isStepMessage(msg.content);
              
              return (
                <div
                  key={idx}
                  className={`flex mb-4 ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
                >
                  <div
                    className={`max-w-[80%] rounded-lg px-4 py-3 ${
                      msg.role === 'user'
                        ? 'bg-blue-500 text-white'
                        : 'bg-white border border-gray-200 text-gray-800'
                    }`}
                  >
                    {isStepMsg ? (
                      <div className="whitespace-pre-wrap">
                        <p className="font-medium mb-2">🔄 正在执行 Agent 协同...</p>
                        <div className="space-y-1 text-sm">
                          {EXECUTION_STEPS.map((step, stepIdx) => {
                            let icon = '⏸️';
                            let textColor = 'text-gray-400';
                            if (stepIdx < activeStep || (stepIdx === EXECUTION_STEPS.length - 1 && stepStatus === 'done')) {
                              icon = '✅';
                              textColor = 'text-green-600';
                            } else if (stepIdx === activeStep && stepStatus === 'running') {
                              icon = '🔄';
                              textColor = 'text-blue-600 font-medium';
                            }
                            return (
                              <div key={stepIdx} className={`flex items-center gap-2 ${textColor}`}>
                                <span className="w-5 text-center">{icon}</span>
                                <span>{step.label}</span>
                                {stepIdx === activeStep && stepStatus === 'running' && (
                                  <span className="inline-block w-1.5 h-1.5 bg-blue-500 rounded-full animate-pulse ml-1" />
                                )}
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    ) : (
                      <p className="whitespace-pre-wrap">{msg.content}</p>
                    )}
                  </div>
                </div>
              );
            })
          )}
          {loading && !messages.some(m => m.content.includes('正在执行 Agent 协同')) && (
            <div className="flex justify-start mb-4">
              <div className="bg-white border border-gray-200 rounded-lg px-4 py-3 text-gray-400">
                <span className="inline-block animate-pulse">🤔 思考中...</span>
              </div>
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>

        {/* Agent 状态侧边栏（桌面端） */}
        <div className="w-64 p-4 border-l border-gray-200 bg-gray-50/50 hidden lg:block overflow-y-auto">
          <AgentStatus externalStatus={agentStatus} />
        </div>
      </div>

      {/* Agent 状态折叠面板（移动端） */}
      <div className="lg:hidden px-4 py-2 border-t border-gray-200 bg-white">
        <details className="text-sm">
          <summary className="cursor-pointer text-gray-500 hover:text-gray-700">
            🤖 Agent 状态
          </summary>
          <div className="mt-2">
            <AgentStatus externalStatus={agentStatus} />
          </div>
        </details>
      </div>

      {/* 输入框 */}
      <div className="border-t border-gray-200 bg-white px-4 py-4">
        <form onSubmit={handleSubmit} className="max-w-3xl mx-auto flex gap-3">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="请输入您的问题..."
            className="flex-1 px-4 py-2.5 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent text-gray-900"
            disabled={loading}
          />
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className={`px-6 py-2.5 rounded-lg font-medium transition-colors ${
              loading || !input.trim()
                ? 'bg-gray-300 text-gray-500 cursor-not-allowed'
                : 'bg-blue-500 text-white hover:bg-blue-600'
            }`}
          >
            {loading ? '发送中...' : '发送'}
          </button>
        </form>
      </div>
    </div>
  );
}