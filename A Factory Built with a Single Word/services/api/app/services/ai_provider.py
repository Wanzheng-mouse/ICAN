"""AI Provider 接口层 (Phase B2).

统一抽象 AI 调用，支持多 Provider 路由和降级策略。
"""

from __future__ import annotations

import hashlib
import json
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.core.config import settings
from app.database import new_id
from app.models import AIInvocation
from app.schemas import GenerationCandidateRead
from app.shared import _utcnow


# =============================================================================
# Result Types
# =============================================================================

@dataclass
class RequirementAnalysisResult:
    """需求分析结果。"""
    job_id: str
    status: str  # analyzed / analyzing / failed
    profile: dict[str, Any] = field(default_factory=dict)
    assumptions: list[str] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    confidence: int = 0
    analysis_method: str = "unknown"
    candidate_guidance: list[dict[str, Any]] = field(default_factory=list)
    operational_design: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


@dataclass
class ExplanationResult:
    """方案解释结果。"""
    explanation: str
    metrics_comparison: dict[str, Any] = field(default_factory=dict)
    confidence: int = 0


@dataclass
class DiagnosisResult:
    """仿真诊断结果。"""
    diagnosis: str
    bottlenecks: list[dict[str, Any]] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)


# =============================================================================
# AI Provider 接口
# =============================================================================

class AIProvider(ABC):
    """AI Provider 统一抽象接口。"""

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider 名称。"""
        ...

    @abstractmethod
    def available(self) -> bool:
        """Provider 是否可用。"""
        ...

    @abstractmethod
    def analyze_requirement(
        self,
        requirement: str,
        sources: list[dict[str, Any]],
    ) -> RequirementAnalysisResult:
        """分析需求。"""
        ...

    @abstractmethod
    def explain_candidate(
        self,
        candidate: dict[str, Any],
        baseline: dict[str, Any],
        objectives: list[str],
    ) -> ExplanationResult:
        """解释候选方案。"""
        ...

    @abstractmethod
    def generate_diagnosis(
        self,
        metrics: dict[str, Any],
        scene_summary: dict[str, Any],
    ) -> DiagnosisResult:
        """生成诊断报告。"""
        ...


# =============================================================================
# Agnes LLM Provider
# =============================================================================

class AgnesAIProvider(AIProvider):
    """Agnes LLM Provider 实现。"""

    name = "agnes"

    def __init__(self):
        self._client: httpx.Client | None = None
        self._timeout = settings.agnes_request_timeout_seconds

    @property
    def client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(
                base_url=settings.agnes_base_url,
                headers={"Authorization": f"Bearer {settings.agnes_api_key}"},
                timeout=self._timeout,
            )
        return self._client

    def available(self) -> bool:
        return bool(settings.agnes_api_key)

    def analyze_requirement(
        self,
        requirement: str,
        sources: list[dict[str, Any]],
    ) -> RequirementAnalysisResult:
        """使用 Agnes LLM 分析需求。"""
        start_time = time.time()
        request_hash = self._compute_hash({"requirement": requirement, "sources": sources})

        try:
            response = self._call_llm(
                prompt=self._build_analysis_prompt(requirement, sources),
                system=self._analysis_system_prompt(),
            )
            return self._parse_analysis_response(response, start_time, request_hash)
        except Exception as e:
            return RequirementAnalysisResult(
                job_id=new_id(),
                status="failed",
                error=str(e),
                # LLM 调用失败时并未走 Agnes 分析，标注为 agnes_failed，
                # 便于前端/排障区分"AI 分析"与"降级兜底"。
                analysis_method="agnes_failed",
            )

    def explain_candidate(
        self,
        candidate: dict[str, Any],
        baseline: dict[str, Any],
        objectives: list[str],
    ) -> ExplanationResult:
        """使用 Agnes LLM 解释候选方案。"""
        try:
            prompt = self._build_explanation_prompt(candidate, baseline, objectives)
            response = self._call_llm(prompt=prompt, system=self._explanation_system_prompt())
            return ExplanationResult(
                explanation=response.get("explanation", ""),
                metrics_comparison=response.get("metrics_comparison", {}),
                confidence=response.get("confidence", 0),
            )
        except Exception as e:
            return ExplanationResult(
                explanation=f"解释生成失败: {e}",
                confidence=0,
            )

    def generate_diagnosis(
        self,
        metrics: dict[str, Any],
        scene_summary: dict[str, Any],
    ) -> DiagnosisResult:
        """使用 Agnes LLM 生成诊断报告。"""
        try:
            prompt = self._build_diagnosis_prompt(metrics, scene_summary)
            response = self._call_llm(prompt=prompt, system=self._diagnosis_system_prompt())
            return DiagnosisResult(
                diagnosis=response.get("diagnosis", ""),
                bottlenecks=response.get("bottlenecks", []),
                recommendations=response.get("recommendations", []),
            )
        except Exception as e:
            return DiagnosisResult(
                diagnosis=f"诊断生成失败: {e}",
            )

    def _call_llm(
        self,
        prompt: str,
        system: str = "",
        json_schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """调用 LLM API。"""
        payload: dict[str, Any] = {
            "model": settings.llm_model,
            "messages": [],
        }
        if system:
            payload["messages"].append({"role": "system", "content": system})
        payload["messages"].append({"role": "user", "content": prompt})
        if json_schema:
            payload["response_format"] = {"type": "json_object", "schema": json_schema}

        response = self.client.post("/chat/completions", json=payload)
        response.raise_for_status()
        data = response.json()

        content = data["choices"][0]["message"]["content"]
        return json.loads(content)

    def _compute_hash(self, data: dict[str, Any]) -> str:
        payload = json.dumps(data, sort_keys=True, ensure_ascii=True)
        return hashlib.sha256(payload.encode()).hexdigest()[:16]

    def _build_analysis_prompt(self, requirement: str, sources: list[dict]) -> str:
        source_names = [str(s.get("name", "unknown")) for s in sources]
        source_line = f"来源文件：{', '.join(source_names)}" if source_names else ""
        return f"""分析以下无人仓需求，提取结构化参数：

需求：{requirement}

{source_line}

请输出包含以下字段的 JSON：
- profile: 业务画像（面积、订单量、AGV数量、机械臂数量等）
- assumptions: 假设列表
- questions: 待确认问题
- risks: 风险列表
- confidence: 置信度 0-100
- candidate_guidance: 三种策略候选指导"""

    def _analysis_system_prompt(self) -> str:
        return """你是一个资深无人仓自动化方案架构师。请严格按照 JSON Schema 输出，字段使用中文。"""

    def _build_explanation_prompt(
        self,
        candidate: dict,
        baseline: dict,
        objectives: list[str],
    ) -> str:
        return f"""对比分析候选方案与基线方案：

候选方案指标：{candidate}
基线方案指标：{baseline}
优化目标：{', '.join(objectives)}

请解释候选方案优于基线的原因。"""

    def _explanation_system_prompt(self) -> str:
        return """你是一个无人仓优化专家。请用简洁的语言解释方案差异。"""

    def _build_diagnosis_prompt(self, metrics: dict, scene: dict) -> str:
        return f"""基于以下仿真指标和场景信息生成诊断报告：

仿真指标：{metrics}
场景概要：{scene}"""

    def _diagnosis_system_prompt(self) -> str:
        return """你是一个无人仓仿真诊断专家。请识别瓶颈并给出建议。"""

    def _parse_analysis_response(
        self,
        response: dict[str, Any],
        start_time: float,
        request_hash: str,
    ) -> RequirementAnalysisResult:
        """解析分析响应。"""
        latency = time.time() - start_time
        return RequirementAnalysisResult(
            job_id=new_id(),
            status="analyzed",
            profile=response.get("profile", {}),
            assumptions=response.get("assumptions", []),
            questions=response.get("questions", []),
            risks=response.get("risks", []),
            confidence=response.get("confidence", 0),
            analysis_method="agnes",
            candidate_guidance=response.get("candidate_guidance", []),
            operational_design=response.get("operational_design", {}),
        )


# =============================================================================
# Rule-Based Provider
# =============================================================================

class RuleBasedAIProvider(AIProvider):
    """规则兜底 Provider。

    当 LLM 不可用时使用确定性规则进行需求提取。
    """

    name = "rule"

    def available(self) -> bool:
        return True  # 规则兜底总是可用

    def analyze_requirement(
        self,
        requirement: str,
        sources: list[dict[str, Any]],
    ) -> RequirementAnalysisResult:
        """使用规则提取需求。"""
        from app.shared import _requirement_profile

        profile = _requirement_profile(requirement)
        return RequirementAnalysisResult(
            job_id=new_id(),
            status="analyzed",
            profile=profile,
            analysis_method="deterministic_fallback",
            confidence=50,  # 规则提取置信度较低
        )

    def explain_candidate(
        self,
        candidate: dict[str, Any],
        baseline: dict[str, Any],
        objectives: list[str],
    ) -> ExplanationResult:
        """规则兜底不提供解释。"""
        return ExplanationResult(
            explanation="(规则模式: 候选解释不可用)",
            confidence=0,
        )

    def generate_diagnosis(
        self,
        metrics: dict[str, Any],
        scene_summary: dict[str, Any],
    ) -> DiagnosisResult:
        """使用规则生成诊断。"""
        bottlenecks = []
        recommendations = []

        # 简单的规则诊断
        throughput = metrics.get("throughput", 0)
        if throughput < 50:
            bottlenecks.append({"type": "low_throughput", "detail": "吞吐量过低"})
            recommendations.append("考虑增加 AGV 数量或优化路径规划")

        return DiagnosisResult(
            diagnosis="规则模式诊断",
            bottlenecks=bottlenecks,
            recommendations=recommendations,
        )


# =============================================================================
# Multi Provider Router
# =============================================================================

class MultiProviderRouter:
    """多 Provider 路由。

    支持按优先级选择 Provider，自动降级到兜底 Provider。
    """

    def __init__(self):
        self._providers: dict[str, AIProvider] = {}
        self._primary: AIProvider | None = None
        self._initialize_providers()

    def _initialize_providers(self) -> None:
        """初始化所有 Provider。"""
        # Agnes Provider
        agnes = AgnesAIProvider()
        if agnes.available():
            self._providers["agnes"] = agnes
            self._primary = agnes

        # Rule-based Provider（总是可用）
        rule = RuleBasedAIProvider()
        self._providers["rule"] = rule
        if self._primary is None:
            self._primary = rule

    def get_provider(self, name: str | None = None) -> AIProvider | None:
        """获取指定 Provider 或最优可用 Provider。"""
        if name and name in self._providers:
            return self._providers[name]
        return self._primary

    @property
    def primary(self) -> AIProvider | None:
        """获取主 Provider。"""
        return self._primary

    @property
    def all_providers(self) -> dict[str, AIProvider]:
        """获取所有 Provider。"""
        return self._providers.copy()


# =============================================================================
# 全局实例
# =============================================================================

ai_router = MultiProviderRouter()


def get_ai_provider(name: str | None = None) -> AIProvider | None:
    """便捷函数：获取 AI Provider。"""
    return ai_router.get_provider(name)
