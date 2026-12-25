"""SimulationPreflight - 仿真前检查 (Phase A2).

启动仿真前统一检查所有前置条件：
- 场景连通性
- 路网有效性
- 资源充足性
- 订单数据质量
- 设备就绪状态

任何 P0 FAIL 禁止启动仿真。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from sqlalchemy.orm import Session

from app.database import new_id
from app.models import (
    Scenario,
    SimulationRun,
    TaskPlan,
)
from app.shared import _utcnow


class CheckStatus(Enum):
    """检查状态。"""
    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"
    SKIP = "SKIP"


@dataclass
class CheckResult:
    """单项检查结果。"""
    name: str
    status: CheckStatus
    message: str
    details: dict[str, Any] = field(default_factory=dict)
    error_code: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status.value,
            "message": self.message,
            "details": self.details,
            "error_code": self.error_code,
        }


@dataclass
class PreflightReport:
    """仿真前预检报告。"""
    simulation_id: str
    project_id: str
    scenario_id: str
    checks: list[CheckResult] = field(default_factory=list)
    overall_status: CheckStatus = CheckStatus.PASS
    blocked: bool = False
    created_at: str = field(default_factory=lambda: _utcnow().isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {
            "simulation_id": self.simulation_id,
            "project_id": self.project_id,
            "scenario_id": self.scenario_id,
            "overall_status": self.overall_status.value,
            "blocked": self.blocked,
            "checks": [c.to_dict() for c in self.checks],
            "created_at": self.created_at,
        }

    def add_check(self, result: CheckResult) -> None:
        """添加检查结果并更新整体状态。

        只有 P0 级别的检查失败才会阻止仿真启动：
        - scenario_connectivity (场景完整性)
        - navigation_graph (已存在路网时：空图/孤岛/强连通死胡同)
        - resource_adequacy (资源配置)
        - simulation_readiness (仿真就绪)
        - workcell_constraints (机械臂/站点几何冲突或不可达)
        """
        self.checks.append(result)
        p0_checks = [
            "scenario_connectivity",
            "navigation_graph",
            "resource_adequacy",
            "simulation_readiness",
            "workcell_constraints",
        ]
        if result.status == CheckStatus.FAIL and result.name in p0_checks:
            self.overall_status = CheckStatus.FAIL
            self.blocked = True
        elif result.status == CheckStatus.FAIL:
            # 非 P0 失败不阻止，但标记为 WARN
            if self.overall_status != CheckStatus.FAIL:
                self.overall_status = CheckStatus.WARN
        elif result.status == CheckStatus.WARN and self.overall_status != CheckStatus.FAIL:
            self.overall_status = CheckStatus.WARN


def _extract_scenario_entities(data: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """统一提取场景实体，兼容现代 components 格式与旧版扁平字段。"""
    if not isinstance(data, dict):
        return {"shelves": [], "stations": [], "agvs": [], "chargers": [], "arms": [], "conveyors": []}

    shelves = list(data.get("shelves") or data.get("racks") or [])
    stations = list(data.get("stations") or [])
    agvs = list(data.get("agvs") or [])
    chargers = list(data.get("chargers") or data.get("chargingStations") or [])
    arms = list(data.get("arms") or [])
    conveyors = list(data.get("conveyors") or [])

    comps = data.get("components")
    if comps is None and isinstance(data.get("canvas"), dict):
        comps = data["canvas"].get("components")
    if isinstance(comps, dict):
        comps = list(comps.values())
    if isinstance(comps, list):
        for comp in comps:
            if not isinstance(comp, dict):
                continue
            ctype = str(comp.get("type") or "").lower()
            if ctype in {"shelf", "rack"} and not data.get("shelves"):
                shelves.append(comp)
            elif ctype == "station" and not data.get("stations"):
                stations.append(comp)
            elif ctype == "agv" and not data.get("agvs"):
                agvs.append(comp)
            elif ctype == "charger" and not data.get("chargers"):
                chargers.append(comp)
            elif ctype in {"arm", "robot_arm"} and not data.get("arms"):
                arms.append(comp)
            elif ctype == "conveyor" and not data.get("conveyors"):
                conveyors.append(comp)

    return {
        "shelves": shelves,
        "stations": stations,
        "agvs": agvs,
        "chargers": chargers,
        "arms": arms,
        "conveyors": conveyors,
    }


class SimulationPreflightChecker:
    """仿真前预检器。

    在仿真启动前执行一系列检查，确保：
    1. 场景数据完整
    2. 路网连通
    3. 资源配置充足
    4. 订单数据有效
    5. 设备状态正常
    """

    def __init__(self, db: Session):
        self.db = db

    def run_all_preflight(
        self,
        simulation_id: str,
        project_id: str,
        scenario_id: str,
    ) -> PreflightReport:
        """运行所有预检项。

        Args:
            simulation_id: 仿真 ID
            project_id: 项目 ID
            scenario_id: 场景 ID

        Returns:
            PreflightReport: 预检报告
        """
        report = PreflightReport(
            simulation_id=simulation_id,
            project_id=project_id,
            scenario_id=scenario_id,
        )

        # 1. 场景连通性检查
        result = self.check_scenario_connectivity(scenario_id)
        report.add_check(result)

        # 2. 路网检查
        result = self.check_navigation_graph(scenario_id)
        report.add_check(result)

        # 3. 资源配置检查
        result = self.check_resource_adequacy(project_id, scenario_id)
        report.add_check(result)

        # 4. 订单数据质量检查
        result = self.check_order_data_quality(project_id)
        report.add_check(result)

        # 5. 设备就绪检查
        result = self.check_device_commissioning(scenario_id)
        report.add_check(result)

        # 6. 工作单元与全实体几何约束检查（P0 硬门禁）
        result = self.check_workcell_constraints(scenario_id)
        report.add_check(result)

        # 7. 仿真就绪检查
        result = self.check_simulation_readiness(simulation_id)
        report.add_check(result)

        return report

    def check_scenario_connectivity(self, scenario_id: str) -> CheckResult:
        """检查场景连通性。

        验证场景数据完整性和组件之间的物理连接。
        """
        scenario = self.db.get(Scenario, scenario_id)
        if not scenario:
            return CheckResult(
                name="scenario_connectivity",
                status=CheckStatus.FAIL,
                message=f"Scenario {scenario_id} not found",
                error_code="SCENARIO_NOT_FOUND",
            )

        data = scenario.data or {}
        entities = _extract_scenario_entities(data)
        shelves = entities["shelves"]
        stations = entities["stations"]
        agvs = entities["agvs"]

        # 检查必要组件（兼容 components 与旧版扁平字段）
        missing = []
        if not shelves:
            missing.append("shelves")
        if not stations:
            missing.append("stations")
        if not agvs:
            missing.append("agvs")

        if missing:
            return CheckResult(
                name="scenario_connectivity",
                status=CheckStatus.FAIL,
                message=f"Scenario missing required components: {missing}",
                error_code="SCENARIO_MISSING_COMPONENTS",
                details={"missing": missing},
            )

        return CheckResult(
            name="scenario_connectivity",
            status=CheckStatus.PASS,
            message="Scenario connectivity check passed",
            details={
                "shelves": len(shelves),
                "stations": len(stations),
                "agvs": len(agvs),
            },
        )

    def check_navigation_graph(self, scenario_id: str) -> CheckResult:
        """检查导航图有效性。

        验证路网连通性和可到达性。
        注意：没有 navigation_graph 不会阻止仿真启动，但会记录警告。
        """
        scenario = self.db.get(Scenario, scenario_id)
        if not scenario:
            return CheckResult(
                name="navigation_graph",
                status=CheckStatus.FAIL,
                message=f"Scenario {scenario_id} not found",
                error_code="SCENARIO_NOT_FOUND",
            )

        graph = scenario.navigation_graph
        if not graph:
            # 没有 navigation_graph 允许继续（迁移期兼容），但记录警告
            return CheckResult(
                name="navigation_graph",
                status=CheckStatus.WARN,
                message="Navigation graph not found - will use fallback routing",
                error_code="GRAPH_NOT_FOUND",
                details={"note": "Simulation will run with degraded pathfinding"},
            )

        nodes = graph.get("nodes", [])
        edges = graph.get("edges", [])

        if len(nodes) == 0:
            return CheckResult(
                name="navigation_graph",
                status=CheckStatus.FAIL,
                message="Navigation graph has no nodes - blocked by hard gate",
                error_code="GRAPH_NO_NODES",
            )

        if len(edges) == 0:
            return CheckResult(
                name="navigation_graph",
                status=CheckStatus.FAIL,
                message="Navigation graph has no edges - blocked by hard gate",
                error_code="GRAPH_NO_EDGES",
            )

        # 强连通性校验（SCC）：确保作业点顺着单向边既能到达、也能返回
        from app.services.navigation_graph import validate_navigation_graph

        nav_result = validate_navigation_graph(graph)
        nav_errors = [i for i in nav_result.get("issues", []) if i.get("severity") == "error"]
        if nav_errors:
            return CheckResult(
                name="navigation_graph",
                status=CheckStatus.FAIL,
                message=nav_errors[0]["message"],
                error_code=nav_errors[0].get("code") or "NAVIGATION_GRAPH_DISCONNECTED",
                details={"issues": nav_errors, "scc_size": nav_result.get("scc_size")},
            )

        # 检查孤立节点
        connected_nodes = set()
        for edge in edges:
            if "from" in edge and "to" in edge:
                connected_nodes.add(edge["from"])
                connected_nodes.add(edge["to"])

        isolated = len(nodes) - len(connected_nodes)
        if isolated > 0:
            return CheckResult(
                name="navigation_graph",
                status=CheckStatus.WARN,
                message=f"{isolated} isolated node(s) found in graph - may cause routing issues",
                error_code="GRAPH_ISOLATED_NODES",
                details={"isolated_count": isolated},
            )

        return CheckResult(
            name="navigation_graph",
            status=CheckStatus.PASS,
            message="Navigation graph is valid",
            details={
                "nodes": len(nodes),
                "edges": len(edges),
                "scc_size": nav_result.get("scc_size"),
            },
        )

    def check_resource_adequacy(
        self,
        project_id: str,
        scenario_id: str,
    ) -> CheckResult:
        """检查资源配置是否充足。

        验证 AGV 数量、充电桩、工位数是否满足最低要求。
        """
        scenario = self.db.get(Scenario, scenario_id)
        if not scenario:
            return CheckResult(
                name="resource_adequacy",
                status=CheckStatus.FAIL,
                message=f"Scenario {scenario_id} not found",
                error_code="SCENARIO_NOT_FOUND",
            )

        data = scenario.data or {}
        entities = _extract_scenario_entities(data)
        agvs = entities["agvs"]
        chargers = entities["chargers"]
        stations = entities["stations"]

        warnings = []
        errors = []

        # 检查 AGV 数量
        if len(agvs) == 0:
            errors.append("No AGVs configured")
        elif len(agvs) > 50:
            warnings.append(f"High AGV count ({len(agvs)}) may impact simulation performance")

        # 检查充电桩配比（经验值：每 8 台 AGV 至少 1 个充电桩）
        if agvs and chargers:
            ratio = len(agvs) / max(len(chargers), 1)
            if ratio > 10:
                warnings.append(f"Low charger-to-AGV ratio ({ratio:.1f}) may cause charging delays")

        # 检查工位
        if len(stations) == 0:
            warnings.append("No work stations defined")

        if errors:
            return CheckResult(
                name="resource_adequacy",
                status=CheckStatus.FAIL,
                message="; ".join(errors),
                error_code="INSUFFICIENT_RESOURCES",
                details={
                    "agvs": len(agvs),
                    "chargers": len(chargers),
                    "stations": len(stations),
                },
            )

        if warnings:
            return CheckResult(
                name="resource_adequacy",
                status=CheckStatus.WARN,
                message="; ".join(warnings),
                details={
                    "agvs": len(agvs),
                    "chargers": len(chargers),
                    "stations": len(stations),
                },
            )

        return CheckResult(
            name="resource_adequacy",
            status=CheckStatus.PASS,
            message="Resource configuration is adequate",
            details={
                "agvs": len(agvs),
                "chargers": len(chargers),
                "stations": len(stations),
            },
        )

    def check_order_data_quality(self, project_id: str) -> CheckResult:
        """检查订单数据质量。

        验证订单数据的完整性和合理性。
        """
        from app.models import Order

        # 获取项目所有订单
        orders = self.db.query(Order).filter(
            Order.project_id == project_id,
            Order.deleted_at.is_(None),
        ).all()

        if len(orders) == 0:
            return CheckResult(
                name="order_data_quality",
                status=CheckStatus.WARN,
                message="No orders found for project - simulation will run with synthetic orders",
                error_code="NO_ORDERS",
                details={"order_count": 0},
            )

        # 检查订单数据质量
        issues = []
        valid_orders = 0

        for order in orders:
            # 检查必填字段
            if not order.sku or order.quantity <= 0:
                issues.append(f"Order {order.id} has invalid data")
                continue

            # 检查目的地
            if not order.destination:
                issues.append(f"Order {order.id} has no destination")
                continue

            valid_orders += 1

        if valid_orders == 0:
            return CheckResult(
                name="order_data_quality",
                status=CheckStatus.FAIL,
                message="All orders have invalid data",
                error_code="ALL_ORDERS_INVALID",
                details={
                    "total_orders": len(orders),
                    "valid_orders": valid_orders,
                    "issues": issues[:10],  # 只返回前 10 个问题
                },
            )

        if issues:
            return CheckResult(
                name="order_data_quality",
                status=CheckStatus.WARN,
                message=f"{len(issues)} order(s) have data issues",
                error_code="ORDER_DATA_ISSUES",
                details={
                    "total_orders": len(orders),
                    "valid_orders": valid_orders,
                    "issue_count": len(issues),
                },
            )

        return CheckResult(
            name="order_data_quality",
            status=CheckStatus.PASS,
            message="Order data quality check passed",
            details={
                "total_orders": len(orders),
                "valid_orders": valid_orders,
            },
        )

    def check_device_commissioning(self, scenario_id: str) -> CheckResult:
        """检查设备就绪状态。

        验证所有设备配置正确且可用。
        """
        scenario = self.db.get(Scenario, scenario_id)
        if not scenario:
            return CheckResult(
                name="device_commissioning",
                status=CheckStatus.FAIL,
                message=f"Scenario {scenario_id} not found",
                error_code="SCENARIO_NOT_FOUND",
            )

        data = scenario.data or {}
        entities = _extract_scenario_entities(data)
        warnings = []

        # 检查 AGV 配置
        for i, agv in enumerate(entities["agvs"]):
            if not agv.get("id"):
                warnings.append(f"AGV #{i} has no ID")
            if not (agv.get("type") or (agv.get("properties") or {}).get("agv_type")):
                warnings.append(f"AGV {agv.get('id', i)} has no type specified")

        # 检查货架配置（components 模式用 capacity/properties.slots/rows*cols 兜底）
        for i, shelf in enumerate(entities["shelves"]):
            if not shelf.get("id"):
                warnings.append(f"Shelf #{i} has no ID")
            props = shelf.get("properties") or {}
            slot_count = (
                shelf.get("slots")
                or shelf.get("capacity")
                or props.get("slots")
                or props.get("capacity")
                or (int(props.get("rows", 0) or 0) * int(props.get("cols", 0) or 0))
            )
            if not slot_count and shelf.get("type") != "shelf":
                warnings.append(f"Shelf {shelf.get('id', i)} has no slots")

        if warnings:
            return CheckResult(
                name="device_commissioning",
                status=CheckStatus.WARN,
                message=f"{len(warnings)} device configuration warning(s)",
                details={"warnings": warnings[:10]},
            )

        return CheckResult(
            name="device_commissioning",
            status=CheckStatus.PASS,
            message="All devices are properly configured",
        )

    def check_workcell_constraints(self, scenario_id: str) -> CheckResult:
        """检查工作单元与全实体几何约束（机械臂可达环带 / 基座与站点无重叠）。"""
        scenario = self.db.get(Scenario, scenario_id)
        if not scenario:
            return CheckResult(
                name="workcell_constraints",
                status=CheckStatus.FAIL,
                message=f"Scenario {scenario_id} not found",
                error_code="SCENARIO_NOT_FOUND",
            )

        data = scenario.data or {}
        workcells = data.get("workcells") or []
        if not workcells:
            return CheckResult(
                name="workcell_constraints",
                status=CheckStatus.PASS,
                message="No explicit workcell blueprint constraints attached",
            )

        from app.services.blueprint_validator import validate_blueprint

        blueprint_like = {
            "warehouseBoundary": data.get("warehouseBoundary") or {
                "width": float((data.get("canvas") or {}).get("width") or data.get("width") or 1200),
                "height": float((data.get("canvas") or {}).get("height") or data.get("height") or 800),
            },
            "racks": data.get("racks") or [],
            "stations": data.get("stations") or [],
            "chargingStations": data.get("chargingStations") or data.get("chargers") or [],
            "workcells": workcells,
        }
        result = validate_blueprint(blueprint_like, physical_units=data.get("physicalScale"))
        blocking = [
            i for i in result.get("issues", [])
            if i.get("severity") == "error"
            and i.get("code") in {
                "DOCK_INVALID",
                "DOCK_ARM_REACHABILITY_FAILED",
                "WORKCELL_OUT_OF_BOUND",
                "ENTITY_OVERLAP",
                "CHARGER_BLOCKS_LANE",
            }
        ]
        if blocking:
            return CheckResult(
                name="workcell_constraints",
                status=CheckStatus.FAIL,
                message=blocking[0]["message"],
                error_code=blocking[0]["code"],
                details={"issues": blocking[:10]},
            )
        return CheckResult(
            name="workcell_constraints",
            status=CheckStatus.PASS,
            message="Workcell geometry and reachability constraints passed",
            details={"workcells": len(workcells)},
        )

    def check_simulation_readiness(self, simulation_id: str) -> CheckResult:
        """检查仿真就绪状态。

        验证仿真本身是否准备好启动。
        """
        simulation = self.db.get(SimulationRun, simulation_id)
        if not simulation:
            return CheckResult(
                name="simulation_readiness",
                status=CheckStatus.FAIL,
                message=f"Simulation {simulation_id} not found",
                error_code="SIMULATION_NOT_FOUND",
            )

        # 检查仿真状态
        if simulation.status not in ("created", "paused"):
            return CheckResult(
                name="simulation_readiness",
                status=CheckStatus.FAIL,
                message=f"Simulation is in {simulation.status} state - cannot start",
                error_code="SIMULATION_WRONG_STATE",
                details={"current_status": simulation.status},
            )

        # 检查场景关联
        if not simulation.scenario_id:
            return CheckResult(
                name="simulation_readiness",
                status=CheckStatus.FAIL,
                message="Simulation has no associated scenario",
                error_code="SIMULATION_NO_SCENARIO",
            )

        # 检查配置完整性
        config = simulation.config or {}
        if not config.get("robot_count"):
            return CheckResult(
                name="simulation_readiness",
                status=CheckStatus.WARN,
                message="Simulation config missing robot_count - using default",
            )

        return CheckResult(
            name="simulation_readiness",
            status=CheckStatus.PASS,
            message="Simulation is ready to start",
            details={"status": simulation.status},
        )


# =============================================================================
# 便捷函数
# =============================================================================

def run_preflight(
    db: Session,
    simulation_id: str,
    project_id: str,
    scenario_id: str,
) -> PreflightReport:
    """便捷函数：运行仿真前预检。"""
    checker = SimulationPreflightChecker(db)
    return checker.run_all_preflight(simulation_id, project_id, scenario_id)


def is_simulation_ready(db: Session, simulation_id: str) -> tuple[bool, PreflightReport | None]:
    """便捷函数：检查仿真是否就绪。

    Returns:
        tuple[bool, PreflightReport | None]: (是否就绪, 预检报告)
    """
    simulation = db.get(SimulationRun, simulation_id)
    if not simulation:
        return False, None

    report = run_preflight(
        db,
        simulation_id=simulation_id,
        project_id=simulation.project_id,
        scenario_id=simulation.scenario_id,
    )

    return not report.blocked, report
