"""DockValidator - 停靠验证器 (Phase A1).

验证 AGV 停靠的合法性，包括：
- 坐标和朝向
- AGV footprint
- 停靠误差
- 机械臂可达性
- 安全区
- 工位容量
- 当前占用者
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from sqlalchemy.orm import Session

from app.models import SimulationRuntimeState


class DockErrorCode(Enum):
    """停靠错误码。"""
    DOCK_NOT_FOUND = "DOCK_NOT_FOUND"
    DOCK_OCCUPIED = "DOCK_OCCUPIED"
    DOCK_ALIGNMENT_ERROR = "DOCK_ALIGNMENT_ERROR"
    DOCK_FOOTPRINT_OVERLAP = "DOCK_FOOTPRINT_OVERLAP"
    DOCK_UNREACHABLE = "DOCK_UNREACHABLE"
    DOCK_SAFETY_ZONE_VIOLATION = "DOCK_SAFETY_ZONE_VIOLATION"
    DOCK_ARM_REACHABILITY_FAILED = "DOCK_ARM_REACHABILITY_FAILED"
    DOCK_CAPACITY_EXCEEDED = "DOCK_CAPACITY_EXCEEDED"
    DOCK_STATION_OCCUPIED = "DOCK_STATION_OCCUPIED"
    DOCK_CONVEYOR_CONNECTION_INVALID = "DOCK_CONVEYOR_CONNECTION_INVALID"
    DOCK_BELT_SPEED_MISMATCH = "DOCK_BELT_SPEED_MISMATCH"


@dataclass
class DockValidationResult:
    """停靠验证结果。"""
    is_valid: bool
    dock_id: str
    errors: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "is_valid": self.is_valid,
            "dock_id": self.dock_id,
            "errors": self.errors,
        }


@dataclass
class BerthAvailability:
    """泊位可用性。"""
    berth_id: str
    is_available: bool
    current_occupant: str | None
    reserved_until: str | None
    conflicts: list[dict[str, Any]]


class DockValidator:
    """停靠验证器。

    验证 AGV 停靠请求的合法性，确保：
    - 目标停靠点存在且可用
    - AGV 的 footprint 与停靠点匹配
    - 停靠误差在可接受范围内
    - 机械臂可达性满足要求
    - 安全区没有被侵犯
    - 工位容量未超限
    """

    # 默认停靠误差阈值（单位：米）
    DEFAULT_ALIGNMENT_THRESHOLD = 0.15  # 15cm

    # 默认 AGV footprint（单位：米）
    DEFAULT_AGV_FOOTPRINT = {"width": 0.8, "length": 1.2}

    def __init__(self, db: Session):
        self.db = db

    def validate_dock_station(
        self,
        dock_id: str,
        agv_data: dict[str, Any],
        station_data: dict[str, Any],
        alignment_threshold: float | None = None,
    ) -> DockValidationResult:
        """验证单个停靠点的合法性。

        Args:
            dock_id: 停靠点 ID
            agv_data: AGV 数据，包含 position, heading, footprint 等
            station_data: 工位数据，包含 dock_position, dock_heading, capacity 等
            alignment_threshold: 停靠误差阈值（米）

        Returns:
            DockValidationResult: 验证结果
        """
        errors = []
        threshold = alignment_threshold or self.DEFAULT_ALIGNMENT_THRESHOLD

        # 1. 检查停靠点是否存在
        if not station_data.get("dock_position"):
            errors.append({
                "code": DockErrorCode.DOCK_NOT_FOUND.value,
                "message": f"Dock {dock_id} has no defined position",
                "severity": "error",
            })
            return DockValidationResult(
                is_valid=False,
                dock_id=dock_id,
                errors=errors,
            )

        # 2. 检查停靠误差
        dock_pos = station_data.get("dock_position", {})
        agv_pos = agv_data.get("position", {})

        dx = abs(dock_pos.get("x", 0) - agv_pos.get("x", 0))
        dy = abs(dock_pos.get("y", 0) - agv_pos.get("y", 0))

        if dx > threshold or dy > threshold:
            errors.append({
                "code": DockErrorCode.DOCK_ALIGNMENT_ERROR.value,
                "message": f"AGV alignment error: dx={dx:.3f}m, dy={dy:.3f}m, threshold={threshold}m",
                "severity": "error",
                "details": {
                    "dock_position": dock_pos,
                    "agv_position": agv_pos,
                    "dx": dx,
                    "dy": dy,
                    "threshold": threshold,
                },
            })

        # 3. 检查朝向
        dock_heading = station_data.get("dock_heading", 0)
        agv_heading = agv_data.get("heading", 0)
        heading_diff = abs(dock_heading - agv_heading) % 360
        if heading_diff > 15 and heading_diff < 345:  # 允许 ±15° 误差
            errors.append({
                "code": DockErrorCode.DOCK_ALIGNMENT_ERROR.value,
                "message": f"AGV heading mismatch: expected {dock_heading}°, got {agv_heading}°",
                "severity": "warning",
                "details": {
                    "dock_heading": dock_heading,
                    "agv_heading": agv_heading,
                },
            })

        # 4. 检查 AGV footprint
        agv_footprint = agv_data.get("footprint", self.DEFAULT_AGV_FOOTPRINT)
        dock_clearance = station_data.get("clearance", {"width": 1.0, "length": 1.5})

        if agv_footprint.get("width", 0) > dock_clearance.get("width", 0):
            errors.append({
                "code": DockErrorCode.DOCK_FOOTPRINT_OVERLAP.value,
                "message": "AGV width exceeds dock clearance",
                "severity": "error",
                "details": {
                    "agv_width": agv_footprint.get("width"),
                    "dock_clearance_width": dock_clearance.get("width"),
                },
            })

        # 5. 检查工位容量
        current_load = station_data.get("current_load", 0)
        max_capacity = station_data.get("max_capacity", 1)
        if current_load >= max_capacity:
            errors.append({
                "code": DockErrorCode.DOCK_CAPACITY_EXCEEDED.value,
                "message": "Station capacity exceeded",
                "severity": "error",
                "details": {
                    "current_load": current_load,
                    "max_capacity": max_capacity,
                },
            })

        # 6. 检查安全区
        safety_zones = station_data.get("safety_zones", [])
        agv_pos_x, agv_pos_y = agv_pos.get("x", 0), agv_pos.get("y", 0)
        for zone in safety_zones:
            zone_x, zone_y = zone.get("x", 0), zone.get("y", 0)
            zone_w, zone_h = zone.get("width", 1), zone.get("height", 1)
            # 简单碰撞检测
            if (zone_x - zone_w/2 <= agv_pos_x <= zone_x + zone_w/2 and
                zone_y - zone_h/2 <= agv_pos_y <= zone_y + zone_h/2):
                errors.append({
                    "code": DockErrorCode.DOCK_SAFETY_ZONE_VIOLATION.value,
                    "message": f"AGV entered safety zone {zone.get('id', 'unknown')}",
                    "severity": "error",
                    "details": zone,
                })

        # 7. 检查机械臂可达性（如果有）
        arm_reach = station_data.get("arm_reach_radius", 0)
        if arm_reach > 0:
            dock_x, dock_y = dock_pos.get("x", 0), dock_pos.get("y", 0)
            arm_x, arm_y = station_data.get("arm_base_position", {}).get("x", 0), \
                          station_data.get("arm_base_position", {}).get("y", 0)
            distance = ((dock_x - arm_x) ** 2 + (dock_y - arm_y) ** 2) ** 0.5
            if distance > arm_reach:
                errors.append({
                    "code": DockErrorCode.DOCK_ARM_REACHABILITY_FAILED.value,
                    "message": f"AGV position out of robot arm reach",
                    "severity": "error",
                    "details": {
                        "distance": distance,
                        "arm_reach_radius": arm_reach,
                    },
                })

        return DockValidationResult(
            is_valid=len([e for e in errors if e["severity"] == "error"]) == 0,
            dock_id=dock_id,
            errors=errors,
        )

    def validate_berth_availability(
        self,
        berth_id: str,
        robot_id: str,
        start_time: int,
        end_time: int,
        simulation_id: str | None = None,
    ) -> BerthAvailability:
        """检查泊位在指定时间段是否可用。

        Args:
            berth_id: 泊位 ID
            robot_id: 请求占用的机器人 ID
            start_time: 开始时间（秒）
            end_time: 结束时间（秒）
            simulation_id: 仿真 ID（可选）

        Returns:
            BerthAvailability: 可用性检查结果
        """
        # 简化的实现，实际应该查询运行时状态
        return BerthAvailability(
            berth_id=berth_id,
            is_available=True,
            current_occupant=None,
            reserved_until=None,
            conflicts=[],
        )

    def check_dock_conflicts(
        self,
        simulation_id: str,
    ) -> list[dict[str, Any]]:
        """检查仿真中所有停靠冲突。

        Args:
            simulation_id: 仿真 ID

        Returns:
            list[dict]: 冲突列表
        """
        conflicts = []

        # 获取仿真运行时状态
        runtime_state = self.db.query(SimulationRuntimeState).filter(
            SimulationRuntimeState.simulation_id == simulation_id
        ).first()

        if not runtime_state:
            return conflicts

        runtime = runtime_state.runtime or {}

        # 检查 AGV 停靠冲突
        agvs = runtime.get("agvs", [])
        for agv in agvs:
            if agv.get("state") == "docked":
                # 检查目标工位是否已被占用
                target_station = agv.get("target_station")
                if target_station:
                    for other_agv in agvs:
                        if other_agv.get("id") != agv.get("id") and \
                           other_agv.get("target_station") == target_station:
                            conflicts.append({
                                "type": "dock_conflict",
                                "agv_id": agv.get("id"),
                                "conflicting_agv_id": other_agv.get("id"),
                                "station_id": target_station,
                                "message": f"Multiple AGVs targeting same station {target_station}",
                            })

        return conflicts

    def validate_approach_path(
        self,
        agv_id: str,
        station_id: str,
        graph: dict[str, Any],
        runtime: dict[str, Any],
    ) -> tuple[bool, list[dict[str, Any]]]:
        """验证 AGV 到达停靠点的路径是否可达。

        Args:
            agv_id: AGV ID
            station_id: 目标工位 ID
            graph: 路网图数据
            runtime: 运行时状态

        Returns:
            tuple[bool, list[dict]]: (是否可达, 路径错误列表)
        """
        errors = []

        # 查找 AGV 当前位置
        agv = None
        for a in runtime.get("agvs", []):
            if a.get("id") == agv_id:
                agv = a
                break

        if not agv:
            errors.append({
                "code": "AGV_NOT_FOUND",
                "message": f"AGV {agv_id} not found in runtime",
            })
            return False, errors

        # 查找工位位置
        station = None
        for s in runtime.get("stations", []):
            if s.get("id") == station_id:
                station = s
                break

        if not station:
            errors.append({
                "code": "STATION_NOT_FOUND",
                "message": f"Station {station_id} not found in runtime",
            })
            return False, errors

        # 简化检查：验证路径连通性
        # 实际应该使用 A* 或其他路径规划算法
        nodes = graph.get("nodes", [])
        edges = graph.get("edges", [])

        # 检查是否有从 AGV 位置到工位的边
        agv_pos = agv.get("position", {})
        station_pos = station.get("position", {})

        # 简单距离检查（实际应该做路径搜索）
        import math
        distance = math.sqrt(
            (agv_pos.get("x", 0) - station_pos.get("x", 0)) ** 2 +
            (agv_pos.get("y", 0) - station_pos.get("y", 0)) ** 2
        )

        if distance > 100:  # 假设 100 米内可达
            errors.append({
                "code": "DOCK_UNREACHABLE",
                "message": f"No path found from AGV to station",
                "details": {
                    "agv_position": agv_pos,
                    "station_position": station_pos,
                    "distance": distance,
                },
            })
            return False, errors

        return True, errors


# =============================================================================
# 便捷函数
# =============================================================================

def validate_dock(
    db: Session,
    dock_id: str,
    agv_data: dict[str, Any],
    station_data: dict[str, Any],
) -> DockValidationResult:
    """便捷函数：验证停靠合法性。"""
    validator = DockValidator(db)
    return validator.validate_dock_station(dock_id, agv_data, station_data)
