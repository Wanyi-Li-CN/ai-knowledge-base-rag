const API_BASE = 'http://localhost:8001/api/v1';

export interface ChatResponse {
  answer: string;
  sources: Array<{
    content: string;
    source: string;
  }>;
  status: string;
  agent_history?: Array<{
    agent: string;
    status: string;
  }>;
  hallucination_check?: {
    is_hallucination: boolean;
    level: 'none' | 'low' | 'medium' | 'high';
    score: number;
    issues: string[];
    suggestions: string[];
    action: 'pass' | 'reject' | 'correct';
    summary: string;
  };
}

export async function chat(question: string): Promise<ChatResponse> {
  const res = await fetch(`${API_BASE}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, knowledge_base_id: null, history: [] }),
  });
  
  if (!res.ok) {
    throw new Error(`API 请求失败: ${res.status}`);
  }
  
  return res.json();
}

export async function uploadFiles(files: FileList) {
  const formData = new FormData();
  for (let i = 0; i < files.length; i++) {
    formData.append('files', files[i]);
  }
  const res = await fetch(`${API_BASE}/documents/upload`, {
    method: 'POST',
    body: formData,
  });
  
  if (!res.ok) {
    throw new Error(`上传失败: ${res.status}`);
  }
  
  return res.json();
}

// 获取 Agent 状态
export async function getAgentStatus() {
  const res = await fetch(`${API_BASE}/agents/status`, {
    method: 'GET',
    headers: { 'Content-Type': 'application/json' },
  });
  
  if (!res.ok) {
    throw new Error(`获取 Agent 状态失败: ${res.status}`);
  }
  
  return res.json();
}