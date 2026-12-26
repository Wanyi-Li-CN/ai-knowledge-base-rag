'use client';

import { useState, useRef, useEffect } from 'react';
import {
  chat,
  uploadFiles,
  getAgentStatus,
  listDocuments,
  deleteDocument,
  getSuggestedQuestions,
  getMetrics,
  KnowledgeDocument,
  ChatSource,
  ChatResponse,
  RuntimeMetrics,
} from '@/lib/api';
import AgentStatus from '@/components/AgentStatus';

type WorkMode = 'qa' | 'compliance' | 'compare';

interface Message {
  role: 'user' | 'assistant';
  content: string;
  sources?: ChatSource[];
  followUps?: string[];
  insights?: Pick<ChatResponse, 'claim_cards' | 'conflicts' | 'knowledge_gaps' | 'compliance' | 'mode'>;
}

interface AgentStatusData {
  [key: string]: string;
}

interface ChatSession {
  id: string;
  title: string;
  updatedAt: string;
  mode: WorkMode;
  messages: Message[];
}

const MODE_STEPS: Record<WorkMode, Array<{ id: string; label: string; agent: string }>> = {
  qa: [
    { id: 'retrieve', label: '检索知识库', agent: 'RetrieverAgent' },
    { id: 'generate', label: '生成回答', agent: 'QAAgent' },
    { id: 'verify', label: '核对依据', agent: 'HallucinationDetector' },
    { id: 'conflict', label: '检查冲突', agent: 'ConflictAgent' },
  ],
  compliance: [
    { id: 'retrieve', label: '检索制度依据', agent: 'RetrieverAgent' },
    { id: 'check', label: '核对说法', agent: 'ComplianceAgent' },
    { id: 'verify', label: '核对依据', agent: 'HallucinationDetector' },
    { id: 'conflict', label: '检查冲突', agent: 'ConflictAgent' },
  ],
  compare: [
    { id: 'compare', label: '对比文档', agent: 'CompareAgent' },
    { id: 'conflict', label: '检查冲突', agent: 'ConflictAgent' },
  ],
};

const STORAGE_KEY = 'knowledge-base-chat';
const HISTORY_KEY = 'knowledge-base-history';
const ACTIVE_KEY = 'knowledge-base-active-session';

function sessionTitle(messages: Message[]) {
  const firstUser = messages.find((item) => item.role === 'user' && item.content.trim());
  if (!firstUser) return '新对话';
  return firstUser.content.trim().slice(0, 28);
}

function cleanMessages(messages: Message[]) {
  return messages.filter((item) => !item.content.includes('正在执行 Agent 协同'));
}

function renderAnswer(content: string, sources: ChatSource[] | undefined, onCite: (citeId: number) => void) {
  const parts = content.split(/(\[\d+\])/g);
  return parts.map((part, index) => {
    const match = part.match(/^\[(\d+)\]$/);
    if (!match) {
      return <span key={index}>{part}</span>;
    }
    const citeId = Number(match[1]);
    const exists = sources?.some((item) => (item.cite_id || 0) === citeId);
    if (!exists) {
      return <span key={index}>{part}</span>;
    }
    return (
      <button
        key={index}
        type="button"
        onClick={() => onCite(citeId)}
        className="mx-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-[#0071e3]/10 px-1.5 text-[11px] font-medium text-[#0071e3]"
      >
        {citeId}
      </button>
    );
  });
}

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadStatus, setUploadStatus] = useState<string>('');
  const [agentStatus, setAgentStatus] = useState<AgentStatusData>({});
  const [activeStep, setActiveStep] = useState<number>(-1);
  const [stepStatus, setStepStatus] = useState<'idle' | 'running' | 'done'>('idle');
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([]);
  const [selectedDocs, setSelectedDocs] = useState<string[]>([]);
  const [mode, setMode] = useState<WorkMode>('qa');
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [metrics, setMetrics] = useState<RuntimeMetrics | null>(null);
  const [activeCite, setActiveCite] = useState<string>('');
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string>('');
  const [historyReady, setHistoryReady] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const intervalRef = useRef<NodeJS.Timeout | null>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  useEffect(() => {
    try {
      const rawHistory = localStorage.getItem(HISTORY_KEY);
      let loaded: ChatSession[] = rawHistory ? JSON.parse(rawHistory) : [];
      if (!Array.isArray(loaded)) loaded = [];

      if (loaded.length === 0) {
        const rawLegacy = localStorage.getItem(STORAGE_KEY);
        if (rawLegacy) {
          const legacy = JSON.parse(rawLegacy);
          if (Array.isArray(legacy) && legacy.length > 0) {
            loaded = [{
              id: `session-${Date.now()}`,
              title: sessionTitle(legacy),
              updatedAt: new Date().toISOString(),
              mode: 'qa',
              messages: legacy,
            }];
          }
        }
      }

      const savedActive = localStorage.getItem(ACTIVE_KEY);
      const current = loaded.find((item) => item.id === savedActive) || loaded[0];
      setSessions(loaded);
      if (current) {
        setActiveSessionId(current.id);
        setMessages(current.messages || []);
        setMode(current.mode || 'qa');
      } else {
        const id = `session-${Date.now()}`;
        setActiveSessionId(id);
        setSessions([{
          id,
          title: '新对话',
          updatedAt: new Date().toISOString(),
          mode: 'qa',
          messages: [],
        }]);
      }
    } catch {
      const id = `session-${Date.now()}`;
      setActiveSessionId(id);
      setSessions([{
        id,
        title: '新对话',
        updatedAt: new Date().toISOString(),
        mode: 'qa',
        messages: [],
      }]);
    } finally {
      setHistoryReady(true);
    }
  }, []);

  useEffect(() => {
    if (!historyReady || !activeSessionId) return;
    const cleaned = cleanMessages(messages);
    setSessions((prev) => {
      const next = prev.map((item) => (
        item.id === activeSessionId
          ? {
              ...item,
              title: sessionTitle(cleaned),
              updatedAt: new Date().toISOString(),
              mode,
              messages: cleaned,
            }
          : item
      ));
      localStorage.setItem(HISTORY_KEY, JSON.stringify(next));
      localStorage.setItem(ACTIVE_KEY, activeSessionId);
      localStorage.setItem(STORAGE_KEY, JSON.stringify(cleaned));
      return next;
    });
  }, [messages, mode, activeSessionId, historyReady]);

  const refreshDocuments = async () => {
    try {
      const data = await listDocuments();
      setDocuments(data.documents || []);
    } catch (error) {
      console.error('获取文档列表失败:', error);
    }
  };

  const refreshSuggestions = async () => {
    try {
      const data = await getSuggestedQuestions();
      setSuggestions(data.questions || []);
    } catch (error) {
      console.error('获取推荐问题失败:', error);
    }
  };

  const refreshMetrics = async () => {
    try {
      setMetrics(await getMetrics());
    } catch (error) {
      console.error('获取运行指标失败:', error);
    }
  };

  useEffect(() => {
    refreshDocuments();
    refreshSuggestions();
    refreshMetrics();
  }, []);

  const pollAgentStatus = () => {
    if (intervalRef.current) {
      clearInterval(intervalRef.current);
    }

    intervalRef.current = setInterval(async () => {
      try {
        const data = await getAgentStatus();
        const agents = data.agents || {};
        setAgentStatus(agents);

        let completedCount = 0;
        MODE_STEPS[mode].forEach((step) => {
          if (agents[step.agent] === 'completed') {
            completedCount++;
          }
        });

        const runningIndex = MODE_STEPS[mode].findIndex(step => agents[step.agent] === 'running');
        if (runningIndex !== -1) {
          setActiveStep(runningIndex);
          setStepStatus('running');
        } else if (completedCount === MODE_STEPS[mode].length) {
          setActiveStep(MODE_STEPS[mode].length - 1);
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
    setUploadStatus('正在上传');

    try {
      const result = await uploadFiles(files);
      const count = result.files?.length || 0;
      setUploadStatus(`已上传 ${count} 个文件，正在解析并生成摘要`);
      for (let i = 0; i < 8; i++) {
        await new Promise((resolve) => setTimeout(resolve, 1500));
        await refreshDocuments();
      }
      await refreshSuggestions();

      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }

      setMessages((prev) => [
        ...prev.filter(msg => !msg.content.startsWith('已上传')),
        { role: 'assistant', content: `已上传 ${count} 个文件，知识库已更新。` },
      ]);
    } catch (error) {
      setUploadStatus('上传失败，请检查后端服务');
      console.error('上传失败:', error);
    } finally {
      setUploading(false);
      setTimeout(() => setUploadStatus(''), 4000);
    }
  };

  const ask = async (question: string) => {
    if (!question.trim() || loading) return;

    const userMessage = question.trim();
    const history = messages
      .filter((item) => item.content && !item.content.includes('正在执行 Agent 协同'))
      .map((item) => ({ role: item.role, content: item.content }));

    setInput('');
    setMessages(prev => [...prev, { role: 'user', content: userMessage }]);
    setLoading(true);
    setActiveStep(-1);
    setStepStatus('idle');
    setAgentStatus({});
    setMessages(prev => [...prev, {
      role: 'assistant',
      content: '正在执行 Agent 协同\n\n' + MODE_STEPS[mode].map((step) => step.label).join('\n')
    }]);
    pollAgentStatus();

    try {
      if (mode === 'compare' && selectedDocs.length < 2) {
        throw new Error('文档对比需要先勾选至少两份文档');
      }
      const result = await chat(userMessage, history, selectedDocs, mode);
      stopPolling();

      let finalContent = result.answer || '未获取到回答';
      if (result.hallucination_check) {
        const hc = result.hallucination_check;
        const levelMap: { [key: string]: string } = {
          'none': '通过',
          'low': '低风险',
          'medium': '中等风险',
          'high': '高风险'
        };
        finalContent += `\n\n依据核对：${levelMap[hc.level] || '未知'}，评分 ${hc.score}/10`;
        if (hc.action === 'correct') {
          finalContent += `\n已按知识库改写回答`;
        } else if (hc.action === 'reject') {
          finalContent += `\n已拒绝输出无法核验的回答`;
        }
        if (hc.issues && hc.issues.length > 0) {
          finalContent += `\n${hc.issues.slice(0, 2).join('；')}`;
        }
      }
      if (result.compliance?.verdict) {
        const verdictMap = {
          supported: '说法成立',
          contradicted: '说法不成立',
          insufficient: '依据不足',
        };
        finalContent = `${verdictMap[result.compliance.verdict]}\n\n${finalContent}`;
      }

      setMessages(prev => {
        const newMessages = [...prev];
        for (let i = newMessages.length - 1; i >= 0; i--) {
          if (newMessages[i].role === 'assistant' && newMessages[i].content.includes('正在执行 Agent 协同')) {
            newMessages[i] = {
              role: 'assistant',
              content: finalContent,
              sources: result.sources || [],
              followUps: result.follow_ups || [],
              insights: {
                claim_cards: result.claim_cards,
                conflicts: result.conflicts,
                knowledge_gaps: result.knowledge_gaps,
                compliance: result.compliance,
                mode: result.mode,
              },
            };
            break;
          }
        }
        return newMessages;
      });

      if (result.agent_status) {
        setAgentStatus(result.agent_status);
      }
      refreshMetrics();
    } catch (error) {
      stopPolling();
      const reason = error instanceof Error ? error.message : '未知错误';
      setMessages(prev => {
        const newMessages = [...prev];
        for (let i = newMessages.length - 1; i >= 0; i--) {
          if (newMessages[i].role === 'assistant' && newMessages[i].content.includes('正在执行 Agent 协同')) {
            newMessages[i] = { role: 'assistant', content: `问答失败：${reason}` };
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

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await ask(input);
  };

  const toggleDocument = (filename: string) => {
    setSelectedDocs((prev) => (
      prev.includes(filename) ? prev.filter((item) => item !== filename) : [...prev, filename]
    ));
  };

  const handleDelete = async (filename: string) => {
    try {
      await deleteDocument(filename);
      setSelectedDocs((prev) => prev.filter((item) => item !== filename));
      await refreshDocuments();
      await refreshSuggestions();
    } catch (error) {
      console.error('删除失败:', error);
    }
  };

  const isStepMessage = (content: string) => content.includes('正在执行 Agent 协同');

  const startNewSession = () => {
    const id = `session-${Date.now()}`;
    setSessions((prev) => {
      const next = [
        {
          id,
          title: '新对话',
          updatedAt: new Date().toISOString(),
          mode,
          messages: [],
        },
        ...prev.filter((item) => item.messages.length > 0 || item.id === activeSessionId),
      ].filter((item, index, list) => item.messages.length > 0 || index === 0 || list.findIndex((other) => other.id === item.id) === index);
      localStorage.setItem(HISTORY_KEY, JSON.stringify(next.filter((item) => item.messages.length > 0 || item.id === id)));
      return next.filter((item) => item.messages.length > 0 || item.id === id);
    });
    setActiveSessionId(id);
    setMessages([]);
    localStorage.setItem(ACTIVE_KEY, id);
    localStorage.removeItem(STORAGE_KEY);
  };

  const openSession = (session: ChatSession) => {
    if (loading || session.id === activeSessionId) return;
    setActiveSessionId(session.id);
    setMessages(session.messages || []);
    setMode(session.mode || 'qa');
    localStorage.setItem(ACTIVE_KEY, session.id);
  };

  const removeSession = (sessionId: string) => {
    setSessions((prev) => {
      const next = prev.filter((item) => item.id !== sessionId);
      localStorage.setItem(HISTORY_KEY, JSON.stringify(next));
      if (sessionId === activeSessionId) {
        const fallback = next[0];
        if (fallback) {
          setActiveSessionId(fallback.id);
          setMessages(fallback.messages || []);
          setMode(fallback.mode || 'qa');
          localStorage.setItem(ACTIVE_KEY, fallback.id);
        } else {
          const id = `session-${Date.now()}`;
          setActiveSessionId(id);
          setMessages([]);
          localStorage.setItem(ACTIVE_KEY, id);
        }
      }
      return next;
    });
  };

  const historyItems = sessions
    .filter((item) => item.messages.length > 0 || item.id === activeSessionId)
    .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));

  return (
    <div className="flex h-dvh flex-col bg-[#f5f5f7] text-[#1d1d1f]">
      <header className="sticky top-0 z-10 border-b border-black/5 bg-[#f5f5f7]/80 px-6 py-4 backdrop-blur-xl">
        <div className="mx-auto flex max-w-[1400px] items-center justify-between gap-3">
          <div>
            <h1 className="text-[22px] font-semibold tracking-tight">知识库</h1>
            <p className="mt-0.5 text-[13px] text-[#6e6e73]">
              {mode === 'compliance'
                ? '粘贴一条说法，按知识库判断是否成立'
                : mode === 'compare'
                  ? '勾选两份文档后对比差异'
                  : selectedDocs.length > 0
                    ? `正在询问已选的 ${selectedDocs.length} 份文档`
                    : '基于你的文档回答问题'}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <div className="flex rounded-full bg-white p-1 ring-1 ring-black/5">
              {([
                ['qa', '问答'],
                ['compliance', '合规核对'],
                ['compare', '文档对比'],
              ] as Array<[WorkMode, string]>).map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  onClick={() => setMode(value)}
                  className={`rounded-full px-3 py-1.5 text-[12px] ${
                    mode === value ? 'bg-[#1d1d1f] text-white' : 'text-[#6e6e73]'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
            <button
              onClick={startNewSession}
              className="rounded-full px-4 py-2 text-[13px] font-medium text-[#1d1d1f] ring-1 ring-black/10 hover:bg-white"
            >
              新对话
            </button>
            <button
              onClick={() => fileInputRef.current?.click()}
              disabled={uploading}
              className={`rounded-full px-4 py-2 text-[13px] font-medium transition-colors ${
                uploading ? 'bg-[#e8e8ed] text-[#86868b]' : 'bg-[#1d1d1f] text-white hover:bg-black'
              }`}
            >
              {uploading ? '上传中' : '上传文档'}
            </button>
          </div>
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

      {uploadStatus && (
        <div className={`px-6 py-2 text-center text-[13px] ${
          uploadStatus.includes('失败') ? 'text-[#ff3b30]' : 'text-[#6e6e73]'
        }`}>
          {uploadStatus}
        </div>
      )}

      <div className="mx-auto flex min-h-0 w-full max-w-[1400px] flex-1 overflow-hidden">
        <aside className="hidden w-[240px] shrink-0 overflow-y-auto px-4 py-6 lg:block">
          <section className="rounded-[22px] bg-white/80 p-4 shadow-[0_1px_2px_rgba(0,0,0,0.04)] ring-1 ring-black/5">
            <div className="mb-3 flex items-end justify-between">
              <div>
                <h3 className="text-[15px] font-semibold tracking-tight">历史记录</h3>
                <p className="mt-0.5 text-[12px] text-[#6e6e73]">{historyItems.length} 条对话</p>
              </div>
            </div>
            {historyItems.length === 0 ? (
              <p className="text-[12px] text-[#86868b]">还没有历史记录</p>
            ) : (
              <div className="space-y-2">
                {historyItems.map((session) => (
                  <div
                    key={session.id}
                    className={`rounded-2xl px-3 py-2.5 ${
                      session.id === activeSessionId ? 'bg-[#0071e3]/10 ring-1 ring-[#0071e3]/20' : 'bg-[#f5f5f7]'
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => openSession(session)}
                      className="w-full text-left"
                    >
                      <p className="line-clamp-2 text-[12px] leading-5 text-[#1d1d1f]">{session.title}</p>
                      <p className="mt-1 text-[11px] text-[#6e6e73]">
                        {session.mode === 'compliance' ? '合规核对' : session.mode === 'compare' ? '文档对比' : '问答'}
                        {' · '}
                        {new Date(session.updatedAt).toLocaleString('zh-CN', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' })}
                      </p>
                    </button>
                    <button
                      type="button"
                      onClick={() => removeSession(session.id)}
                      className="mt-1 text-[11px] text-[#ff3b30]"
                    >
                      删除
                    </button>
                  </div>
                ))}
              </div>
            )}
          </section>
        </aside>
        <div className="flex-1 overflow-y-auto px-5 py-8">
          {messages.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center text-center">
              <p className="text-[32px] font-semibold tracking-tight">
                {mode === 'compliance' ? '核对一条说法' : mode === 'compare' ? '对比两份文档' : '问你的文档'}
              </p>
              <p className="mt-3 max-w-md text-[15px] leading-6 text-[#6e6e73]">
                {mode === 'compliance'
                  ? '输入报销描述或制度说法，系统会按知识库判断成立、不成立或依据不足。'
                  : mode === 'compare'
                    ? '先在资料库勾选两份文档，再输入想对比的问题。'
                    : '上传 PDF、Word 或文本后，直接提问。可勾选资料库中的文档，只在选定范围内检索。'}
              </p>
              <div className="mt-4 flex rounded-full bg-white p-1 ring-1 ring-black/5 md:hidden">
                {([
                  ['qa', '问答'],
                  ['compliance', '合规核对'],
                  ['compare', '文档对比'],
                ] as Array<[WorkMode, string]>).map(([value, label]) => (
                  <button
                    key={value}
                    type="button"
                    onClick={() => setMode(value)}
                    className={`rounded-full px-3 py-1.5 text-[12px] ${
                      mode === value ? 'bg-[#1d1d1f] text-white' : 'text-[#6e6e73]'
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
              {suggestions.length > 0 && (
                <div className="mt-6 flex max-w-xl flex-wrap justify-center gap-2">
                  {suggestions.map((question) => (
                    <button
                      key={question}
                      type="button"
                      onClick={() => ask(question)}
                      className="rounded-full bg-white px-3 py-2 text-left text-[12px] leading-5 text-[#1d1d1f] ring-1 ring-black/5 hover:bg-[#fbfbfd]"
                    >
                      {question}
                    </button>
                  ))}
                </div>
              )}
            </div>
          ) : (
            messages.map((msg, idx) => {
              const isStepMsg = msg.role === 'assistant' && isStepMessage(msg.content);
              return (
                <div key={idx} className={`mb-4 flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                  <div
                    className={`max-w-[78%] px-4 py-3 text-[15px] leading-6 ${
                      msg.role === 'user'
                        ? 'rounded-[20px] rounded-br-md bg-[#0071e3] text-white'
                        : 'rounded-[20px] rounded-bl-md bg-white text-[#1d1d1f] shadow-[0_1px_2px_rgba(0,0,0,0.04)] ring-1 ring-black/5'
                    }`}
                  >
                    {isStepMsg ? (
                      <div>
                        <p className="mb-3 text-[13px] text-[#6e6e73]">正在查找并核对</p>
                        <div className="space-y-2">
                          {MODE_STEPS[mode].map((step, stepIdx) => {
                            const done = stepIdx < activeStep || (stepIdx === MODE_STEPS[mode].length - 1 && stepStatus === 'done');
                            const running = stepIdx === activeStep && stepStatus === 'running';
                            return (
                              <div key={stepIdx} className={`flex items-center gap-2 text-[13px] ${running ? 'text-[#1d1d1f]' : done ? 'text-[#6e6e73]' : 'text-[#aeaeb2]'}`}>
                                <span className={`h-1.5 w-1.5 rounded-full ${running ? 'animate-pulse bg-[#0071e3]' : done ? 'bg-[#34c759]' : 'bg-[#d2d2d7]'}`} />
                                <span>{step.label}</span>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    ) : (
                      <div>
                        <p className="whitespace-pre-wrap">
                          {msg.role === 'assistant'
                            ? renderAnswer(msg.content, msg.sources, (citeId) => setActiveCite(`${idx}-${citeId}`))
                            : msg.content}
                        </p>
                        {msg.sources && msg.sources.length > 0 && (
                          <div className="mt-3 space-y-2 border-t border-black/5 pt-3">
                            <p className="text-[12px] text-[#6e6e73]">引用</p>
                            {msg.sources.map((source, sourceIdx) => {
                              const citeId = source.cite_id || sourceIdx + 1;
                              const highlighted = activeCite === `${idx}-${citeId}`;
                              return (
                                <div
                                  key={sourceIdx}
                                  id={`cite-${idx}-${citeId}`}
                                  className={`rounded-2xl px-3 py-2 text-[12px] leading-5 ${
                                    highlighted ? 'bg-[#0071e3]/10 text-[#1d1d1f] ring-1 ring-[#0071e3]/30' : 'bg-[#f5f5f7] text-[#6e6e73]'
                                  }`}
                                >
                                  <div className="mb-1 flex justify-between gap-2 text-[#1d1d1f]">
                                    <span className="font-medium">[{citeId}] {source.source}</span>
                                    {typeof source.score === 'number' && (
                                      <span className="text-[#6e6e73]">{source.score.toFixed(2)}</span>
                                    )}
                                  </div>
                                  <p className="whitespace-pre-wrap">{source.full_content || source.content}</p>
                                </div>
                              );
                            })}
                          </div>
                        )}
                        {msg.insights && (
                          <div className="mt-3 space-y-2 border-t border-black/5 pt-3">
                            {msg.insights.claim_cards && msg.insights.claim_cards.length > 0 && (
                              <div>
                                <p className="mb-2 text-[12px] text-[#6e6e73]">主张与依据</p>
                                <div className="space-y-2">
                                  {msg.insights.claim_cards.map((card, cardIdx) => (
                                    <div key={cardIdx} className="rounded-2xl bg-[#f5f5f7] px-3 py-2 text-[12px] leading-5">
                                      <p className="text-[#1d1d1f]">{card.claim}</p>
                                      <p className="mt-1 text-[#6e6e73]">
                                        {card.status === 'supported' ? '有原文依据' : '依据偏弱'}
                                        {card.source ? ` · ${card.source}` : ''}
                                        {card.cite_id ? ` [${card.cite_id}]` : ''}
                                      </p>
                                    </div>
                                  ))}
                                </div>
                              </div>
                            )}
                            {msg.insights.conflicts && msg.insights.conflicts.length > 0 && (
                              <div className="rounded-2xl bg-[#fff4e5] px-3 py-2 text-[12px] leading-5 text-[#1d1d1f]">
                                <p className="font-medium">发现文档说法不一致</p>
                                {msg.insights.conflicts.map((item, conflictIdx) => (
                                  <p key={conflictIdx} className="mt-1 text-[#6e6e73]">{item.summary}</p>
                                ))}
                              </div>
                            )}
                            {msg.insights.knowledge_gaps && msg.insights.knowledge_gaps.length > 0 && (
                              <div className="rounded-2xl bg-[#f5f5f7] px-3 py-2 text-[12px] leading-5 text-[#6e6e73]">
                                <p className="font-medium text-[#1d1d1f]">知识缺口</p>
                                {msg.insights.knowledge_gaps.map((item) => (
                                  <p key={item} className="mt-1">{item}</p>
                                ))}
                              </div>
                            )}
                          </div>
                        )}
                        {msg.followUps && msg.followUps.length > 0 && (
                          <div className="mt-3 flex flex-wrap gap-2">
                            {msg.followUps.map((item) => (
                              <button
                                key={item}
                                type="button"
                                onClick={() => ask(item)}
                                className="rounded-full bg-[#f5f5f7] px-3 py-1.5 text-[12px] text-[#1d1d1f] hover:bg-[#ececf0]"
                              >
                                {item}
                              </button>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              );
            })
          )}
          <div ref={messagesEndRef} />
        </div>

        <aside className="hidden w-[300px] shrink-0 space-y-4 overflow-y-auto px-4 py-6 lg:block">
          <AgentStatus externalStatus={agentStatus} />
          <section className="rounded-[22px] bg-white/80 p-4 shadow-[0_1px_2px_rgba(0,0,0,0.04)] ring-1 ring-black/5">
            <div className="mb-3 flex items-end justify-between">
              <div>
                <h3 className="text-[15px] font-semibold tracking-tight">资料库</h3>
                <p className="mt-0.5 text-[12px] text-[#6e6e73]">
                  {selectedDocs.length > 0 ? `已选 ${selectedDocs.length} 份` : `${documents.length} 份文档`}
                </p>
              </div>
              {selectedDocs.length > 0 && (
                <button
                  type="button"
                  onClick={() => setSelectedDocs([])}
                  className="text-[12px] text-[#0071e3]"
                >
                  查看全部
                </button>
              )}
            </div>
            {documents.length === 0 ? (
              <p className="text-[12px] text-[#86868b]">还没有文档</p>
            ) : (
              <div className="overflow-hidden rounded-2xl bg-[#f5f5f7]">
                {documents.map((doc, index) => (
                  <div key={doc.filename} className={`px-3 py-2.5 ${index < documents.length - 1 ? 'border-b border-black/5' : ''}`}>
                    <div className="flex items-start gap-2">
                      <input
                        type="checkbox"
                        checked={selectedDocs.includes(doc.filename)}
                        onChange={() => toggleDocument(doc.filename)}
                        className="mt-1"
                      />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-start justify-between gap-2">
                          <span className="break-all text-[12px] text-[#1d1d1f]">{doc.filename}</span>
                          <span className="shrink-0 text-[11px] text-[#6e6e73]">
                            {doc.status === 'ready' ? '可用' : doc.status === 'processing' ? '处理中' : doc.status === 'failed' ? '失败' : doc.status}
                          </span>
                        </div>
                        {doc.summary && <p className="mt-1 text-[12px] leading-5 text-[#6e6e73]">{doc.summary}</p>}
                        <button
                          type="button"
                          onClick={() => handleDelete(doc.filename)}
                          className="mt-1 text-[11px] text-[#ff3b30]"
                        >
                          删除
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
          <section className="rounded-[22px] bg-white/80 p-4 shadow-[0_1px_2px_rgba(0,0,0,0.04)] ring-1 ring-black/5">
            <h3 className="text-[15px] font-semibold tracking-tight">运行情况</h3>
            <p className="mt-0.5 mb-3 text-[12px] text-[#6e6e73]">本次启动后的问答统计</p>
            <div className="grid grid-cols-2 gap-2 text-[12px]">
              <div className="rounded-2xl bg-[#f5f5f7] px-3 py-2">
                <p className="text-[#6e6e73]">提问次数</p>
                <p className="mt-1 text-[16px] font-semibold">{metrics?.total_queries ?? 0}</p>
              </div>
              <div className="rounded-2xl bg-[#f5f5f7] px-3 py-2">
                <p className="text-[#6e6e73]">平均耗时</p>
                <p className="mt-1 text-[16px] font-semibold">{metrics ? `${(metrics.avg_latency_ms / 1000).toFixed(1)}s` : '0.0s'}</p>
              </div>
              <div className="rounded-2xl bg-[#f5f5f7] px-3 py-2">
                <p className="text-[#6e6e73]">核对通过</p>
                <p className="mt-1 text-[16px] font-semibold">{metrics?.actions.pass ?? 0}</p>
              </div>
              <div className="rounded-2xl bg-[#f5f5f7] px-3 py-2">
                <p className="text-[#6e6e73]">改写或拒答</p>
                <p className="mt-1 text-[16px] font-semibold">{(metrics?.actions.correct ?? 0) + (metrics?.actions.reject ?? 0)}</p>
              </div>
            </div>
          </section>
        </aside>
      </div>

      <div className="border-t border-black/5 bg-[#f5f5f7]/80 px-4 py-3 backdrop-blur-xl lg:hidden">
        <details className="text-[13px] text-[#6e6e73]">
          <summary className="cursor-pointer">历史记录</summary>
          <div className="mt-2 space-y-2">
            {historyItems.map((session) => (
              <button
                key={session.id}
                type="button"
                onClick={() => openSession(session)}
                className={`block w-full rounded-2xl px-3 py-2 text-left ${
                  session.id === activeSessionId ? 'bg-[#0071e3]/10' : 'bg-white'
                }`}
              >
                {session.title}
              </button>
            ))}
          </div>
        </details>
        <details className="mt-2 text-[13px] text-[#6e6e73]">
          <summary className="cursor-pointer">处理进度</summary>
          <div className="mt-2">
            <AgentStatus externalStatus={agentStatus} />
          </div>
        </details>
      </div>

      <div className="px-4 pb-5 pt-2">
        <form onSubmit={handleSubmit} className="mx-auto flex max-w-3xl items-center gap-2 rounded-full bg-white p-1.5 shadow-[0_8px_30px_rgba(0,0,0,0.06)] ring-1 ring-black/5">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={
              mode === 'compliance'
                ? '例如：上海出差住宿 600 元可以全额报销'
                : mode === 'compare'
                  ? '例如：两份制度的住宿标准是否一致'
                  : selectedDocs.length > 0
                    ? '询问已选文档'
                    : '询问知识库'
            }
            className="flex-1 bg-transparent px-4 py-2.5 text-[15px] text-[#1d1d1f] outline-none placeholder:text-[#86868b]"
            disabled={loading}
          />
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className={`rounded-full px-4 py-2 text-[13px] font-medium ${
              loading || !input.trim() ? 'bg-[#e8e8ed] text-[#86868b]' : 'bg-[#0071e3] text-white hover:bg-[#0077ed]'
            }`}
          >
            {loading ? '回答中' : '发送'}
          </button>
        </form>
      </div>
    </div>
  );
}
