"""diagnosis.py — DiagnosisRuleEngine（Phase E1，方案五十七~五十九）

12 类规则诊断，全部消费真实 Metrics（MetricProjection / run.metrics），
AI 只解释真实指标（不造数）。输出结构化：
summary / findings / rootCauses / affectedEntities / recommendedVariables / confidence。
"""

from __future__ import annotations

from typing import Any


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def diagnose(metrics: dict[str, Any], projection: dict[str, Any] | None = None) -> dict[str, Any]:
    """运行 12 类规则诊断。metrics 来自 run.metrics（实时缓存），projection 为事件账本投影。"""
    findings: list[dict[str, Any]] = []
    m = metrics or {}
    p = projection or {}

    throughput = _num(m.get("item_throughput_per_hour") or m.get("throughput_per_hour"))
    order_rate = _num(m.get("order_completion_rate"))
    avg_wait = _num(m.get("average_wait_seconds"))
    congestion = _num(m.get("congestion_count"))
    agv_util = _num(m.get("agv_utilization"))
    arm_util = _num(m.get("arm_utilization_rate"))
    timeout_rate = _num(m.get("order_timeout_rate"))
    deadlock_active = _num(m.get("deadlock_active_count"))
    energy = _num(m.get("energy_total_kwh") or m.get("energy"))
    orders_total = _num(p.get("orders_total") or m.get("orders_total"))

    # 1. LOW_THROUGHPUT
    if orders_total > 0 and throughput == 0 and _num(m.get("orders_completed")) == 0:
        findings.append({
            "code": "LOW_THROUGHPUT", "severity": "error",
            "message": "无订单完成，吞吐为零",
            "rootCause": "设备未投入作业或任务未释放",
            "affectedEntities": ["AGV", "Workcell"],
            "recommendedVariables": ["agv_waiting_weight", "task_release_rate"],
        })
    elif order_rate < 0.5 and orders_total > 0:
        findings.append({
            "code": "LOW_THROUGHPUT", "severity": "warning",
            "message": f"订单完成率 {order_rate:.0%} 偏低",
            "rootCause": "任务分配或产能不足",
            "affectedEntities": ["Order", "AGV"],
            "recommendedVariables": ["agv_count", "reservation_window"],
        })

    # 2. HIGH_ORDER_CYCLE
    if avg_wait > 300:
        findings.append({
            "code": "HIGH_ORDER_CYCLE", "severity": "warning",
            "message": f"平均等待 {avg_wait:.0f}s 超过 300s",
            "rootCause": "站点排队或 AGV 供不应求",
            "affectedEntities": ["Order", "Workcell"],
            "recommendedVariables": ["pick_station_count", "agv_waiting_weight"],
        })

    # 3. AGV_CONGESTION
    if congestion > 10:
        findings.append({
            "code": "AGV_CONGESTION", "severity": "warning",
            "message": f"拥堵 {int(congestion)} 次",
            "rootCause": "路网容量不足或单向约束冲突",
            "affectedEntities": ["AGV", "NavigationGraph"],
            "recommendedVariables": ["reservation_window", "intersection_penalty"],
        })

    # 4. AGV_HIGH_WAIT
    if _num(m.get("pending_wait_seconds")) > 120:
        findings.append({
            "code": "AGV_HIGH_WAIT", "severity": "warning",
            "message": "任务派单等待时间过长",
            "rootCause": "调度优先级或 AGV 分配不均",
            "affectedEntities": ["AGV", "Task"],
            "recommendedVariables": ["agv_waiting_weight", "battery_weight"],
        })

    # 5. AGV_LOW_UTILIZATION
    if 0 < agv_util < 0.4:
        findings.append({
            "code": "AGV_LOW_UTILIZATION", "severity": "warning",
            "message": f"AGV 利用率 {agv_util:.0%} 偏低",
            "rootCause": "任务量不足或 AGV 过剩",
            "affectedEntities": ["AGV"],
            "recommendedVariables": ["agv_count", "speed"],
        })

    # 6. ROBOT_LOW_UTILIZATION
    if 0 < arm_util < 0.3:
        findings.append({
            "code": "ROBOT_LOW_UTILIZATION", "severity": "warning",
            "message": f"机械臂利用率 {arm_util:.0%} 偏低",
            "rootCause": "工位负载不足或等待 AGV",
            "affectedEntities": ["RobotArm", "Workcell"],
            "recommendedVariables": ["arm_util_weight", "workcell_queue"],
        })

    # 7. ROBOT_IMBALANCE
    arm_metrics = m.get("arm_metrics") or []
    if isinstance(arm_metrics, list) and len(arm_metrics) >= 2:
        usages = [_num(a.get("utilization")) for a in arm_metrics if isinstance(a, dict)]
        if usages and max(usages) - min(usages) > 0.5:
            findings.append({
                "code": "ROBOT_IMBALANCE", "severity": "warning",
                "message": f"机械臂利用率不均衡（{min(usages):.0%}~{max(usages):.0%}）",
                "rootCause": "任务分配未按机械臂负载均衡",
                "affectedEntities": ["RobotArm"],
                "recommendedVariables": ["robot_load_balance"],
            })

    # 8. WORKCELL_QUEUE
    if _num(m.get("max_workcell_queue")) > 6 or _num(m.get("workcell_waiting_count")) > 6:
        findings.append({
            "code": "WORKCELL_QUEUE", "severity": "warning",
            "message": "Workcell 排队积压",
            "rootCause": "工位处理能力不足",
            "affectedEntities": ["Workcell"],
            "recommendedVariables": ["max_workcell_queue", "pick_station_count"],
        })

    # 9. CHARGING_BOTTLENECK
    charging_ratio = _num(m.get("agv_charging_count")) / max(_num(m.get("agv_total_count")), 1)
    if charging_ratio > 0.5:
        findings.append({
            "code": "CHARGING_BOTTLENECK", "severity": "warning",
            "message": f"{charging_ratio:.0%} AGV 处于充电，充电桩可能不足",
            "rootCause": "充电桩数量或充电阈值配置不当",
            "affectedEntities": ["ChargingStation", "AGV"],
            "recommendedVariables": ["charge_threshold", "charger_count"],
        })

    # 10. DEADLOCK
    if deadlock_active > 0:
        findings.append({
            "code": "DEADLOCK", "severity": "error",
            "message": f"{int(deadlock_active)} 台 AGV 持续阻塞（活跃死锁）",
            "rootCause": "交通死锁未及时恢复",
            "affectedEntities": ["AGV", "NavigationGraph"],
            "recommendedVariables": ["reservation_window", "replanning_penalty"],
        })

    # 11. ORDER_TIMEOUT
    if timeout_rate > 0.1:
        findings.append({
            "code": "ORDER_TIMEOUT", "severity": "warning",
            "message": f"订单超时率 {timeout_rate:.0%} 超过 10%",
            "rootCause": "订单 deadline 与产能不匹配",
            "affectedEntities": ["Order"],
            "recommendedVariables": ["order_timeout_rate", "agv_waiting_weight"],
        })

    # 12. ENERGY_HIGH
    if energy > 0 and orders_total > 0 and energy / max(orders_total, 1) > 0.5:
        findings.append({
            "code": "ENERGY_HIGH", "severity": "warning",
            "message": "单位订单能耗偏高",
            "rootCause": "空驶或绕行过多",
            "affectedEntities": ["AGV"],
            "recommendedVariables": ["energy_weight", "empty_rate"],
        })

    findings.sort(key=lambda f: 0 if f["severity"] == "error" else 1)
    summary = (
        "运行健康，未发现显著瓶颈" if not findings
        else f"发现 {len(findings)} 项问题（{sum(1 for f in findings if f['severity'] == 'error')} 项严重）"
    )
    return {
        "summary": summary,
        "findings": findings,
        "rootCauses": list({f["rootCause"] for f in findings}),
        "affectedEntities": sorted({e for f in findings for e in f["affectedEntities"]}),
        "recommendedVariables": sorted({v for f in findings for v in f["recommendedVariables"]}),
        "confidence": 95 if findings else 80,
        "source": "metric_projection" if (p or {}).get("orders_total") else "runtime_metrics",
    }
