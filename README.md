# 🧠 AI多Agent私有知识库智能问答系统

> 毕业设计：基于 LangChain 多智能体协同 + PostgreSQL/pgvector 向量检索的私有知识库智能问答平台

[![Python](https://img.shields.io/badge/Python-3.12+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-green.svg)](https://fastapi.tiangolo.com/)
[![LangChain](https://img.shields.io/badge/LangChain-0.3+-orange.svg)](https://python.langchain.com/)
[![Next.js](https://img.shields.io/badge/Next.js-16+-black.svg)](https://nextjs.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16+-blue.svg)](https://www.postgresql.org/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## 📖 项目简介

本项目面向私有文档问答。用户上传 PDF、Word 或 TXT 后，系统先解析、切片并写入 PostgreSQL/pgvector，再按问题找回原文片段，生成带引用的回答，并核对回答是否有文档依据。

系统把文档解析、检索、问答、幻觉检测、文档加工、冲突检测、合规核对和文档对比拆成多个处理单元，由调度入口按场景调用。页面支持问答、合规核对和文档对比三种模式，并展示历史记录、引用片段、处理进度和运行情况。

**核心亮点**：
- 🧩 **多智能体协同**：解析、检索、问答、幻觉检测、文档加工、冲突检测、合规核对、文档对比
- 🛡️ **三级幻觉检测**：事实一致性、知识边界、二次生成一致性；未通过时可按知识库改写或拒答
- 🔎 **混合检索**：向量召回与关键词召回融合，再按阈值过滤和重排
- 📎 **可追溯回答**：引用编号可定位到原文片段，并给出主张依据和知识缺口
- 🗂️ **三种工作模式**：问答、合规核对、文档对比
- 📊 **过程可见**：历史记录、按文档问答、处理进度和运行统计

---

## 📸 运行截图

### 前端界面

| 功能 | 截图 |
|------|------|
| 对话问答 | ![对话界面](screenshots/frontend-chat.png) |
| 首页与文档库 | ![首页与文档库](screenshots/frontend-upload.png) |
| 资料库与运行情况 | ![资料库与运行情况](screenshots/agent-status.png) |

### 后端 API

| 功能 | 截图 |
|------|------|
| Swagger 文档 | ![Swagger](screenshots/swagger-api.png) |
| 问答 API 返回 | ![问答响应](screenshots/api-chat-response.png) |

---

## 📊 当前进度

| 模块 | 状态 | 说明 |
|------|------|------|
| 文档上传与解析（PDF/TXT/DOCX） | ✅ 已完成 | 支持三种格式解析 |
| 分层自适应文本切片 | ✅ 已完成 | LangChain RecursiveCharacterTextSplitter |
| pgvector 向量存储与检索 | ✅ 已完成 | PostgreSQL + pgvector |
| RAG 智能问答 | ✅ 已完成 | DeepSeek + 阿里云百炼 Embedding |
| **多 Agent 协同调度** | ✅ **已完成** | **4 类 Agent 协同工作** |
| **三级幻觉检测** | ✅ **已完成** | **事实一致性 + 知识边界 + 自我验证** |
| 前端 Agent 状态监控 | ✅ 已完成 | 实时显示执行进度 |
| 前端交互界面 | ✅ 已完成 | Next.js + TypeScript + Ant Design |
| 文档智能加工（摘要/观点提取） | ✅ 已完成 | 上传后由加工 Agent 生成摘要和要点 |
| 检索过滤与重排 | ✅ 已完成 | 向量召回与关键词召回融合，再按阈值过滤和重排 |
| 按文档问答 | ✅ 已完成 | 可勾选资料库文档，只在选定范围内检索 |
| 多轮对话与引用编号 | ✅ 已完成 | 追问会带上历史，回答中的编号可定位到原文片段 |
| 文档删除与推荐问题 | ✅ 已完成 | 删除时同步清理向量；根据摘要和要点生成推荐问题 |
| 运行指标 | ✅ 已完成 | 展示提问次数、平均耗时、核对通过与改写拒答次数 |

---

## 🏗️ 系统架构

### 六层分层架构

| 层级 | 技术 | 核心职责 |
|:---:|:---|:---|
| **1** | Next.js + Ant Design | 用户界面、对话问答、文档上传、Agent 监控面板 |
| **2** | FastAPI | 路由分发、参数校验、跨域处理、异步任务 |
| **3** | LangChain | Agent 调度中心、任务分发、执行监控、异常重试 |
| **4** | 自研解析引擎 | PDF/DOCX/TXT 解析、文本清洗、自适应切片 |
| **5** | LangChain + pgvector | Embedding、向量检索、结果重排、Prompt 组装、LLM 推理 |
| **6** | PostgreSQL + pgvector | 业务数据存储、向量存储、HNSW 索引优化 |

---

## 🧩 多 Agent 协同架构（核心创新）

系统按场景拆分处理单元，由调度入口统一分发：

| Agent | 职责 | 状态 |
|:---|:---|:---:|
| **文档解析 Agent** | 解析 PDF / Word / TXT，清洗文本并切片 | ✅ |
| **文档加工 Agent** | 上传后生成摘要和要点 | ✅ |
| **检索 Agent** | 向量召回与关键词召回融合，过滤后重排 | ✅ |
| **问答 Agent** | 结合历史和引用片段生成回答 | ✅ |
| **幻觉检测 Agent** | 核对事实、知识边界和二次生成一致性 | ✅ |
| **合规核对 Agent** | 判断一条说法是否被知识库支持 | ✅ |
| **文档对比 Agent** | 比较两份文档在同一问题上的差异 | ✅ |
| **冲突检测 Agent** | 标出不同来源之间互相矛盾的说法 | ✅ |
| **任务调度** | 按场景分发任务，并记录执行状态 | ✅ 内置 |

### Agent 协同流程

文档入库和提问处理分开进行。提问时先选模式，再走对应链路。

```mermaid
flowchart TD
    upload["上传 PDF / Word / TXT"] --> parse["文档解析 Agent<br/>解析并切片"]
    parse --> process["文档加工 Agent<br/>摘要与要点"]
    process --> store["写入 PostgreSQL / pgvector"]

    ask["用户提问并选择模式"] --> dispatch["调度入口按场景分发"]
    dispatch --> qa["问答"]
    dispatch --> compliance["合规核对"]
    dispatch --> compare["文档对比"]

    qa --> retrieveQa["检索 Agent<br/>混合召回、过滤、重排"]
    retrieveQa --> answer["问答 Agent<br/>按片段生成带引用回答"]
    answer --> verifyQa["幻觉检测 Agent<br/>事实、边界、二次生成核对"]
    verifyQa --> conflictQa["冲突检测 Agent"]

    compliance --> retrieveCp["检索 Agent<br/>召回制度或文档依据"]
    retrieveCp --> check["合规核对 Agent<br/>判断说法成立、不成立或依据不足"]
    check --> verifyCp["幻觉检测 Agent"]
    verifyCp --> conflictCp["冲突检测 Agent"]

    compare --> retrieveCmp["分别检索两份文档"]
    retrieveCmp --> diff["文档对比 Agent<br/>归纳相同点与差异"]
    diff --> conflictCmp["冲突检测 Agent"]

    conflictQa --> result["返回答案、引用片段、核对结果<br/>以及主张依据和后续问题"]
    conflictCp --> result
    conflictCmp --> result
```

问答和合规核对会做幻觉检测。文档对比以两份文档的检索片段为依据。检索分数不足时，系统会改写或拒答，避免输出缺少依据的内容。

---

## 🛡️ 三级幻觉检测机制（论文亮点）

| 检测级 | 检测内容 | 方法 |
|:---:|:---|:---|
| **第一级** | 事实一致性 | NLI 模型验证回答中的每个事实是否在知识库中有依据 |
| **第二级** | 知识边界 | 检查回答是否超出知识库范围，追溯每句话的来源 |
| **第三级** | 自我验证 | 用不同温度参数二次生成，比较两次回答是否一致 |

---

## 🚀 快速开始

### 环境要求

| 依赖 | 版本 |
|------|------|
| Python | 3.12+ |
| Node.js | 18+ |
| PostgreSQL | 16+ (with pgvector) |

### 1. 克隆项目

```bash
git clone https://github.com/Wanyi-Li-CN/ai-knowledge-base-rag.git
cd ai-knowledge-base-rag
```

### 2. 后端配置

```bash
cd backend
python -m venv venv
venv\Scripts\activate      # Windows
# source venv/bin/activate  # Linux/Mac

pip install -r requirements.txt
```

### 3. 环境变量配置

创建 `.env` 文件：

```env
# 数据库
DATABASE_URL=postgresql://postgres:password@localhost:5432/knowledge_base

# 大模型（DeepSeek）
OPENAI_API_KEY=your_deepseek_api_key
OPENAI_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-v4-pro

# Embedding（阿里云百炼）
EMBEDDING_PROVIDER=aliyun
EMBEDDING_API_KEY=your_bailian_api_key
EMBEDDING_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
EMBEDDING_MODEL=text-embedding-v3
```

### 4. 启动 PostgreSQL

```bash
# Windows
net start postgresql-x64-16

# 或使用 Docker
docker-compose up -d
```

### 5. 启动后端

```bash
cd backend
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8001
```

访问 `http://localhost:8001/docs` 查看 API 文档。

### 6. 启动前端

```bash
cd frontend
npm install
npm run dev
```

访问 `http://localhost:3000` 使用系统。

---

## 🛠️ 技术栈

| 分类 | 技术 | 说明 |
|------|------|------|
| **后端框架** | FastAPI | 异步高性能 Web 框架 |
| **AI 框架** | LangChain | Agent 编排、检索链、Prompt 管理 |
| **大模型** | DeepSeek | 兼容 OpenAI 格式，中文能力强 |
| **Embedding** | 阿里云百炼 | text-embedding-v3 |
| **向量数据库** | PostgreSQL + pgvector | 关系型 + 向量混合存储 |
| **前端框架** | Next.js + TypeScript | React 全栈框架 |
| **UI 组件库** | Ant Design | 工业级后台组件库 |

---

## 📁 项目结构

```
ai-knowledge-base-rag/
├── backend/
│   ├── app/
│   │   ├── api/v1/              # API 路由层
│   │   ├── core/                # 核心配置
│   │   ├── services/
│   │   │   ├── parser/          # 文档解析
│   │   │   ├── rag/             # RAG 核心
│   │   │   └── agents/          # Agent 实现
│   │   └── main.py              # FastAPI 入口
│   ├── uploads/                 # 上传文件存储
│   ├── .env                     # 环境变量
│   └── requirements.txt
├── frontend/
│   ├── app/                     # Next.js 应用
│   ├── components/              # React 组件
│   ├── lib/                     # 工具库
│   └── package.json
├── docker-compose.yml
└── README.md
```

---

## 📝 关键技术创新点

1. **基于 LangChain 的多智能体协同调度架构** — 4 类 Agent 分工协作，调度中心统一管控
2. **三级联动幻觉检测机制** — 事实一致性 + 知识边界 + 自我验证，有效过滤大模型幻觉
3. **PostgreSQL + pgvector 混合存储** — 关系数据与向量数据统一管理
4. **Agent 执行状态实时监控** — 前端可视化展示每一步执行进度
5. **分层自适应切片 + 向量与关键词混合召回** — 优化检索效果
6. **按文档范围问答与可点击引用** — 对齐 NotebookLM、Dify 一类产品的溯源体验

---

## 📄 License

MIT License

---

## 👨‍💻 作者

**Wanyi-Li-CN**

- GitHub: [Wanyi-Li-CN](https://github.com/Wanyi-Li-CN)
- 邮箱: 3066129214@qq.com

---

## ⭐ Star 支持
如果这个项目对你有帮助，欢迎 Star 支持！
