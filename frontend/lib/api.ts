const API_BASE = 'http://localhost:8001/api/v1';

export interface ChatSource {
  content: string;
  source: string;
  score?: number;
  rerank_score?: number;
  chunk_id?: number;
  cite_id?: number;
  full_content?: string;
}

export interface ChatResponse {
  answer: string;
  sources: ChatSource[];
  status: string;
  agent_status?: Record<string, string>;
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
  follow_ups?: string[];
  retrieval?: {
    query?: string;
    vector_hits?: number;
    keyword_hits?: number;
    retrieved_count?: number;
    low_confidence?: boolean;
  };
  latency_ms?: number;
  mode?: 'qa' | 'compliance' | 'compare';
  conflicts?: Array<{
    topic: string;
    subject: string;
    summary: string;
    left_source: string;
    right_source: string;
  }>;
  claim_cards?: Array<{
    claim: string;
    status: 'supported' | 'weak';
    cite_id?: number;
    source?: string;
    evidence?: string;
  }>;
  knowledge_gaps?: string[];
  compliance?: {
    verdict: 'supported' | 'contradicted' | 'insufficient';
    reason: string;
  };
}

export interface ChatHistoryItem {
  role: 'user' | 'assistant';
  content: string;
}

async function readError(res: Response, fallback: string) {
  let detail = fallback;
  try {
    const body = await res.json();
    if (body?.detail) {
      detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
    }
  } catch {
    // 保留默认提示
  }
  return detail;
}

export async function chat(
  question: string,
  history: ChatHistoryItem[] = [],
  documentNames: string[] = [],
  mode: 'qa' | 'compliance' | 'compare' = 'qa',
): Promise<ChatResponse> {
  const res = await fetch(`${API_BASE}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      question,
      knowledge_base_id: null,
      history,
      document_names: documentNames.length > 0 ? documentNames : null,
      mode,
    }),
  });

  if (!res.ok) {
    throw new Error(await readError(res, `API 请求失败: ${res.status}`));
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

export interface KnowledgeDocument {
  filename: string;
  size?: number;
  status: string;
  chunk_count?: number | null;
  summary?: string;
  key_points?: string[];
  error?: string;
}

export async function listDocuments(): Promise<{ documents: KnowledgeDocument[] }> {
  const res = await fetch(`${API_BASE}/documents/list`, {
    method: 'GET',
  });

  if (!res.ok) {
    throw new Error(`获取文档列表失败: ${res.status}`);
  }

  return res.json();
}

export async function deleteDocument(filename: string) {
  const res = await fetch(`${API_BASE}/documents/item?filename=${encodeURIComponent(filename)}`, {
    method: 'DELETE',
  });
  if (!res.ok) {
    throw new Error(await readError(res, `删除失败: ${res.status}`));
  }
  return res.json();
}

export async function getSuggestedQuestions(): Promise<{ questions: string[] }> {
  const res = await fetch(`${API_BASE}/documents/suggestions`);
  if (!res.ok) {
    throw new Error(`获取推荐问题失败: ${res.status}`);
  }
  return res.json();
}

export interface RuntimeMetrics {
  total_queries: number;
  avg_latency_ms: number;
  success_rate: number;
  avg_retrieved: number;
  actions: {
    pass: number;
    correct: number;
    reject: number;
    none: number;
  };
}

export async function getMetrics(): Promise<RuntimeMetrics> {
  const res = await fetch(`${API_BASE}/metrics`);
  if (!res.ok) {
    throw new Error(`获取运行指标失败: ${res.status}`);
  }
  return res.json();
}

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
