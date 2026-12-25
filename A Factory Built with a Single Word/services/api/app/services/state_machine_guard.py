"""DomainTransitionGuard - 统一状态转移守卫 (Phase A1).

集中管理所有实体的状态转换，包括：
- Order (订单)
- SimulationRun (仿真运行)
- Evolution (进化实验)
- TaskPlan (任务计划)

非法转换统一返回 DOMAIN_TRANSITION_INVALID，并记录审计日志。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from sqlalchemy.orm import Session

from app.database import new_id
from app.models import (
    DomainTransitionRule,
    Order,
    SimulationRun,
    TransitionAuditLog,
)
from app.services.business import ORDER_TRANSITIONS, ORDER_STATUSES
from app.shared import _utcnow


class TransitionDecision(Enum):
    ALLOWED = "ALLOWED"
    BLOCKED = "BLOCKED"
    CONDITIONAL = "CONDITIONAL"


class TransitionReason(Enum):
    VALID = "Valid transition"
    INVALID_STATUS = "Invalid status combination"
    RULE_NOT_FOUND = "Transition rule not found"
    CONDITION_FAILED = "Condition check failed"
    FORBIDDEN = "Transition is forbidden"
    ENTITY_NOT_FOUND = "Entity not found"
    UNKNOWN_ERROR = "Unknown error"


@dataclass
class TransitionResult:
    """状态转移检查结果。"""
    decision: TransitionDecision
    reason: TransitionReason
    message: str
    rule_id: str | None = None
    conditions_evaluated: dict[str, Any] | None = None


# SimulationRun 状态转换规则（内存缓存，与 ORDER_TRANSITIONS 保持一致）
SIMULATION_RUN_TRANSITIONS: dict[str, set[str]] = {
    "created": {"running"},
    "running": {"paused", "completed", "error"},
    "paused": {"running", "completed", "error"},
    "completed": set(),
    "error": set(),
}

SIMULATION_RUN_STATUSES = tuple(SIMULATION_RUN_TRANSITIONS.keys())


class DomainTransitionGuard:
    """统一状态转移守卫。

    所有状态变更必须经过此守卫进行校验，未注册的转换会被拒绝。
    支持规则动态配置和条件表达式评估。
    """

    def __init__(self, db: Session):
        self.db = db
        self._rules_cache: dict[str, dict[tuple[str, str], DomainTransitionRule]] = {}
        self._load_rules()

    def _load_rules(self) -> None:
        """从数据库加载所有激活的规则。"""
        rules = self.db.query(DomainTransitionRule).filter(
            DomainTransitionRule.is_active == True
        ).all()
        for rule in rules:
            key = rule.entity_type
            if key not in self._rules_cache:
                self._rules_cache[key] = {}
            self._rules_cache[key][(rule.from_status, rule.to_status)] = rule

    def check_transition(
        self,
        entity_type: str,
        entity_id: str,
        from_status: str | None,
        to_status: str,
        context: dict[str, Any] | None = None,
        triggered_by: str = "system",
    ) -> TransitionResult:
        """检查状态转换是否允许。

        Args:
            entity_type: 实体类型 (order, simulation_run, etc.)
            entity_id: 实体 ID
            from_status: 当前状态 (None 表示初始创建)
            to_status: 目标状态
            context: 额外的上下文信息
            triggered_by: 触发者 (user, system, scheduler)

        Returns:
            TransitionResult: 检查结果
        """
        context = context or {}
        triggered_by = triggered_by or "system"

        # 1. 首先检查内存中的硬编码规则（优先级最高）
        hardcoded_result = self._check_hardcoded_rule(
            entity_type, from_status, to_status
        )
        if hardcoded_result:
            self._record_audit(
                entity_type=entity_type,
                entity_id=entity_id,
                from_status=from_status,
                to_status=to_status,
                decision=hardcoded_result.decision,
                reason=hardcoded_result.message,
                triggered_by=triggered_by,
                conditions_evaluated=hardcoded_result.conditions_evaluated,
                correlation_id=context.get("correlation_id"),
                run_id=context.get("run_id"),
            )
            return hardcoded_result

        # 2. 检查数据库中的动态规则
        db_result = self._check_db_rule(
            entity_type, from_status, to_status, context
        )
        if db_result:
            self._record_audit(
                entity_type=entity_type,
                entity_id=entity_id,
                from_status=from_status,
                to_status=to_status,
                decision=db_result.decision,
                reason=db_result.message,
                triggered_by=triggered_by,
                conditions_evaluated=db_result.conditions_evaluated,
                correlation_id=context.get("correlation_id"),
                run_id=context.get("run_id"),
            )
            return db_result

        # 3. 未找到任何规则，拒绝转换
        result = TransitionResult(
            decision=TransitionDecision.BLOCKED,
            reason=TransitionReason.RULE_NOT_FOUND,
            message=f"No transition rule found for {entity_type}: {from_status} -> {to_status}",
        )
        self._record_audit(
            entity_type=entity_type,
            entity_id=entity_id,
            from_status=from_status,
            to_status=to_status,
            decision=result.decision,
            reason=result.message,
            triggered_by=triggered_by,
            correlation_id=context.get("correlation_id"),
            run_id=context.get("run_id"),
        )
        return result

    def _check_hardcoded_rule(
        self,
        entity_type: str,
        from_status: str | None,
        to_status: str,
    ) -> TransitionResult | None:
        """检查硬编码规则（Order、SimulationRun 等内置规则）。

        Returns:
            TransitionResult 如果找到规则，None 如果不是硬编码实体类型
        """
        if entity_type == "order":
            if from_status is None:
                # 初始创建总是允许
                return TransitionResult(
                    decision=TransitionDecision.ALLOWED,
                    reason=TransitionReason.VALID,
                    message="Initial order creation is always allowed",
                    conditions_evaluated={},
                )
            if to_status in ORDER_TRANSITIONS.get(from_status, set()):
                return TransitionResult(
                    decision=TransitionDecision.ALLOWED,
                    reason=TransitionReason.VALID,
                    message=f"Valid order transition: {from_status} -> {to_status}",
                    conditions_evaluated={},
                )
            return TransitionResult(
                decision=TransitionDecision.BLOCKED,
                reason=TransitionReason.INVALID_STATUS,
                message=f"Invalid order transition: {from_status} -> {to_status}. "
                        f"Allowed: {ORDER_TRANSITIONS.get(from_status, set())}",
                conditions_evaluated={},
            )

        if entity_type == "simulation_run":
            if from_status is None:
                return TransitionResult(
                    decision=TransitionDecision.ALLOWED,
                    reason=TransitionReason.VALID,
                    message="Initial simulation run creation is always allowed",
                    conditions_evaluated={},
                )
            if to_status in SIMULATION_RUN_TRANSITIONS.get(from_status, set()):
                return TransitionResult(
                    decision=TransitionDecision.ALLOWED,
                    reason=TransitionReason.VALID,
                    message=f"Valid simulation transition: {from_status} -> {to_status}",
                    conditions_evaluated={},
                )
            return TransitionResult(
                decision=TransitionDecision.BLOCKED,
                reason=TransitionReason.INVALID_STATUS,
                message=f"Invalid simulation transition: {from_status} -> {to_status}. "
                        f"Allowed: {SIMULATION_RUN_TRANSITIONS.get(from_status, set())}",
                conditions_evaluated={},
            )

        return None  # 非硬编码类型，交给 DB 检查

    def _check_db_rule(
        self,
        entity_type: str,
        from_status: str | None,
        to_status: str,
        context: dict[str, Any],
    ) -> TransitionResult | None:
        """检查数据库中的动态规则。"""
        if entity_type not in self._rules_cache:
            return None

        rule = self._rules_cache[entity_type].get((from_status or "", to_status))
        if not rule:
            return None

        # 评估允许条件
        allowed = self._evaluate_conditions(
            rule.allowed_conditions, context
        )

        # 评估禁止条件
        forbidden = self._evaluate_conditions(
            rule.forbidden_conditions, context
        )

        if forbidden:
            return TransitionResult(
                decision=TransitionDecision.BLOCKED,
                reason=TransitionReason.FORBIDDEN,
                message=f"Transition forbidden by rule: {rule.description}",
                rule_id=rule.id,
                conditions_evaluated={
                    "allowed_check": allowed,
                    "forbidden_check": forbidden,
                },
            )

        if not allowed:
            return TransitionResult(
                decision=TransitionDecision.BLOCKED,
                reason=TransitionReason.CONDITION_FAILED,
                message=f"Transition conditions not met: {rule.description}",
                rule_id=rule.id,
                conditions_evaluated={
                    "allowed_check": allowed,
                },
            )

        return TransitionResult(
            decision=TransitionDecision.ALLOWED,
            reason=TransitionReason.VALID,
            message=f"Valid transition via rule: {rule.description}",
            rule_id=rule.id,
            conditions_evaluated={
                "allowed_check": allowed,
            },
        )

    def _evaluate_conditions(
        self,
        conditions: dict[str, Any],
        context: dict[str, Any],
    ) -> bool:
        """评估条件表达式。

        支持的条件类型：
        - empty: 检查字段是否为空
        - not_empty: 检查字段是否非空
        - equals: 检查字段是否等于指定值
        - not_equals: 检查字段是否不等于指定值
        - gt: 检查字段是否大于指定值
        - lt: 检查字段是否小于指定值
        - in_list: 检查字段是否在列表中
        - not_in_list: 检查字段是否不在列表中
        - all_of: 所有条件都必须满足 (AND)
        - any_of: 任意条件满足即可 (OR)
        """
        if not conditions:
            return True  # 空条件表示总是满足

        condition_type = conditions.get("type")

        if condition_type == "empty":
            field = conditions.get("field")
            return not context.get(field)

        if condition_type == "not_empty":
            field = conditions.get("field")
            return bool(context.get(field))

        if condition_type == "equals":
            field = conditions.get("field")
            return context.get(field) == conditions.get("value")

        if condition_type == "not_equals":
            field = conditions.get("field")
            return context.get(field) != conditions.get("value")

        if condition_type == "gt":
            field = conditions.get("field")
            return context.get(field, 0) > conditions.get("value", 0)

        if condition_type == "lt":
            field = conditions.get("field")
            return context.get(field, 0) < conditions.get("value", 0)

        if condition_type == "in_list":
            field = conditions.get("field")
            return context.get(field) in conditions.get("values", [])

        if condition_type == "not_in_list":
            field = conditions.get("field")
            return context.get(field) not in conditions.get("values", [])

        if condition_type == "all_of":
            sub_conditions = conditions.get("conditions", [])
            return all(
                self._evaluate_conditions(c, context) for c in sub_conditions
            )

        if condition_type == "any_of":
            sub_conditions = conditions.get("conditions", [])
            return any(
                self._evaluate_conditions(c, context) for c in sub_conditions
            )

        return True  # 未知条件类型默认为满足

    def _record_audit(
        self,
        entity_type: str,
        entity_id: str,
        from_status: str | None,
        to_status: str,
        decision: TransitionDecision,
        reason: str,
        triggered_by: str,
        conditions_evaluated: dict[str, Any] | None = None,
        correlation_id: str | None = None,
        run_id: str | None = None,
    ) -> None:
        """记录审计日志。"""
        # 获取序列号
        last_audit = (
            self.db.query(TransitionAuditLog)
            .filter(
                TransitionAuditLog.entity_type == entity_type,
                TransitionAuditLog.entity_id == entity_id,
            )
            .order_by(TransitionAuditLog.sequence.desc())
            .first()
        )
        next_sequence = (last_audit.sequence + 1) if last_audit else 1

        audit = TransitionAuditLog(
            id=new_id(),
            sequence=next_sequence,
            entity_type=entity_type,
            entity_id=entity_id,
            from_status=from_status,
            to_status=to_status,
            triggered_by=triggered_by,
            guard_decision=decision.value,
            reason=reason,
            conditions_evaluated=conditions_evaluated or {},
            correlation_id=correlation_id,
            run_id=run_id,
        )
        self.db.add(audit)
        # 不在这里 commit，由调用方控制事务

    def validate_and_record(
        self,
        entity_type: str,
        entity_id: str,
        from_status: str | None,
        to_status: str,
        context: dict[str, Any] | None = None,
        triggered_by: str = "system",
    ) -> TransitionResult:
        """检查并记录状态转移（原子操作）。

        返回检查结果，同时在数据库中记录审计日志。
        """
        result = self.check_transition(
            entity_type=entity_type,
            entity_id=entity_id,
            from_status=from_status,
            to_status=to_status,
            context=context,
            triggered_by=triggered_by,
        )
        self.db.commit()
        return result


# =============================================================================
# 便捷函数
# =============================================================================

def validate_order_transition(
    db: Session,
    order_id: str,
    from_status: str,
    to_status: str,
    triggered_by: str = "system",
) -> TransitionResult:
    """便捷函数：验证订单状态转移。"""
    guard = DomainTransitionGuard(db)
    return guard.validate_and_record(
        entity_type="order",
        entity_id=order_id,
        from_status=from_status,
        to_status=to_status,
        triggered_by=triggered_by,
    )


def validate_simulation_transition(
    db: Session,
    run_id: str,
    from_status: str,
    to_status: str,
    triggered_by: str = "system",
    correlation_id: str | None = None,
) -> TransitionResult:
    """便捷函数：验证仿真运行状态转移。"""
    guard = DomainTransitionGuard(db)
    return guard.validate_and_record(
        entity_type="simulation_run",
        entity_id=run_id,
        from_status=from_status,
        to_status=to_status,
        context={"correlation_id": correlation_id} if correlation_id else None,
        triggered_by=triggered_by,
    )


def seed_default_rules(db: Session) -> None:
    """初始化默认的状态转移规则。

    对于硬编码的实体类型（Order、SimulationRun），规则已经在代码中定义。
    此函数用于初始化数据库中可能需要的扩展规则。
    """
    # 检查是否已有规则
    existing = db.query(DomainTransitionRule).first()
    if existing:
        return

    # 为 SimulationRun 添加一些扩展规则（如需要）
    # 目前 Order 和 SimulationRun 都使用硬编码规则

    # 示例：添加一个需要在特定条件下才能取消的规则
    # （这里只是占位，实际规则根据业务需求配置）
    pass
