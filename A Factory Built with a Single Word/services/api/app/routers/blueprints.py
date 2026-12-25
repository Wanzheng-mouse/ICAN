"""blueprints.py — WarehouseBlueprintVersion API（Phase C，方案十九~三十五）

- POST /projects/{id}/blueprints/generate：Requirement Approved → Blueprint DRAFT（AI/规则）
- POST /blueprints/{id}/validate：运行 BlueprintValidator
- POST /blueprints/{id}/approve：VALID → APPROVED
- POST /blueprints/{id}/compile：Approved → SceneModel（确定性编译 + 缓存）
- POST /blueprints/{id}/apply-scene：SceneModel → 编辑器 Scenario 落库（复用 Scenario 表）
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db, new_id
from app.domain import get_current_user, require_project_access
from app.models import RequirementVersion, Scenario, User, WarehouseBlueprintVersion
from app.services.blueprint_validator import blueprint_hash, validate_blueprint
from app.services.scene_compiler import compile_scene_model
from app.shared import PREFIX, _utcnow

router = APIRouter()

ZONE_TYPES = ("STORAGE", "INBOUND", "OUTBOUND", "ROBOT_WORKCELL", "PACKING",
              "CHARGING", "PARKING", "MAINTENANCE", "BUFFER", "RESTRICTED")


def _generate_blueprint_from_requirement(profile: dict[str, Any]) -> dict[str, Any]:
    """规则 Blueprint 生成器（方案二十六：AI/规则 → BlueprintDraft → Validator）。

    布局规则：边界取面积推导，货架列沿纵向，工位/充电/停车落位，
    主通道 3 条纵向 + 横向连接（确定性，无随机）。
    """
    area = int(profile.get("warehouse_area_m2") or 2000)
    daily = int(profile.get("daily_orders") or 2000)
    agv_count = int(profile.get("agv_count") or profile.get("tote_agv_count") or 6)
    arm_count = int(profile.get("robotic_arm_count") or 2)
    pick_count = int(profile.get("pick_station_count") or max(2, daily // 1000))
    charger_count = int(profile.get("charger_count") or max(2, agv_count // 4))

    # 边界：长宽按 1.67 比例（长 1.3×面积平方根）
    import math

    length = max(40, int(math.sqrt(area) * 1.3))
    width = max(24, int(area / length))
    zone_h = 12
    storage_top = zone_h + 10
    storage_bottom = width - zone_h - 10
    storage_height = max(10, storage_bottom - storage_top)
    rack_depth = 6
    columns = max(2, int((storage_height - 8) // (rack_depth + 4)))
    racks_per_col = max(2, int((length - 40) // (12 + 4)))
    racks: list[dict[str, Any]] = []
    for col in range(columns):
        y = storage_top + 8 + col * (rack_depth + 4)
        for idx in range(racks_per_col):
            racks.append({
                "rackId": f"R{col + 1}-{idx + 1}",
                "zoneId": "STORAGE-1",
                "x": 24 + idx * (12 + 4),
                "y": y,
                "width": 12,
                "depth": rack_depth,
                "height": 9,
                "levels": 3,
                "slotsPerLevel": 10,
                "capacity": 30,
            })
    aisles: list[dict[str, Any]] = []
    for col in range(columns + 1):
        y = storage_top + 4 + col * (rack_depth + 4)
        aisles.append({
            "aisleId": f"A{col + 1}",
            "from": [16, y],
            "to": [length - 16, y],
            "width": 4,
            "direction": "ONE_WAY" if col % 2 == 0 else "TWO_WAY",
            "speedLimit": 1.5,
        })
    stations = [
        {"stationId": "IN-1", "role": "inbound", "x": 20, "y": zone_h / 2},
        {"stationId": "OUT-1", "role": "outbound", "x": length - 20, "y": zone_h / 2},
    ]
    workcells = [
        {
            "workcellId": f"WC{i + 1}",
            "robotArmId": f"ARM-{i + 1}",
            "waitPoint": {"x": 40 + i * 30, "y": width - zone_h - 8},
            "dockPoint": {"x": 52 + i * 30, "y": width - zone_h - 8},
            "exitPoint": {"x": 64 + i * 30, "y": width - zone_h - 8},
            "safetyZone": {"radius": 3.0},
            "conveyorId": f"CV-{i + 1}",
            "capacity": 1,
        }
        for i in range(arm_count)
    ]
    chargers = [{"id": f"CHG-{i + 1}", "x": 30 + i * 20, "y": 20} for i in range(charger_count)]
    parking = [{"id": "PARK-1", "x": 60, "y": 20, "capacity": max(2, agv_count // 2)}]
    return {
        "warehouseBoundary": {"width": length, "height": width, "unit": "meter"},
        "zones": [
            {"id": "INBOUND-1", "type": "INBOUND", "x": 8, "y": 4, "width": length - 16, "height": zone_h},
            {"id": "OUTBOUND-1", "type": "OUTBOUND", "x": 8, "y": width - zone_h - 4, "width": length - 16, "height": zone_h},
            {"id": "STORAGE-1", "type": "STORAGE", "x": 12, "y": storage_top, "width": length - 24, "height": storage_height},
            {"id": "PARKING-1", "type": "PARKING", "x": 8, "y": 12, "width": 40, "height": 10},
        ],
        "racks": racks,
        "aisles": aisles,
        "stations": stations,
        "workcells": workcells,
        "chargingStations": chargers,
        "parking": parking,
        "maintenance": [],
        "buffers": [{"id": "BUF-IN", "role": "inbound_buffer", "capacity": 4}],
        "doors": [{"doorId": "D1", "x": 8, "y": 8}, {"doorId": "D2", "x": length - 8, "y": 8}],
        "restrictedZones": [],
        "navigationHints": {"turningRadius": 1.5, "oneWayPreferred": True, "aisleWidth": 4},
        "deviceRecommendations": {
            "agvCount": agv_count,
            "robotArmCount": arm_count,
            "chargingStationCount": charger_count,
            "packingStationCount": max(1, arm_count),
            "pickStationCount": pick_count,
        },
    }


@router.post(
    f"{PREFIX}/projects/{{project_id}}/blueprints/generate",
    status_code=201,
    tags=["blueprints"],
)
def generate_blueprint(
    project_id: str,
    payload: dict[str, Any] = Body(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Requirement Approved → 生成 Blueprint DRAFT（规则确定性生成，AI 可替换）。"""
    require_project_access(project_id, user, db, write=True)
    requirement_version_id = payload.get("requirement_version_id")
    requirement = db.get(RequirementVersion, requirement_version_id)
    if not requirement or requirement.project_id != project_id:
        raise HTTPException(status_code=404, detail="需求版本不存在")
    if requirement.status != "APPROVED":
        raise HTTPException(status_code=409, detail="需求版本必须 APPROVED 后才能生成方案")

    profile = requirement.profile or {}
    blueprint = _generate_blueprint_from_requirement(profile)
    latest = (
        db.query(WarehouseBlueprintVersion)
        .filter(WarehouseBlueprintVersion.project_id == project_id)
        .order_by(WarehouseBlueprintVersion.version.desc())
        .first()
    )
    version = WarehouseBlueprintVersion(
        id=new_id(),
        project_id=project_id,
        requirement_version_id=requirement_version_id,
        version=(latest.version + 1) if latest else 1,
        status="DRAFT",
        blueprint=blueprint,
        blueprint_hash=blueprint_hash(blueprint),
        parent_version_id=latest.id if latest else None,
        source="rule",
        created_by=user.id,
    )
    db.add(version)
    db.commit()
    db.refresh(version)
    return {
        "id": version.id,
        "project_id": version.project_id,
        "requirement_version_id": version.requirement_version_id,
        "version": version.version,
        "status": version.status,
        "blueprint_hash": version.blueprint_hash,
        "blueprint": version.blueprint,
        "created_at": version.created_at.isoformat() if version.created_at else None,
    }


@router.post(f"{PREFIX}/blueprints/{{blueprint_id}}/validate", tags=["blueprints"])
def validate_blueprint_version(
    blueprint_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """运行 BlueprintValidator（方案二十七~二十九）：无重叠/通道合法/Workcell 合法。"""
    version = db.get(WarehouseBlueprintVersion, blueprint_id)
    if not version:
        raise HTTPException(status_code=404, detail="Blueprint 版本不存在")
    require_project_access(version.project_id, user, db)

    from app.services.navigation_graph import editor_to_meter

    boundary = version.blueprint.get("warehouseBoundary") or {}
    canvas_w = float(boundary.get("width") or 100)
    canvas_h = float(boundary.get("height") or 60)
    length_m = float(boundary.get("width") or 100)
    width_m = float(boundary.get("height") or 60)
    physical = {
        "editor_to_meter": round(min(length_m / canvas_w, width_m / canvas_h), 4),
        "unit": "meter",
        "length_m": length_m,
        "width_m": width_m,
        "derived": True,
    }
    result = validate_blueprint(version.blueprint, physical)
    version.validation = result
    version.status = "VALID" if result["status"] == "VALID" else "INVALID"
    db.commit()
    return {"id": version.id, "status": version.status, **result}


@router.post(f"{PREFIX}/blueprints/{{blueprint_id}}/approve", tags=["blueprints"])
def approve_blueprint(
    blueprint_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """人工确认（方案一百〇四）：VALID → APPROVED；只有 APPROVED 才能编译 Scene。"""
    version = db.get(WarehouseBlueprintVersion, blueprint_id)
    if not version:
        raise HTTPException(status_code=404, detail="Blueprint 版本不存在")
    require_project_access(version.project_id, user, db, write=True)
    if version.status != "VALID":
        raise HTTPException(status_code=409, detail=f"Blueprint 状态为 {version.status}，需先通过校验（VALID）")
    version.status = "APPROVED"
    version.approved_at = _utcnow()
    db.commit()
    return {"id": version.id, "status": version.status, "approved_at": version.approved_at}


@router.post(f"{PREFIX}/blueprints/{{blueprint_id}}/compile", tags=["blueprints"])
def compile_blueprint_scene(
    blueprint_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """SceneCompiler（方案三十）：Approved Blueprint → SceneModel（缓存 + 确定性）。"""
    version = db.get(WarehouseBlueprintVersion, blueprint_id)
    if not version:
        raise HTTPException(status_code=404, detail="Blueprint 版本不存在")
    require_project_access(version.project_id, user, db)
    if version.status != "APPROVED":
        raise HTTPException(status_code=409, detail="Blueprint 必须 APPROVED 后才能编译 Scene")

    from app.models import SceneModelCache

    cached = (
        db.query(SceneModelCache)
        .filter(SceneModelCache.blueprint_hash == version.blueprint_hash)
        .first()
    )
    if cached:
        return {"scene_model": cached.scene_model, "scene_hash": cached.scene_hash, "cached": True}

    physical_units = None
    boundary = version.blueprint.get("warehouseBoundary") or {}
    canvas_w = float(boundary.get("width") or 100)
    canvas_h = float(boundary.get("height") or 60)
    length_m = float(boundary.get("width") or 100)
    width_m = float(boundary.get("height") or 60)
    physical_units = {
        "editor_to_meter": round(min(length_m / canvas_w, width_m / canvas_h), 4),
        "unit": "meter",
        "length_m": length_m,
        "width_m": width_m,
        "derived": True,
    }
    scene_model = compile_scene_model(version.blueprint, physical_units)
    cache = SceneModelCache(
        id=new_id(),
        project_id=version.project_id,
        blueprint_version_id=version.id,
        blueprint_hash=version.blueprint_hash,
        scene_model=scene_model,
        scene_hash=scene_model["sceneHash"],
    )
    db.add(cache)
    db.commit()
    return {"scene_model": scene_model, "scene_hash": scene_model["sceneHash"], "cached": False}


@router.post(f"{PREFIX}/blueprints/{{blueprint_id}}/apply-scene", tags=["blueprints"])
def apply_blueprint_to_scenario(
    blueprint_id: str,
    payload: dict[str, Any] = Body(default_factory=dict),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """编译结果落库为编辑器 Scenario（方案三十/七十六）：SceneModel → Scenario.data。

    不建第二套 Domain：场景持久化仍走 Scenario/ScenarioVersion（编辑器兼容）。
    """
    version = db.get(WarehouseBlueprintVersion, blueprint_id)
    if not version:
        raise HTTPException(status_code=404, detail="Blueprint 版本不存在")
    require_project_access(version.project_id, user, db, write=True)
    if version.status != "APPROVED":
        raise HTTPException(status_code=409, detail="Blueprint 必须 APPROVED 后才能应用场景")

    from app.models import SceneModelCache, ScenarioVersion
    from app.domain import add_scenario_version

    cached = (
        db.query(SceneModelCache)
        .filter(SceneModelCache.blueprint_hash == version.blueprint_hash)
        .first()
    )
    # 物理尺度（1:1 米：Blueprint 边界即米制尺寸）
    boundary = version.blueprint.get("warehouseBoundary") or {}
    canvas_w = float(boundary.get("width") or 100)
    canvas_h = float(boundary.get("height") or 60)
    physical_units = {
        "editor_to_meter": 1.0,
        "unit": "meter",
        "length_m": canvas_w,
        "width_m": canvas_h,
        "derived": True,
    }
    scene_model = cached.scene_model if cached else compile_scene_model(version.blueprint, physical_units)

    # SceneModel → ScenarioData（编辑器组件）
    components: list[dict[str, Any]] = []
    for rack in scene_model.get("racks") or []:
        components.append({
            "id": rack["rackId"],
            "type": "shelf",
            "name": rack["rackId"],
            "x": rack["x"],
            "y": rack["y"],
            "width": rack["width"],
            "height": rack["depth"],
            "rotation": 0,
            "properties": {"levels": rack["levels"], "slotsPerLevel": rack["slotsPerLevel"], "capacity": rack["capacity"]},
        })
    for station in scene_model.get("stations") or []:
        components.append({
            "id": station["stationId"],
            "type": "station",
            "name": station["stationId"],
            "x": station["x"] - 5,
            "y": station["y"] - 4,
            "width": 10,
            "height": 8,
            "rotation": 0,
            "properties": {"station_type": station["role"]},
        })
    for wc in scene_model.get("workcells") or []:
        dock = wc.get("dockPoint") or {}
        components.append({
            "id": wc["workcellId"],
            "type": "arm",
            "name": wc["workcellId"],
            "x": (dock.get("x") or 0) - 6,
            "y": (dock.get("y") or 0) - 6,
            "width": 12,
            "height": 12,
            "rotation": 0,
            "properties": {"station_id": next((s["stationId"] for s in scene_model.get("stations") or [] if s.get("role") == "outbound"), None), "reach_radius": 130},
        })
        components.append({
            "id": f"{wc['workcellId']}-station",
            "type": "station",
            "name": f"{wc['workcellId']}-station",
            "x": (dock.get("x") or 0) - 4,
            "y": (dock.get("y") or 0) - 4,
            "width": 8,
            "height": 8,
            "rotation": 0,
            "properties": {"station_type": "pick"},
        })
    for charger in scene_model.get("devices", {}).get("chargingStations") or []:
        components.append({
            "id": charger["id"],
            "type": "charger",
            "name": charger["id"],
            "x": charger["x"] - 3,
            "y": charger["y"] - 3,
            "width": 6,
            "height": 6,
            "rotation": 0,
            "properties": {},
        })
    for agv_index in range(int(scene_model.get("devices", {}).get("agvCount") or 0)):
        components.append({
            "id": f"agv-{agv_index + 1:02d}",
            "type": "agv",
            "name": f"AGV-{agv_index + 1:02d}",
            "x": 30 + (agv_index % 5) * 10,
            "y": 10 + (agv_index // 5) * 8,
            "width": 4,
            "height": 4,
            "rotation": 0,
            "properties": {"agv_type": "tote_amr"},
        })

    boundary = scene_model.get("bounds") or {}
    scenario = Scenario(
        project_id=version.project_id,
        name=str(payload.get("name") or f"Blueprint v{version.version} 场景"),
        data={
            "components": components,
            "canvas": {"width": boundary.get("width", 100), "height": boundary.get("height", 60), "scale": 1},
            "schema_version": "1.0",
        },
        generation_job_id=None,
        # Blueprint 溯源（版本链：Requirement → Blueprint → Scene）
        blueprint_version_id=version.id,
        blueprint_hash=version.blueprint_hash,
    )
    # 保存链（方案七十六/三十四）：Scene 落库同时编译 NavigationGraph（唯一事实源）
    from app.services.navigation_graph import build_navigation_graph, validate_navigation_graph

    graph = build_navigation_graph(scenario.data)
    graph["validation"] = validate_navigation_graph(graph)
    scenario.navigation_graph = graph
    scenario.physical_units = physical_units
    db.add(scenario)
    db.flush()
    add_scenario_version(db, scenario, 1)
    db.commit()
    db.refresh(scenario)
    return {
        "scenario_id": scenario.id,
        "scene_hash": scene_model.get("sceneHash"),
        "blueprint_version_id": version.id,
        "components": len(components),
        "note": "场景已落库（Scenario 表），NavigationGraph 在创建仿真时编译",
    }
