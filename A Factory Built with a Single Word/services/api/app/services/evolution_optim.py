"""方案进化优化核心：目标/约束/变量/Fitness/Pareto/NSGA-II/随机搜索/诊断规则/意图解析。

所有 Candidate 指标必须来自 Simulation Engine（headless），禁止猜测/Mock。
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Any

# ============================================================
# 优化变量定义（V1 只优化策略参数；Layout 预留 V2）
# ============================================================

VARIABLE_SPACE: dict[str, dict[str, Any]] = {
    # Dispatch
    "agv_distance_weight": {"min": 0.5, "max": 2.0, "step": 0.05, "type": "float", "default": 1.0},
    "agv_battery_weight": {"min": 0.5, "max": 3.0, "step": 0.1, "type": "float", "default": 2.0},
    "agv_waiting_weight": {"min": 0.0, "max": 2.0, "step": 0.05, "type": "float", "default": 0.5},
    "task_priority_weight": {"min": 0.0, "max": 2.0, "step": 0.05, "type": "float", "default": 0.5},
    "workcell_distance_weight": {"min": 0.5, "max": 2.0, "step": 0.05, "type": "float", "default": 1.0},
    "workcell_queue_weight": {"min": 0.0, "max": 2.0, "step": 0.05, "type": "float", "default": 1.0},
    "workcell_utilization_weight": {"min": 0.0, "max": 2.0, "step": 0.05, "type": "float", "default": 0.8},
    # Navigation
    "distance_weight": {"min": 0.5, "max": 2.0, "step": 0.05, "type": "float", "default": 1.0},
    "congestion_penalty": {"min": 0.0, "max": 2.0, "step": 0.05, "type": "float", "default": 0.6},
    "reservation_window": {"min": 1.0, "max": 6.0, "step": 0.1, "type": "float", "default": 2.0},
    "waiting_penalty": {"min": 0.0, "max": 2.0, "step": 0.05, "type": "float", "default": 0.4},
    "replan_threshold": {"min": 2.0, "max": 8.0, "step": 0.2, "type": "float", "default": 4.0},
    "intersection_penalty": {"min": 0.0, "max": 2.0, "step": 0.05, "type": "float", "default": 0.5},
    # Energy
    "charge_start_threshold": {"min": 10.0, "max": 30.0, "step": 1.0, "type": "float", "default": 20.0},
    "charge_stop_threshold": {"min": 70.0, "max": 95.0, "step": 1.0, "type": "float", "default": 85.0},
    "charging_queue_weight": {"min": 0.0, "max": 2.0, "step": 0.05, "type": "float", "default": 1.0},
    # Workcell
    "queue_timeout": {"min": 20.0, "max": 80.0, "step": 2.0, "type": "float", "default": 45.0},
    "switch_threshold": {"min": 10.0, "max": 40.0, "step": 1.0, "type": "float", "default": 20.0},
    "robot_load_balance_weight": {"min": 0.0, "max": 2.0, "step": 0.05, "type": "float", "default": 0.6},
    # Speed
    "speed": {"min": 1.1, "max": 2.2, "step": 0.05, "type": "float", "default": 1.55},
    "charge_threshold": {"min": 10.0, "max": 30.0, "step": 1.0, "type": "float", "default": 18.0},
}

# V1 仿真引擎当前真实消费的策略参数（用于消除无效空转维度，加速收敛）
ACTIVE_ENGINE_VARIABLES: list[str] = [
    "speed",
    "agv_distance_weight",
    "agv_battery_weight",
    "charge_threshold",
]

# Layout 变量（V2 预留：不参与 V1 搜索）
LAYOUT_VARIABLES = ["agv_count", "robot_count", "workcell_position", "charging_position", "traffic_direction", "rack_layout"]


def select_effective_variables(
    findings: list[dict[str, Any]] | None = None,
    requested: list[str] | None = None,
) -> list[str]:
    """根据诊断瓶颈自动聚焦到仿真引擎真实生效的关键参数。"""
    if requested:
        valid = [v for v in requested if v in VARIABLE_SPACE]
        if valid:
            return valid
    focused: list[str] = []
    for f in findings or []:
        for v in f.get("recommended_variables") or []:
            if v in ACTIVE_ENGINE_VARIABLES and v not in focused:
                focused.append(v)
    # 保证至少有 2 个有效可控维度用于多目标权衡；否则回退至全部生效参数
    if len(focused) < 2:
        return list(ACTIVE_ENGINE_VARIABLES)
    return focused

# ============================================================
# 目标定义
# ============================================================

OBJECTIVE_PRESETS: dict[str, dict[str, Any]] = {
    "THROUGHPUT_FIRST": {
        "label": "吞吐优先",
        "objectives": [
            {"key": "item_throughput", "direction": "max", "weight": 1.0},
            {"key": "order_cycle_time", "direction": "min", "weight": 0.4},
        ],
    },
    "TIME_FIRST": {
        "label": "时效优先",
        "objectives": [
            {"key": "order_cycle_time", "direction": "min", "weight": 1.0},
            {"key": "order_completion_rate", "direction": "max", "weight": 0.7},
        ],
    },
    "ENERGY_FIRST": {
        "label": "节能优先",
        "objectives": [
            {"key": "energy_per_order", "direction": "min", "weight": 1.0},
            {"key": "item_throughput", "direction": "max", "weight": 0.4},
        ],
    },
    "STABILITY_FIRST": {
        "label": "稳定优先",
        "objectives": [
            {"key": "congestion", "direction": "min", "weight": 1.0},
            {"key": "agv_waiting", "direction": "min", "weight": 0.8},
            {"key": "item_throughput", "direction": "max", "weight": 0.5},
        ],
    },
    "BALANCED": {
        "label": "均衡优化",
        "objectives": [
            {"key": "item_throughput", "direction": "max", "weight": 1.0},
            {"key": "order_cycle_time", "direction": "min", "weight": 1.0},
            {"key": "congestion", "direction": "min", "weight": 0.6},
            {"key": "energy_per_order", "direction": "min", "weight": 0.4},
        ],
    },
}

OBJECTIVE_DEFS: dict[str, dict[str, Any]] = {
    "item_throughput": {"label": "货物吞吐量", "direction": "max", "metric": "item_throughput_per_hour"},
    "order_throughput": {"label": "订单吞吐量", "direction": "max", "metric": "order_throughput_per_hour"},
    "order_cycle_time": {"label": "订单周期", "direction": "min", "metric": "average_duration"},
    "order_completion_rate": {"label": "订单完成率", "direction": "max", "metric": "order_completion_rate"},
    "agv_waiting": {"label": "AGV 平均等待", "direction": "min", "metric": "average_wait_seconds"},
    "congestion": {"label": "拥堵次数", "direction": "min", "metric": "congestion_count"},
    "agv_utilization": {"label": "AGV 利用率", "direction": "max", "metric": "agv_utilization"},
    "robot_utilization": {"label": "机械臂利用率", "direction": "max", "metric": "arm_utilization_rate"},
    "robot_load_balance": {"label": "机械臂负载均衡", "direction": "max", "metric": "arm_load_balance"},
    "energy": {"label": "总能耗", "direction": "min", "metric": "energy"},
    "energy_per_order": {"label": "单位订单能耗", "direction": "min", "metric": "energy_per_completed_order"},
    "empty_rate": {"label": "AGV 空驶率", "direction": "min", "metric": "agv_idle_rate"},
}

# ============================================================
# 约束定义
# ============================================================

CONSTRAINT_DEFS: dict[str, dict[str, Any]] = {
    # 碰撞数（引擎安全机制保证恒 0；collision_avoided 是避让成功次数，不是碰撞）
    "collision_free": {"label": "无碰撞", "metric": "collision_count", "op": "eq", "value": 0, "hard": True},
    # 持续死锁数（引擎自动检测并解决死锁；deadlock_count 是防护触发次数，不算失败）
    "deadlock_free": {"label": "无死锁", "metric": "deadlock_active_count", "op": "eq", "value": 0, "hard": True},
    "order_timeout_rate": {"label": "订单超时率", "metric": "order_timeout_rate", "op": "lte", "value": 0.1, "hard": False},
    "min_battery": {"label": "最低电量", "metric": "avg_battery", "op": "gte", "value": 15.0, "hard": False},
    "robot_util_max": {"label": "机械臂利用率上限", "metric": "arm_utilization_rate", "op": "lte", "value": 0.95, "hard": False},
    "max_workcell_queue": {"label": "Workcell 队列上限", "metric": "max_workcell_queue", "op": "lte", "value": 6, "hard": False},
    "agv_count_max": {"label": "AGV 数量上限", "metric": "agv_total_count", "op": "lte", "value": 12, "hard": False},
}


@dataclass
class Objective:
    key: str
    direction: str = "max"  # max | min
    weight: float = 1.0

    def fitness_from(self, metrics: dict[str, Any], baseline: dict[str, Any] | None) -> float:
        """归一化适应度：max → 值/基线（无基线用值本身）；min → 1/(1+值)。"""
        value = float(metrics.get(OBJECTIVE_DEFS.get(self.key, {}).get("metric", self.key), 0) or 0)
        if self.direction == "max":
            if baseline is not None:
                base = float(baseline.get(OBJECTIVE_DEFS.get(self.key, {}).get("metric", self.key), 0) or 0)
                if base > 0:
                    return value / base
            return value
        # min → 逆归一化
        return 1.0 / (1.0 + value)


@dataclass
class Constraint:
    key: str
    op: str = "lte"
    value: float = 0.0
    hard: bool = False

    def violated(self, metrics: dict[str, Any]) -> bool:
        metric = CONSTRAINT_DEFS.get(self.key, {}).get("metric", self.key)
        actual = float(metrics.get(metric, 0) or 0)
        if self.op == "eq":
            return abs(actual - self.value) > 1e-6
        if self.op == "lte":
            return actual > self.value
        if self.op == "gte":
            return actual < self.value
        return False


# ============================================================
# DiagnosticRuleEngine（确定性瓶颈诊断）
# ============================================================

DIAGNOSTIC_RULES: dict[str, dict[str, Any]] = {
    "WORKCELL_BOTTLENECK": {
        "label": "Workcell 瓶颈",
        "metric": "workcell_queue_length",
        "threshold": 2.0,
        "direction": "gt",
        "severity": "high",
        "recommended_variables": ["workcell_queue_weight", "queue_timeout", "switch_threshold", "workcell_distance_weight"],
    },
    "ROBOT_LOAD_IMBALANCE": {
        "label": "机械臂负载不均",
        "metric": "arm_load_balance",
        "threshold": 0.25,
        "direction": "lt",
        "severity": "medium",
        "recommended_variables": ["robot_load_balance_weight", "workcell_utilization_weight"],
    },
    "AGV_HIGH_WAIT": {
        "label": "AGV 等待过高",
        "metric": "average_wait_seconds",
        "threshold": 12.0,
        "direction": "gt",
        "severity": "high",
        "recommended_variables": ["agv_waiting_weight", "reservation_window", "waiting_penalty", "intersection_penalty"],
    },
    "AGV_HIGH_EMPTY_RATE": {
        "label": "AGV 空驶率高",
        "metric": "agv_idle_rate",
        "threshold": 0.45,
        "direction": "gt",
        "severity": "medium",
        "recommended_variables": ["agv_distance_weight", "task_priority_weight"],
    },
    "TRAFFIC_CONGESTION": {
        "label": "交通拥堵",
        "metric": "congestion_count",
        "threshold": 20.0,
        "direction": "gt",
        "severity": "high",
        "recommended_variables": ["congestion_penalty", "replan_threshold", "distance_weight"],
    },
    "LOW_THROUGHPUT": {
        "label": "吞吐不足",
        "metric": "item_throughput_per_hour",
        "threshold": 50.0,
        "direction": "lt",
        "severity": "high",
        "recommended_variables": ["speed", "charge_threshold", "agv_distance_weight"],
    },
    "HIGH_ORDER_CYCLE": {
        "label": "订单周期过长",
        "metric": "average_duration",
        "threshold": 60.0,
        "direction": "gt",
        "severity": "medium",
        "recommended_variables": ["speed", "queue_timeout", "agv_waiting_weight"],
    },
    "ENERGY_INEFFICIENCY": {
        "label": "能耗偏高",
        "metric": "energy_per_completed_order",
        "threshold": 2.0,
        "direction": "gt",
        "severity": "low",
        "recommended_variables": ["charge_start_threshold", "charge_stop_threshold", "speed"],
    },
}


def run_diagnosis(metrics: dict[str, Any], baseline: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """确定性规则诊断（无 AI 也可用）。返回 DiagnosticFinding 列表。"""
    findings: list[dict[str, Any]] = []
    for rule_key, rule in DIAGNOSTIC_RULES.items():
        value = float(metrics.get(rule["metric"], 0) or 0)
        hit = value > rule["threshold"] if rule["direction"] == "gt" else value < rule["threshold"]
        if not hit:
            continue
        base = float((baseline or {}).get(rule["metric"], 0) or 0)
        findings.append(
            {
                "id": f"FIND-{rule_key}",
                "type": rule_key,
                "label": rule["label"],
                "severity": rule["severity"],
                "metric": rule["metric"],
                "value": round(value, 2),
                "baseline": round(base, 2),
                "impact": f"{rule['label']}：当前 {round(value, 2)}（基线 {round(base, 2)}）",
                "recommended_variables": rule["recommended_variables"],
            }
        )
    # 按严重度排序
    order = {"high": 0, "medium": 1, "low": 2}
    findings.sort(key=lambda f: order.get(f["severity"], 3))
    return findings


# ============================================================
# RuleBasedIntentParser（无 AI 意图解析）
# ============================================================

KEYWORD_INTENTS: list[tuple[list[str], dict[str, Any]]] = [
    (["吞吐", "throughput", "产量", "提升", "increase"], {"objective": "item_throughput", "direction": "max"}),
    (["时效", "周期", "cycle", "更快", "time"], {"objective": "order_cycle_time", "direction": "min"}),
    (["能耗", "节能", "energy", "省电"], {"objective": "energy_per_order", "direction": "min"}),
    (["拥堵", "congestion", "堵"], {"objective": "congestion", "direction": "min"}),
    (["稳定", "stability"], {"objective": "congestion", "direction": "min"}),
    (["均衡", "balanced", "平衡"], {"objective": "item_throughput", "direction": "max"}),
]


def parse_intent(text: str) -> dict[str, Any]:
    """规则意图解析：自然语言 → objectives/constraints/fixed_variables/preferences。"""
    lowered = text.lower()
    objectives: list[dict[str, Any]] = []
    constraints: list[dict[str, Any]] = []
    fixed: dict[str, Any] = {}

    for keywords, intent in KEYWORD_INTENTS:
        if any(k in lowered for k in keywords):
            if intent["objective"] == "item_throughput":
                objectives.append({"key": "item_throughput", "direction": "max", "weight": 1.0})
            elif intent["objective"] == "order_cycle_time":
                objectives.append({"key": "order_cycle_time", "direction": "min", "weight": 1.0})
            elif intent["objective"] == "energy_per_order":
                objectives.append({"key": "energy_per_order", "direction": "min", "weight": 1.0})
            elif intent["objective"] == "congestion":
                objectives.append({"key": "congestion", "direction": "min", "weight": 1.0})

    # 百分比目标：如"提升20%" → throughput 目标权重提升
    import re
    pct = re.search(r"(\d+)\s*%", lowered)
    if pct:
        pct_val = float(pct.group(1))
        for obj in objectives:
            if obj["key"] == "item_throughput":
                obj["target_improvement"] = pct_val / 100.0

    # 约束：不增加 AGV → agv_count_max 固定
    if "不增加" in lowered and ("agv" in lowered or "agv" in text.lower() or "车辆" in lowered):
        fixed["agv_count_max"] = True
        constraints.append({"key": "agv_count_max", "op": "lte", "value": 12, "hard": True})
    if "拥堵" in lowered:
        constraints.append({"key": "collision_free", "op": "eq", "value": 0, "hard": True})

    if not objectives:
        objectives = [{"key": "item_throughput", "direction": "max", "weight": 1.0},
                      {"key": "order_cycle_time", "direction": "min", "weight": 0.6},
                      {"key": "congestion", "direction": "min", "weight": 0.4}]

    return {
        "objectives": objectives,
        "constraints": constraints,
        "fixed_variables": fixed,
        "preferences": {"preset": "CUSTOM"},
        "parsed": True,
    }


# ============================================================
# Pareto / Fitness
# ============================================================

def non_dominated_rank(objectives_values: list[list[float]], directions: list[str]) -> list[tuple[int, float]]:
    """快速非支配排序 + 拥挤距离（NSGA-II）。返回 [(rank, crowding_distance)]。"""
    n = len(objectives_values)
    if n == 0:
        return []
    dominates = [[False] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            better_i = worse_i = False
            for k, direction in enumerate(directions):
                vi, vj = objectives_values[i][k], objectives_values[j][k]
                if direction == "max":
                    if vi > vj:
                        better_i = True
                    elif vi < vj:
                        worse_i = True
                else:
                    if vi < vj:
                        better_i = True
                    elif vi > vj:
                        worse_i = True
            if better_i and not worse_i:
                dominates[i][j] = True

    ranks = [0] * n
    dominated_count = [0] * n
    dominated_by: list[list[int]] = [[] for _ in range(n)]
    front: list[list[int]] = []
    for i in range(n):
        for j in range(n):
            if dominates[i][j]:
                dominated_by[j].append(i)
                dominated_count[j] += 1
        if dominated_count[i] == 0:
            ranks[i] = 0
    current: list[int] = [i for i in range(n) if dominated_count[i] == 0]
    front.append(current)
    rank_idx = 0
    while current:
        next_front: list[int] = []
        for i in current:
            for j in dominated_by[i]:
                dominated_count[j] -= 1
                if dominated_count[j] == 0:
                    next_front.append(j)
        rank_idx += 1
        if next_front:
            front.append(next_front)
        current = next_front
    for idx, f in enumerate(front):
        for i in f:
            ranks[i] = idx

    # 拥挤距离
    crowding = [0.0] * n
    for f in front:
        f_len = len(f)
        if f_len <= 2:
            for i in f:
                crowding[i] = float("inf")
            continue
        for k in range(len(directions)):
            f_sorted = sorted(f, key=lambda i: objectives_values[i][k])
            crowding[f_sorted[0]] = float("inf")
            crowding[f_sorted[-1]] = float("inf")
            min_v = objectives_values[f_sorted[0]][k]
            max_v = objectives_values[f_sorted[-1]][k]
            span = max_v - min_v
            if span <= 1e-9:
                continue
            for idx in range(1, f_len - 1):
                crowding[f_sorted[idx]] += (objectives_values[f_sorted[idx + 1]][k] - objectives_values[f_sorted[idx - 1]][k]) / span

    return [(ranks[i], crowding[i]) for i in range(n)]


# ============================================================
# Optimizer 接口 + 实现
# ============================================================

class Optimizer:
    """Optimizer Interface：generateInitialPopulation / ask / tell / isFinished / getParetoFront。"""

    def __init__(self, variables: list[str], objectives: list[Objective], constraints: list[Constraint],
                 population_size: int, generations: int, seed: int = 42):
        self.variables = variables
        self.objectives = objectives
        self.constraints = constraints
        self.population_size = population_size
        self.generations = generations
        self.seed = seed
        self.rng = random.Random(seed)
        self.current_generation = 0
        self.population: list[dict[str, Any]] = []  # {parameters, metrics, fitness, violations}
        self.pending: list[dict[str, Any]] = []
        self.finished = False

    # -- 子类实现 --
    def generate_individual(self) -> dict[str, float]:
        raise NotImplementedError

    def crossover(self, p1: dict[str, float], p2: dict[str, float]) -> dict[str, float]:
        raise NotImplementedError

    def mutate(self, genome: dict[str, float]) -> dict[str, float]:
        raise NotImplementedError

    # -- 公共流程 --
    def generate_initial_population(self) -> list[dict[str, float]]:
        return [self.generate_individual() for _ in range(self.population_size)]

    def ask(self) -> list[dict[str, float]]:
        """返回待评估的基因组列表。"""
        if self.current_generation == 0 and not self.population:
            return self.generate_initial_population()
        # 上一代评估完成 → 生成下一代
        if self.pending:
            return [p["parameters"] for p in self.pending]
        if self.current_generation >= self.generations:
            self.finished = True
            return []
        return self._next_generation()

    def tell(self, results: list[dict[str, Any]]) -> None:
        """接收评估结果（{parameters, metrics, violations, fitness}）。"""
        for res in results:
            self.population.append(res)
        self.pending = []
        self.current_generation += 1

    def _next_generation(self) -> list[dict[str, float]]:
        # 非支配排序 + 拥挤距离 → 锦标赛选择 → 交叉/变异
        if not self.population:
            return []
        dirs = [o.direction for o in self.objectives]
        obj_values = [
            [float(entry.get("fitness", {}).get(o.key, 0) or 0) for o in self.objectives]
            for entry in self.population
        ]
        ranks = non_dominated_rank(obj_values, dirs)
        for entry, (rank, crowd) in zip(self.population, ranks):
            entry["_rank"] = rank
            entry["_crowd"] = crowd

        def select() -> dict[str, float]:
            pool = self.rng.sample(self.population, 2)
            pool.sort(key=lambda e: (e["_rank"], -e["_crowd"]))
            return pool[0]["parameters"]

        next_gen: list[dict[str, float]] = []
        while len(next_gen) < self.population_size:
            p1, p2 = select(), select()
            child = self.crossover(p1, p2)
            if self.rng.random() < 0.7:
                child = self.mutate(child)
            next_gen.append(child)
        return next_gen[: self.population_size]

    def is_finished(self) -> bool:
        return self.finished

    def get_pareto_front(self) -> list[dict[str, Any]]:
        valid = [e for e in self.population if not e.get("violations")]
        if not valid:
            return []
        dirs = [o.direction for o in self.objectives]
        obj_values = [[float(e.get("fitness", {}).get(o.key, 0) or 0) for o in self.objectives] for e in valid]
        ranks = non_dominated_rank(obj_values, dirs)
        return [e for e, (r, _) in zip(valid, ranks) if r == 0]


class RandomSearchOptimizer(Optimizer):
    def generate_individual(self) -> dict[str, float]:
        return {v: self._sample_var(v) for v in self.variables}

    def _sample_var(self, name: str) -> float:
        space = VARIABLE_SPACE.get(name, {})
        lo, hi = float(space.get("min", 0.5)), float(space.get("max", 2.0))
        step = float(space.get("step", 0.05))
        value = self.rng.uniform(lo, hi)
        return round(math.floor(value / step) * step, 3)

    def crossover(self, p1, p2):
        return {v: (p1[v] if self.rng.random() < 0.5 else p2[v]) for v in self.variables}

    def mutate(self, genome):
        mutated = dict(genome)
        for v in self.variables:
            if self.rng.random() < 0.2:
                mutated[v] = self._sample_var(v)
        return mutated


class NSGA2Optimizer(RandomSearchOptimizer):
    """NSGA-II：非支配排序 + 拥挤距离 + 锦标赛选择 + 均匀交叉 + 高斯变异。"""

    def __init__(self, *args, mutation_rate: float = 0.2, crossover_rate: float = 0.8, **kwargs):
        super().__init__(*args, **kwargs)
        self.mutation_rate = mutation_rate
        self.crossover_rate = crossover_rate

    def crossover(self, p1, p2):
        if self.rng.random() >= self.crossover_rate:
            return dict(p1)
        return {v: (p1[v] if self.rng.random() < 0.5 else p2[v]) for v in self.variables}

    def mutate(self, genome):
        mutated = dict(genome)
        for v in self.variables:
            if self.rng.random() < self.mutation_rate:
                space = VARIABLE_SPACE.get(v, {})
                lo, hi = float(space.get("min", 0.5)), float(space.get("max", 2.0))
                span = hi - lo
                mutated[v] = max(lo, min(hi, mutated[v] + self.rng.gauss(0, span * 0.1)))
                step = float(space.get("step", 0.05))
                mutated[v] = round(math.floor(mutated[v] / step) * step, 3)
        return mutated


def build_objectives(preset: str, custom: list[dict[str, Any]] | None = None) -> list[Objective]:
    if custom:
        return [Objective(o["key"], o.get("direction", "max"), float(o.get("weight", 1.0))) for o in custom]
    preset_def = OBJECTIVE_PRESETS.get(preset, OBJECTIVE_PRESETS["BALANCED"])
    return [Objective(o["key"], o["direction"], float(o["weight"])) for o in preset_def["objectives"]]


def build_constraints(raw: list[dict[str, Any]] | None) -> list[Constraint]:
    if not raw:
        # 默认硬约束：无碰撞 + 无死锁
        return [Constraint("collision_free", "eq", 0, True), Constraint("deadlock_free", "eq", 0, True)]
    result: list[Constraint] = []
    for c in raw:
        result.append(Constraint(c.get("key", "collision_free"), c.get("op", "lte"), float(c.get("value", 0)), bool(c.get("hard", False))))
    # 始终附加硬约束
    for hard in ("collision_free", "deadlock_free"):
        if not any(c.key == hard for c in result):
            result.append(Constraint(hard, "eq", 0, True))
    return result
