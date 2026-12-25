"""AI Advisor：RuleBasedAdvisor（确定性，默认）+ LLMAdvisor（配置化接口，可选）。

AI 职责边界（用户 61 章）：
- 只能产生 Suggestion（intent/diagnosis/explain/report）
- 禁止直接写 DB / 控制设备 / 修改仿真
- 输出必须通过 Schema 验证（结构化字段）
"""

from __future__ import annotations

import os
from typing import Any

from app.services.evolution_optim import VARIABLE_SPACE, run_diagnosis


class AIAdvisorProvider:
    """AIAdvisorProvider Interface。"""

    name = "base"

    def available(self) -> bool:
        return False

    def parse_intent(self, text: str) -> dict[str, Any]:
        raise NotImplementedError

    def analyze_baseline(self, metrics: dict[str, Any], findings: list[dict[str, Any]], scene_summary: dict[str, Any], strategy_params: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

    def explain_candidate(self, candidate: dict[str, Any], baseline: dict[str, Any], objectives: list[dict[str, Any]]) -> dict[str, Any]:
        raise NotImplementedError

    def generate_report(self, experiment: dict[str, Any]) -> str:
        raise NotImplementedError


class RuleBasedAdvisor(AIAdvisorProvider):
    """确定性规则顾问：基于诊断规则 + 指标解释（无 AI 时系统完整可用）。"""

    name = "rule"

    def available(self) -> bool:
        return True

    def parse_intent(self, text: str) -> dict[str, Any]:
        from app.services.evolution_optim import parse_intent

        intent = parse_intent(text)
        intent["provider"] = "rule"
        intent["explanation"] = "基于规则解析意图（未使用 LLM）。可解析：吞吐/时效/能耗/拥堵目标、百分比提升、不增加AGV约束。"
        return intent

    def analyze_baseline(self, metrics, findings, scene_summary, strategy_params) -> dict[str, Any]:
        # 规则诊断兜底（与 DiagnosticRuleEngine 一致）
        rule_findings = run_diagnosis(metrics)
        combined = findings or rule_findings
        root_causes = [f["label"] for f in combined[:3]] or ["未发现明显瓶颈"]
        recommended_objectives: list[dict[str, Any]] = []
        recommended_variables: list[str] = []
        for f in combined:
            for v in f.get("recommended_variables", []):
                if v not in recommended_variables:
                    recommended_variables.append(v)
        if any(f["type"] == "LOW_THROUGHPUT" for f in combined):
            recommended_objectives.append({"key": "item_throughput", "direction": "max", "weight": 1.0})
        if any(f["type"] in {"AGV_HIGH_WAIT", "WORKCELL_BOTTLENECK"} for f in combined):
            recommended_objectives.append({"key": "order_cycle_time", "direction": "min", "weight": 0.6})
        if any(f["type"] in {"TRAFFIC_CONGESTION"} for f in combined):
            recommended_objectives.append({"key": "congestion", "direction": "min", "weight": 0.5})
        if not recommended_objectives:
            recommended_objectives = [{"key": "item_throughput", "direction": "max", "weight": 1.0},
                                      {"key": "order_cycle_time", "direction": "min", "weight": 0.6}]
        throughput = float(metrics.get("item_throughput_per_hour", 0) or 0)
        completion = float(metrics.get("order_completion_rate", 0) or 0)
        summary = (
            f"当前吞吐 {throughput:.1f} 件/h、订单完成率 {completion * 100:.0f}%。"
            f"发现 {len(combined)} 个瓶颈：{'、'.join(f['label'] for f in combined[:3])}。"
            "建议优先优化吞吐与周期，并缓解拥堵。"
        )
        return {
            "summary": summary,
            "root_causes": root_causes,
            "recommended_objectives": recommended_objectives,
            "recommended_variables": recommended_variables[:8],
            "explanation": "规则分析：基于确定性诊断规则（无 LLM）。",
            "provider": "rule",
        }

    def explain_candidate(self, candidate, baseline, objectives) -> dict[str, Any]:
        params = candidate.get("parameters", {})
        metrics = candidate.get("metrics", {})
        reasons: list[str] = []
        for obj in objectives:
            key = obj.get("key", "item_throughput")
            from app.services.evolution_optim import OBJECTIVE_DEFS
            metric = OBJECTIVE_DEFS.get(key, {}).get("metric", key)
            new_v = float(metrics.get(metric, 0) or 0)
            base_v = float(baseline.get(metric, 0) or 0)
            if obj.get("direction") == "max":
                if base_v > 0:
                    delta = (new_v - base_v) / base_v * 100
                    reasons.append(f"{OBJECTIVE_DEFS.get(key, {}).get('label', key)} {base_v:.1f} → {new_v:.1f}（{delta:+.1f}%）")
            else:
                delta = (base_v - new_v) / max(base_v, 0.01) * 100
                reasons.append(f"{OBJECTIVE_DEFS.get(key, {}).get('label', key)} {base_v:.1f} → {new_v:.1f}（{delta:+.1f}%）")
        main_changes = sorted(
            [(k, v) for k, v in params.items() if k in VARIABLE_SPACE],
            key=lambda kv: abs(kv[1] - float(VARIABLE_SPACE[kv[0]].get("default", 0))),
            reverse=True,
        )[:4]
        change_text = "、".join(f"{k}→{v}" for k, v in main_changes)
        return {
            "why_improves": reasons[:3] or ["候选指标与基线接近"],
            "main_parameter_changes": change_text or "无显著参数变化",
            "trade_off": "吞吐与周期的提升可能伴随能耗/拥堵上升（多目标权衡）。",
            "risk": "候选参数在训练场景验证通过；若订单分布变化，建议先小范围试运行。",
            "recommended_scenario": "适配当前订单结构与设备配比的场景。",
            "provider": "rule",
        }

    def generate_report(self, experiment: dict[str, Any]) -> str:
        baseline = experiment.get("baseline_snapshot", {}).get("metrics", {})
        best = None
        for c in experiment.get("candidates", []):
            if c.get("status") == "SELECTED":
                best = c
                break
        if best is None:
            return "进化完成，但未选出推荐方案（所有候选均未通过约束校验）。"
        bt = float(baseline.get("item_throughput_per_hour", 0) or 0)
        nt = float(best.get("metrics", {}).get("item_throughput_per_hour", 0) or 0)
        delta = (nt - bt) / max(bt, 0.01) * 100
        return (
            f"基线吞吐 {bt:.1f} 件/h → 推荐方案 {nt:.1f} 件/h（{delta:+.1f}%）。"
            f"推荐参数：{best.get('parameters', {})}。"
            "建议应用并重新仿真验证。"
        )


class LLMAdvisor(AIAdvisorProvider):
    """LLM 顾问（配置化）：通过环境变量配置 provider，未配置时 fallback 规则顾问。

    所有输出必须结构化（JSON），且只基于传入数据解释（禁止编造指标）。
    """

    name = "llm"

    def __init__(self) -> None:
        from app.core.config import settings

        self.api_key = os.getenv("ICAN_LLM_API_KEY", "") or settings.agnes_api_key
        self.base_url = os.getenv("ICAN_LLM_BASE_URL", "") or settings.agnes_base_url
        self.model = os.getenv("ICAN_LLM_MODEL", "") or settings.llm_model
        self._fallback = RuleBasedAdvisor()

    def available(self) -> bool:
        return bool(self.api_key and self.base_url and self.model)

    def _call(self, system: str, user: str) -> dict[str, Any] | None:
        """调用 LLM（OpenAI 兼容协议，支持 Agnes）。失败返回 None（上层 fallback 规则）。"""
        if not self.available():
            return None
        try:
            import json
            import urllib.request

            body = json.dumps(
                {
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    "temperature": 0.2,
                    "max_tokens": 900,
                    "response_format": {"type": "json_object"},
                }
            ).encode("utf-8")
            url = f"{self.base_url.rstrip('/')}/chat/completions"
            req = urllib.request.Request(
                url,
                data=body,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=18) as resp:  # noqa: S310
                data = json.loads(resp.read().decode("utf-8"))
            content = data["choices"][0]["message"]["content"]
            return json.loads(content)
        except Exception:  # noqa: BLE001
            return None

    def parse_intent(self, text: str) -> dict[str, Any]:
        result = self._call(
            "你是仓库仿真优化意图解析器。只输出 JSON，字段：objectives[{{key,direction,weight,target_improvement}}], constraints[{{key,op,value,hard}}], fixed_variables, preferences, explanation。目标 key 只能从: item_throughput, order_throughput, order_cycle_time, order_completion_rate, agv_waiting, congestion, agv_utilization, robot_utilization, robot_load_balance, energy, energy_per_order, empty_rate。约束 key 只能从: collision_free, deadlock_free, order_timeout_rate, min_battery, robot_util_max, max_workcell_queue, agv_count_max。",
            f"解析优化意图（禁止编造指标）：{text}",
        )
        if result:
            result["provider"] = "llm"
            return result
        fallback = self._fallback.parse_intent(text)
        fallback["provider"] = "rule-fallback"
        return fallback

    def analyze_baseline(self, metrics, findings, scene_summary, strategy_params) -> dict[str, Any]:
        import json

        result = self._call(
            "你是仓库运营诊断助手。只基于给定数据解释，禁止编造指标。输出 JSON：summary, root_causes[], recommended_objectives[], recommended_variables[], explanation。",
            f"指标: {json.dumps(metrics, ensure_ascii=False)}\n诊断发现: {json.dumps(findings, ensure_ascii=False)}\n场景: {json.dumps(scene_summary, ensure_ascii=False)}\n当前策略: {json.dumps(strategy_params, ensure_ascii=False)}",
        )
        if result:
            result["provider"] = "llm"
            return result
        fallback = self._fallback.analyze_baseline(metrics, findings, scene_summary, strategy_params)
        fallback["provider"] = "rule-fallback"
        return fallback

    def explain_candidate(self, candidate, baseline, objectives) -> dict[str, Any]:
        import json

        result = self._call(
            "你是方案解释助手。只基于提供数据解释候选方案为何更优，禁止编造。输出 JSON：why_improves[], main_parameter_changes, trade_off, risk, recommended_scenario。",
            f"候选: {json.dumps(candidate, ensure_ascii=False)}\n基线: {json.dumps(baseline, ensure_ascii=False)}\n目标: {json.dumps(objectives, ensure_ascii=False)}",
        )
        if result:
            result["provider"] = "llm"
            return result
        fallback = self._fallback.explain_candidate(candidate, baseline, objectives)
        fallback["provider"] = "rule-fallback"
        return fallback

    def generate_report(self, experiment: dict[str, Any]) -> str:
        fallback = self._fallback.generate_report(experiment)
        result = self._call(
            "你是方案进化报告生成器。输出一段中文总结（文本）。",
            f"实验数据: {fallback}",
        )
        if result and isinstance(result, dict) and result.get("summary"):
            return str(result["summary"])
        return fallback


def get_ai_advisor() -> AIAdvisorProvider:
    """返回可用 Advisor：LLM 可用 → LLM（带规则 fallback）；否则规则顾问。"""
    llm = LLMAdvisor()
    if llm.available():
        return llm
    return RuleBasedAdvisor()
