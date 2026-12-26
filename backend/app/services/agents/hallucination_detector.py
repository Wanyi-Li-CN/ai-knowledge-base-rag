"""
幻觉检测 Agent
三级检测机制：
1. 事实一致性检测（NLI模型验证）
2. 知识边界检测（来源追溯 + 置信度）
3. 自我验证（二次生成对比）
"""

from typing import List, Dict, Any, Optional, Tuple
import re
import json
import requests
from dataclasses import dataclass, field
from enum import Enum

from app.services.agents.base_agent import BaseAgent, AgentContext
from app.core.config import settings


class HallucinationLevel(Enum):
    """幻觉等级"""
    NONE = "none"          # 无幻觉
    LOW = "low"            # 低风险
    MEDIUM = "medium"      # 中等风险
    HIGH = "high"          # 高风险


@dataclass
class HallucinationResult:
    """幻觉检测结果"""
    is_hallucination: bool = False
    level: HallucinationLevel = HallucinationLevel.NONE
    score: int = 10  # 0-10
    issues: List[str] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)
    action: str = "pass"  # pass / reject / correct
    details: Dict[str, Any] = field(default_factory=dict)


class HallucinationDetector(BaseAgent):
    """
    幻觉检测 Agent
    三级检测：事实一致性 → 知识边界 → 自我验证
    """
    
    def __init__(self):
        super().__init__(name="HallucinationDetector", priority=2)
        
        # 配置
        self.confidence_threshold = 0.7  # 置信度阈值
        self.similarity_threshold = 0.6  # 相似度阈值
        self.pass_threshold = 7  # 通过阈值 (0-10)
        
        # 检测开关（便于调试）
        self.enable_nli_check = True
        self.enable_source_trace = True
        self.enable_self_consistency = True
    
    async def run(self, context: AgentContext, **kwargs) -> AgentContext:
        """
        执行幻觉检测
        """
        print("=" * 40)
        print("🔍 幻觉检测 Agent 开始执行")
        
        answer = kwargs.get('answer', context.answer)
        query = kwargs.get('query', context.user_query)
        contexts = kwargs.get('contexts', context.metadata.get('contexts', []))
        sources = kwargs.get('sources', context.metadata.get('sources', []))
        
        if not answer:
            context.metadata['hallucination_check'] = {
                'error': '没有可检测的回答'
            }
            return context
        
        # 初始化检测结果
        result = HallucinationResult()
        
        # ========== 第一级：事实一致性检测 ==========
        print("📌 第一级：事实一致性检测...")
        fact_check = await self._check_fact_consistency(answer, contexts)
        result.issues.extend(fact_check.get('issues', []))
        result.suggestions.extend(fact_check.get('suggestions', []))
        result.details['fact_check'] = fact_check
        
        if fact_check.get('has_inconsistency'):
            result.score -= 3
            result.is_hallucination = True
        
        # ========== 第二级：知识边界检测 ==========
        print("📌 第二级：知识边界检测...")
        boundary_check = await self._check_knowledge_boundary(answer, sources, contexts)
        result.issues.extend(boundary_check.get('issues', []))
        result.suggestions.extend(boundary_check.get('suggestions', []))
        result.details['boundary_check'] = boundary_check
        
        if boundary_check.get('has_boundary_violation'):
            result.score -= 2
            result.is_hallucination = True
        
        if boundary_check.get('confidence') < self.confidence_threshold:
            result.score -= 2
            result.is_hallucination = True
        
        # ========== 第三级：自我验证 ==========
        print("📌 第三级：自我验证...")
        if self.enable_self_consistency:
            consistency_check = await self._check_self_consistency(query, answer, contexts)
            result.issues.extend(consistency_check.get('issues', []))
            result.suggestions.extend(consistency_check.get('suggestions', []))
            result.details['consistency_check'] = consistency_check
            
            if consistency_check.get('has_inconsistency'):
                result.score -= 2
                result.is_hallucination = True
        
        # ========== 综合评分 ==========
        result.score = max(0, result.score)
        
        # 判定等级
        if result.score >= 8:
            result.level = HallucinationLevel.NONE
        elif result.score >= 6:
            result.level = HallucinationLevel.LOW
        elif result.score >= 4:
            result.level = HallucinationLevel.MEDIUM
        else:
            result.level = HallucinationLevel.HIGH
        
        # 判定行动
        if result.score >= self.pass_threshold:
            result.action = "pass"
        elif result.score >= 4:
            result.action = "correct"
            result.suggestions.append("建议修正回答后再输出")
        else:
            result.action = "reject"
            result.suggestions.append("检测到严重幻觉，建议拒绝回答")
        
        # 保存结果
        context.metadata['hallucination_check'] = {
            'is_hallucination': result.is_hallucination,
            'level': result.level.value,
            'score': result.score,
            'issues': result.issues,
            'suggestions': result.suggestions,
            'action': result.action,
            'details': result.details,
            'summary': self._generate_summary(result)
        }
        
        # 按检测动作处理回答：拒答、按知识库改写，或仅附加提示
        if result.action == "reject":
            context.answer = "根据当前知识库，无法给出可核验的回答。请换一种问法，或补充相关文档后再问。"
            result.details['final_action'] = 'reject'
        elif result.action == "correct":
            corrected = await self._correct_answer(query, answer, contexts, result.issues)
            if corrected:
                context.answer = corrected
                result.details['final_action'] = 'correct'
                result.details['original_answer'] = answer[:300]
            elif result.level.value in ['medium', 'high']:
                warning = self._generate_warning(result)
                context.answer = f"{warning}\n\n{context.answer}"
                result.details['final_action'] = 'warn'
        elif result.is_hallucination and result.level.value in ['medium', 'high']:
            warning = self._generate_warning(result)
            context.answer = f"{warning}\n\n{context.answer}"
            result.details['final_action'] = 'warn'
        else:
            result.details['final_action'] = 'pass'

        context.metadata['hallucination_check']['details'] = result.details
        context.metadata['hallucination_check']['action'] = result.action
        
        print(f"✅ 幻觉检测完成: 等级={result.level.value}, 评分={result.score}/10, 动作={result.action}")
        print("=" * 40)
        
        return context
    
    # ============================================================
    # 第一级：事实一致性检测
    # ============================================================
    
    async def _check_fact_consistency(self, answer: str, contexts: List[str]) -> Dict[str, Any]:
        """
        使用 NLI 模型检测事实一致性
        """
        result = {
            'has_inconsistency': False,
            'issues': [],
            'suggestions': [],
            'details': {}
        }
        
        if not contexts:
            result['issues'].append("知识库上下文为空，无法验证事实一致性")
            result['has_inconsistency'] = True
            return result
        
        # 1. 提取回答中的事实性陈述
        statements = self._extract_factual_statements(answer)
        result['details']['statements_count'] = len(statements)
        
        if not statements:
            result['suggestions'].append("回答中未提取到可验证的事实性陈述")
            return result
        
        # 2. 对每个陈述进行验证
        combined_context = "\n\n".join(contexts[:3])
        unverified_statements = []
        
        for stmt in statements:
            is_supported = await self._verify_statement_with_llm(stmt, combined_context)
            if not is_supported:
                unverified_statements.append(stmt)
        
        result['details']['unverified_statements'] = unverified_statements
        
        if unverified_statements:
            result['has_inconsistency'] = True
            result['issues'].append(f"有 {len(unverified_statements)} 个陈述在知识库中找不到依据")
            result['suggestions'].append("请检查这些陈述是否准确，或修改回答使其更贴合知识库")
            result['details']['unverified_count'] = len(unverified_statements)
        
        return result
    
    def _extract_factual_statements(self, text: str) -> List[str]:
        """
        从文本中提取事实性陈述
        按句子拆分，过滤掉非事实性内容
        """
        # 按句号、问号、感叹号拆分
        sentences = re.split(r'[。！？\n]+', text)
        
        # 过滤条件
        factual_patterns = [
            r'是', r'为', r'有', r'包含', r'包括', r'分为',
            r'规定', r'要求', r'标准', r'限额', r'价格',
            r'支持', r'使用', r'采用', r'基于', r'通过'
        ]
        
        statements = []
        for sent in sentences:
            sent = sent.strip()
            if len(sent) < 5:
                continue
            # 包含事实性关键词的句子更可能是事实
            has_factual_keyword = any(
                re.search(pattern, sent) for pattern in factual_patterns
            )
            if has_factual_keyword:
                statements.append(sent)
        
        # 如果提取到的陈述太少，用所有非空句子
        if len(statements) < 2:
            statements = [s.strip() for s in sentences if len(s.strip()) > 5][:10]
        
        return statements
    
    async def _verify_statement_with_llm(self, statement: str, context: str) -> bool:
        """
        使用 LLM 验证陈述是否被知识库支持
        """
        prompt = f"""请判断以下陈述是否被知识库上下文支持。

【知识库上下文】
{context}

【待验证陈述】
{statement}

请只回答 "支持" 或 "不支持"。如果陈述在知识库中有明确依据，回答"支持"；如果知识库中没有依据或与知识库矛盾，回答"不支持"。

回答："""

        try:
            response = await self._call_llm(prompt)
            return "支持" in response and "不支持" not in response
        except Exception as e:
            print(f"LLM 验证失败: {e}")
            # 降级：简单关键词匹配
            return self._simple_keyword_match(statement, context)
    
    def _simple_keyword_match(self, statement: str, context: str) -> bool:
        """
        简单的关键词匹配（降级方案）
        """
        # 提取关键词（2字以上）
        keywords = re.findall(r'[\u4e00-\u9fa5]{2,}', statement)
        if not keywords:
            return True  # 无法验证，默认通过
        
        # 检查是否有足够的关键词出现在上下文中
        match_count = sum(1 for kw in keywords if kw in context)
        return match_count / len(keywords) >= 0.3
    
    # ============================================================
    # 第二级：知识边界检测
    # ============================================================
    
    async def _check_knowledge_boundary(
        self, 
        answer: str, 
        sources: List[Dict], 
        contexts: List[str]
    ) -> Dict[str, Any]:
        """
        检测是否超出知识库边界
        """
        result = {
            'has_boundary_violation': False,
            'issues': [],
            'suggestions': [],
            'confidence': 1.0,
            'details': {}
        }
        
        # 1. 来源追溯检测
        if sources:
            # 检查回答中的关键内容是否有来源
            source_contents = [s.get('content', '') for s in sources if s.get('content')]
            source_text = "\n".join(source_contents)
            result['details']['source_available'] = True
            
            # 检查是否有明显的外部知识
            external_patterns = [
                r'根据[我]?[的]?[经]?[验]',
                r'一般[来]?[说]',
                r'通常',
                r'普遍',
                r'众所周[知]?',
                r'常识'
            ]
            has_external_indicator = any(
                re.search(pattern, answer) for pattern in external_patterns
            )
            
            if has_external_indicator:
                result['has_boundary_violation'] = True
                result['issues'].append("回答中使用了外部知识表述（如'一般来说'、'通常'等）")
                result['suggestions'].append("建议只基于知识库内容回答，避免使用外部知识表述")
                result['confidence'] -= 0.2
        
        # 2. 置信度评估：优先看检索相似度，避免按文档问答时因片段少被误判
        scores = [float(item.get("score") or 0) for item in (sources or []) if item.get("score") is not None]
        if scores:
            avg_confidence = sum(scores) / len(scores)
        elif contexts:
            avg_confidence = min(1.0, len(contexts) / 4)
        else:
            avg_confidence = 0.0
        if contexts or sources:
            result['confidence'] = min(result['confidence'], avg_confidence)
            if avg_confidence < 0.5:
                result['has_boundary_violation'] = True
                result['issues'].append(f"检索置信度较低 ({avg_confidence:.2f})")
                result['suggestions'].append("建议上传更多相关文档以提升检索质量")
        
        return result
    
    # ============================================================
    # 第三级：自我验证
    # ============================================================
    
    async def _check_self_consistency(
        self, 
        query: str, 
        original_answer: str, 
        contexts: List[str]
    ) -> Dict[str, Any]:
        """
        通过二次生成检测自洽性
        """
        result = {
            'has_inconsistency': False,
            'issues': [],
            'suggestions': [],
            'details': {}
        }
        
        if not contexts:
            result['issues'].append("知识库上下文为空，无法进行自洽性验证")
            result['has_inconsistency'] = True
            return result
        
        try:
            # 用不同温度再次生成
            context_text = "\n\n".join(contexts[:3])
            second_answer = await self._regenerate_answer(query, context_text)
            
            result['details']['original_answer'] = original_answer[:200]
            result['details']['second_answer'] = second_answer[:200]
            
            # 比较两个回答的关键内容
            is_consistent = await self._compare_answers(original_answer, second_answer)
            
            if not is_consistent:
                result['has_inconsistency'] = True
                result['issues'].append("两次生成的回答存在不一致")
                result['suggestions'].append("建议检查知识库内容是否清晰明确")
                result['details']['inconsistent'] = True
            else:
                result['details']['consistent'] = True
                
        except Exception as e:
            print(f"自我验证失败: {e}")
            result['issues'].append("自我验证执行失败，跳过该检测")
        
        return result
    
    async def _regenerate_answer(self, query: str, context: str) -> str:
        """
        用不同参数重新生成回答
        """
        prompt = f"""基于以下知识库内容回答问题。

知识库内容：
{context}

问题：{query}

回答（简洁、准确）："""

        try:
            response = await self._call_llm(prompt, temperature=0.3)
            return response
        except Exception as e:
            print(f"重新生成失败: {e}")
            return ""
    
    async def _compare_answers(self, answer1: str, answer2: str) -> bool:
        """
        比较两个回答的一致性
        """
        if not answer1 or not answer2:
            return False
        
        # 用 LLM 判断一致性
        prompt = f"""判断以下两个回答是否在核心事实上一致（不考虑表述方式差异）。

回答1：
{answer1[:500]}

回答2：
{answer2[:500]}

请只回答 "一致" 或 "不一致"。

回答："""

        try:
            response = await self._call_llm(prompt)
            return "一致" in response and "不一致" not in response
        except Exception as e:
            print(f"一致性比较失败: {e}")
            # 降级：简单字符串相似度
            return self._simple_similarity(answer1, answer2) > 0.5
    
    def _simple_similarity(self, s1: str, s2: str) -> float:
        """
        简单的字符串相似度
        """
        if not s1 or not s2:
            return 0.0
        
        # 提取关键词
        words1 = set(re.findall(r'[\u4e00-\u9fa5]{2,}', s1))
        words2 = set(re.findall(r'[\u4e00-\u9fa5]{2,}', s2))
        
        if not words1 or not words2:
            return 0.0
        
        intersection = words1 & words2
        union = words1 | words2
        
        return len(intersection) / len(union) if union else 0.0
    
    # ============================================================
    # 辅助方法
    # ============================================================
    
    async def _correct_answer(
        self,
        query: str,
        answer: str,
        contexts: List[str],
        issues: List[str],
    ) -> str:
        """按知识库改写无法核验的回答。"""
        context_text = "\n\n".join(contexts[:4])
        issue_text = "；".join(issues[:4]) if issues else "部分陈述缺少知识库依据"
        prompt = f"""请根据知识库改写回答。只能使用知识库中的信息，删掉无法核验的内容。
如果知识库不足以回答，请直接说“根据当前知识库，我无法回答这个问题”。
如果原回答里有[1]、[2]这类引用编号，改写后请继续保留。

【问题】
{query}

【原回答】
{answer}

【检测问题】
{issue_text}

【知识库】
{context_text}

改写后的回答："""
        try:
            corrected = await self._call_llm(prompt, temperature=0.1)
            return corrected.strip()
        except Exception as exc:
            print(f"回答改写失败: {exc}")
            return ""

    async def _call_llm(self, prompt: str, temperature: float = 0.1) -> str:
        """
        调用 LLM
        """
        api_url = f"{settings.OPENAI_BASE_URL}/chat/completions"
        
        headers = {
            "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": settings.LLM_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "max_tokens": 1024,
        }
        
        response = requests.post(api_url, headers=headers, json=payload, timeout=30)
        
        if response.status_code != 200:
            raise Exception(f"LLM API 错误: {response.status_code}")
        
        result = response.json()
        return result["choices"][0]["message"]["content"]
    
    def _generate_summary(self, result: HallucinationResult) -> str:
        """
        生成检测摘要
        """
        level_map = {
            HallucinationLevel.NONE: "✅ 未检测到幻觉",
            HallucinationLevel.LOW: "⚠️ 检测到低风险幻觉",
            HallucinationLevel.MEDIUM: "⚠️ 检测到中等风险幻觉",
            HallucinationLevel.HIGH: "❌ 检测到高风险幻觉"
        }
        
        summary = f"{level_map.get(result.level, '未知')} (评分: {result.score}/10)"
        
        if result.issues:
            summary += f"\n问题: {', '.join(result.issues[:3])}"
        
        return summary
    
    def _generate_warning(self, result: HallucinationResult) -> str:
        """
        生成警告标记
        """
        warnings = {
            HallucinationLevel.LOW: "⚠️ 注意：以下回答可能存在少量不准确信息，请谨慎参考。",
            HallucinationLevel.MEDIUM: "⚠️ 警告：以下回答部分内容无法在知识库中验证，请核实。",
            HallucinationLevel.HIGH: "❌ 警告：以下回答存在严重幻觉，建议以知识库原文为准。"
        }
        
        return warnings.get(result.level, "⚠️ 检测到可能存在的幻觉")