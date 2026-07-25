const API_BASE = 'http://localhost:8001/api/v1';

export async function chat(question: string) {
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

// 新增：获取 Agent 状态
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