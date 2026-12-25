"""Shared helpers and singletons used across API route handlers.

Extracted from ``app/main.py`` during the phase-2 router split (M4/M5) so that
route modules can import them without creating an import cycle with ``app.main``.
Nothing here changes request/response behaviour — these are verbatim moves.
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime
from typing import Any

from app.domain import ScenarioService

# API route prefix — must match the value previously hard-coded in main.py.
PREFIX = "/api/v1"

# Shared logger name (identical to the one main.py used).
logger = logging.getLogger("ican.api")

# Single scenario-service instance (stateless validator / auto-layout helper).
scenario_service = ScenarioService()


def _utcnow() -> datetime:
    """Naive UTC now — compatible with SQLite-stored datetimes."""
    return datetime.now(UTC).replace(tzinfo=None)


def _create_scenario_data(component_count: int, area: int) -> dict[str, Any]:
    import math

    components: list[dict[str, Any]] = []
    units = max(1, math.ceil(math.sqrt(component_count)))
    spacing_x = area / units
    spacing_y = area / units
    for index in range(component_count):
        row = index // units
        col = index % units
        shelf_id = f"shelf-{index + 1:03d}"
        components.append(
            {
                "id": shelf_id,
                "type": "shelf",
                "name": f"Shelf {index + 1}",
                "x": 30 + col * spacing_x,
                "y": 30 + row * spacing_y,
                "width": spacing_x - 10,
                "height": spacing_y - 10,
                "rotation": 0,
                "properties": {"levels": 3, "color": "#94a3b8"},
            }
        )
    return {
        "schema_version": "1.0",
        "canvas": {"width": area + 60, "height": area + 60, "scale": 1},
        "components": components,
    }


def _requirement_profile(
    requirement: str, sources: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    """Deterministic fallback extraction when Agnes is unavailable.

    Agnes remains the semantic authority.  This parser only prevents clearly
    stated Chinese/English quantities from disappearing during an upstream
    outage and keeps the candidate generator usable.
    """
    text = requirement.lower().replace(",", "，")

    def number(patterns: list[str]) -> int | None:
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return int(match.group(1))
        return None

    def contains(*words: str) -> bool:
        return any(word.lower() in text for word in words)

    area = number([
        r"(?:仓库面积|建筑面积|面积)\D{0,8}(\d+)",
        r"(\d+)\s*(?:平方米|平米|平|㎡|m2|m²)",
        r"warehouse\s*area\D{0,5}(\d+)",
    ])
    # 长宽格式：100×60米 / 100m*60m → 面积 = 乘积
    if area is None:
        dimension_match = re.search(
            r"(\d+(?:\.\d+)?)\s*[x×*]\s*(\d+(?:\.\d+)?)\s*(?:[米m]|m\b)",
            text,
            re.IGNORECASE,
        )
        if dimension_match:
            area = int(float(dimension_match.group(1)) * float(dimension_match.group(2)))
    daily_orders = number([
        r"(?:每日|每天|日均|日处理|日订单量)\D{0,8}(\d+)",
        r"daily\s*orders?\D{0,5}(\d+)",
    ])
    peak_orders = number([
        r"(?:高峰期?每小时|峰值每小时|峰值吞吐)\D{0,8}(\d+)",
        r"peak\D{0,8}(\d+)\s*(?:单|orders?)",
    ])
    sku_count = number([
        r"sku\D{0,8}(\d+)",
        r"(\d+)\s*(?:种|个)\s*sku",
    ])
    tote_agv = number([
        r"(\d+)\s*台?\s*(?:料箱|潜伏式|tote)\s*(?:agv|amr)",
        r"tote[_\s-]*agv\D{0,5}(\d+)",
    ])
    pallet_agv = number([
        r"(\d+)\s*台?\s*(?:托盘|叉车式|pallet)\s*(?:agv|amr)",
        r"pallet[_\s-]*agv\D{0,5}(\d+)",
    ])
    generic_agv = number([
        r"(\d+)\s*台?\s*(?:agv|amr)",
        r"(?:agv|amr)\D{0,5}(\d+)",
    ])
    robotic_arms = number([r"(\d+)\s*台?\s*机械臂", r"robotic?\s*arms?\D{0,5}(\d+)"])
    pick_stations = number([r"(\d+)\s*个?\s*拣选工位", r"pick(?:ing)?\s*stations?\D{0,5}(\d+)"])
    chargers = number([r"(\d+)\s*个?\s*充电桩", r"chargers?\D{0,5}(\d+)"])

    industry = next(
        (
            name
            for name, words in {
                "冷链": ("冷链", "冷库", "冷藏", "冷冻"),
                "医药": ("医药", "药品", "gsp", "制药"),
                "3C电子": ("3c", "电子", "数码", "芯片"),
                "制造": ("制造", "线边仓", "原料仓", "整托"),
                "电商": ("电商", "电子商务", "订单履约", "快递"),
            }.items()
            if any(word in text for word in words)
        ),
        "通用仓储",
    )
    zone_keywords = [
        ("收货区", ("收货", "卸货月台")),
        ("质检区", ("质检", "检验")),
        ("入库缓存区", ("入库缓存", "入库暂存")),
        ("高位存储区", ("高位存储", "高位货架", "存储区")),
        ("拣选区", ("拣选",)),
        ("分拣区", ("分拣",)),
        ("打包区", ("打包", "包装")),
        ("出库缓存区", ("出库缓存", "待发区")),
        ("发货区", ("发货", "出库月台")),
        ("充电区", ("充电",)),
        ("维修区", ("维修", "维保")),
    ]
    zones = [name for name, words in zone_keywords if any(word in text for word in words)]
    flow_keywords = [
        ("收货", ("收货",)), ("质检", ("质检",)), ("入库", ("入库",)),
        ("上架", ("上架",)), ("拣选", ("拣选",)), ("搬运", ("搬运",)),
        ("分拣", ("分拣",)), ("打包", ("打包", "包装")),
        ("出库", ("出库",)), ("自动充电", ("自动充电", "低电量")),
    ]
    flows = [name for name, words in flow_keywords if any(word in text for word in words)]
    objectives = [
        name
        for name, words in {
            "高吞吐": ("高吞吐", "完成率", "吞吐"),
            "低等待": ("等待时间", "低等待"),
            "高利用率": ("利用率",),
            "低拥堵": ("拥堵", "避碰"),
            "低能耗": ("能耗", "节能"),
        }.items()
        if any(word in text for word in words)
    ]
    completion = number([r"(?:完成率|订单完成率)\D{0,8}(\d+)\s*%"])
    wait_seconds = number([r"(?:等待时间|平均等待)\D{0,8}(\d+)\s*秒"])
    utilization = number([r"(?:设备利用率|利用率)\D{0,8}(\d+)\s*%"])

    # ---- 物理与业务约束（P1-11）：长宽高、货架、尺寸、载荷、班次、温区、预算 ----
    def number_float(patterns: list[str]) -> float | None:
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return float(match.group(1))
        return None

    length_m = number_float([
        r"(?:长度|长)\D{0,8}(\d+(?:\.\d+)?)\s*[米m]",
        r"length\D{0,5}(\d+(?:\.\d+)?)\s*m",
    ])
    width_m = number_float([
        r"(?:宽度|宽)\D{0,8}(\d+(?:\.\d+)?)\s*[米m]",
        r"width\D{0,5}(\d+(?:\.\d+)?)\s*m",
    ])
    height_m = number_float([
        r"(?:高度|层高|净高)\D{0,8}(\d+(?:\.\d+)?)\s*[米m]",
        r"height\D{0,5}(\d+(?:\.\d+)?)\s*m",
    ])
    rack_count = number([r"(?:货架|货位数|库位)\D{0,8}(\d+)", r"rack(?:s)?\D{0,5}(\d+)"])
    rack_levels = number([r"(?:层数|货架层数)\D{0,8}(\d+)", r"levels?\D{0,5}(\d+)"])
    aisle_width = number_float([
        r"(?:通道宽度|主通道)\D{0,8}(\d+(?:\.\d+)?)\s*[米m]",
        r"aisle\s*width\D{0,5}(\d+(?:\.\d+)?)\s*m",
    ])
    max_load_kg = number([r"(?:承重|载荷|载重)\D{0,8}(\d+)\s*kg", r"load\D{0,5}(\d+)\s*kg"])
    agv_turn_radius = number_float([
        r"(?:转弯半径|最小转弯)\D{0,8}(\d+(?:\.\d+)?)\s*[米m]",
        r"turn\s*radius\D{0,5}(\d+(?:\.\d+)?)\s*m",
    ])
    shifts = number([r"(?:班次|每天.*班)\D{0,4}(\d+)", r"shifts?\D{0,5}(\d+)"])
    budget_m = number([r"(?:预算|投资|采购额)\D{0,8}(\d+)\s*(?:万|w)", r"budget\D{0,5}(\d+)\s*k"])
    sla_minutes = number([r"(?:sla|时效|截单|出库时限)\D{0,8}(\d+)\s*(?:分钟|min)", r"sla\D{0,5}(\d+)\s*min"])
    temperature_zones = number([r"(?:温区|温度区间|温度段)\D{0,8}(\d+)", r"temp(?:erature)?\s*zones?\D{0,5}(\d+)"])
    wave = contains("波次")
    order_priority = contains("优先")
    exception_policy = contains("异常")
    fire_doors = number([r"(?:消防门|逃生通道|安全出口)\D{0,8}(\d+)"])

    speed_match = re.search(r"速度(?:倍率)?\D{0,4}(\d(?:\.\d{1,2})?)\s*[xX倍]", text, re.IGNORECASE)
    agv_speed_factor = round(max(0.6, min(1.6, float(speed_match.group(1)))), 2) if speed_match else None
    inbound_pct_match = re.search(r"入库(?:比例|占比|订单)?\D{0,4}(\d{1,2})\s*%", text, re.IGNORECASE)
    inbound_ratio = round(max(0.15, min(0.75, int(inbound_pct_match.group(1)) / 100.0)), 2) if inbound_pct_match else None

    explicit_total = (tote_agv or 0) + (pallet_agv or 0)
    total_agv = explicit_total or generic_agv
    return {
        "industry": industry,
        "warehouse_area_m2": area,
        "daily_orders": daily_orders,
        "peak_orders_per_hour": peak_orders,
        "sku_count": sku_count,
        "tote_agv_count": tote_agv,
        "pallet_agv_count": pallet_agv,
        "agv_count": total_agv,
        "agv_speed_factor": agv_speed_factor,
        "inbound_ratio": inbound_ratio,
        "robotic_arm_count": robotic_arms,
        "pick_station_count": pick_stations,
        "charger_count": chargers,
        "zones": zones,
        "flows": flows,
        "objectives": objectives,
        "targets": {
            "order_completion_rate": completion,
            "average_wait_seconds": wait_seconds,
            "device_utilization_rate": utilization,
        },
        # 物理与业务约束（P1-11）：未提取时为 None，前端可引导用户补充
        "physical": {
            "length_m": length_m,
            "width_m": width_m,
            "height_m": height_m,
            "rack_count": rack_count,
            "rack_levels": rack_levels,
            "aisle_width_m": aisle_width,
            "max_load_kg": max_load_kg,
            "agv_turn_radius_m": agv_turn_radius,
            "tote_size_mm": None,
            "pallet_size_mm": None,
        },
        "business": {
            "shifts_per_day": shifts,
            "wave_batching": wave,
            "order_priority": order_priority,
            "exception_policy": exception_policy,
            "budget_million": budget_m,
            "sla_minutes": sla_minutes,
            "temperature_zones": temperature_zones,
            "fire_doors": fire_doors,
        },
        "source_count": len(sources or []),
    }


def _smart_candidate_scene(
    profile: dict[str, Any], strategy: str, deployment: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Build three genuinely different, collision-free warehouse layouts.

    The LLM supplies business facts and deployment deltas.  This function turns
    those facts into deterministic editor geometry so the selected candidate,
    editor and simulation all consume the same scene snapshot.
    """
    import math

    strategy = strategy if strategy in {"balanced", "throughput", "energy_saver"} else "balanced"
    deployment = deployment or {}

    def integer(value: Any, default: int = 0) -> int:
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    area = max(500, integer(profile.get("warehouse_area_m2"), 2000))
    daily_orders = max(200, integer(profile.get("daily_orders"), 2000))
    peak_orders = max(50, integer(profile.get("peak_orders_per_hour"), max(100, daily_orders // 8)))
    sku_count = max(200, integer(profile.get("sku_count"), daily_orders // 2))
    generic_agv = max(0, integer(profile.get("agv_count")))
    tote_base = integer(profile.get("tote_agv_count"))
    pallet_base = integer(profile.get("pallet_agv_count"))
    if tote_base + pallet_base == 0:
        tote_base = generic_agv or max(4, math.ceil(peak_orders / 120))
    elif generic_agv > tote_base + pallet_base:
        tote_base += generic_agv - tote_base - pallet_base

    tote_count = max(1, tote_base + integer(deployment.get("tote_agv_delta")))
    pallet_count = max(0, pallet_base + integer(deployment.get("pallet_agv_delta")))
    pick_count = max(2, integer(profile.get("pick_station_count"), max(2, math.ceil(peak_orders / 220))) + integer(deployment.get("pick_station_delta")))
    pack_count = max(1, math.ceil(pick_count / 2) + integer(deployment.get("pack_station_delta")))
    arm_count = max(1, integer(profile.get("robotic_arm_count"), max(1, pack_count)) + integer(deployment.get("robotic_arm_delta") or deployment.get("arm_delta")))
    charger_count = max(2, integer(profile.get("charger_count"), math.ceil((tote_count + pallet_count) / 4)) + integer(deployment.get("charger_delta")))
    default_rows = {"balanced": 3, "throughput": 4, "energy_saver": 2}[strategy]
    storage_rows = max(1, min(4, integer(deployment.get("storage_rows"), default_rows)))

    canvas_width = max(1500, min(2400, int(round(math.sqrt(area * 1.5) * 20 / 50) * 50)))
    canvas_height = max(1000, min(1600, int(round(canvas_width / 1.5 / 50) * 50)))
    components: list[dict[str, Any]] = []

    def add(
        component_id: str,
        component_type: str,
        name: str,
        x: float,
        y: float,
        width: float,
        height: float,
        properties: dict[str, Any] | None = None,
    ) -> None:
        components.append({
            "id": component_id,
            "type": component_type,
            "name": name,
            "x": round(x), "y": round(y),
            "width": round(width), "height": round(height),
            "rotation": 0,
            "properties": properties or {},
        })

    strategy_color = {
        "balanced": "#2563eb",
        "throughput": "#0891b2",
        "energy_saver": "#059669",
    }[strategy]
    layout_focus = str(deployment.get("layout_focus") or {
        "balanced": "U 型主物流环线，入库和出库共享中央横向通道",
        "throughput": "左右直通双通道，拣选与打包工位并联扩容",
        "energy_saver": "紧凑回字形路网，充电区靠近任务回流点",
    }[strategy])

    # Receiving and inbound preparation chain.
    inbound_y = 90
    inbound_chain = [
        ("recv", "收货月台", "inbound", 50, 118, "#f59e0b"),
        ("qc", "质检工位", "qc", 210, 112, "#eab308"),
        ("inbuf", "入库缓存区", "inbound_buffer", 365, 118, "#fb923c"),
    ]
    for order, (sid, label, role, x, width, color) in enumerate(inbound_chain, start=1):
        add(f"station-{sid}", "station", label, x, inbound_y, width, 72, {
            "station_type": role, "zone_role": role, "workflow_order": order, "color": color,
        })
    add("conveyor-recv-qc", "conveyor", "收货质检输送线", 168, inbound_y + 22, 42, 28, {"flow": "inbound", "color": "#64748b"})
    add("conveyor-qc-buffer", "conveyor", "质检缓存输送线", 322, inbound_y + 22, 43, 28, {"flow": "inbound", "color": "#64748b"})

    # Storage topology changes materially by strategy.
    storage_x = 520
    storage_y = 70
    storage_width = max(650, canvas_width - 820)
    storage_height = min(500, canvas_height * 0.43)
    shelf_target = max(storage_rows * 3, min(48, max(math.ceil(sku_count / 120), math.ceil(daily_orders / 420))))
    shelf_columns = max(3, math.ceil(shelf_target / storage_rows))
    column_gap = 34 if strategy == "throughput" else 46 if strategy == "balanced" else 58
    row_gap = storage_height / storage_rows
    shelf_width = max(78, min(145, (storage_width - column_gap * max(0, shelf_columns - 1)) / shelf_columns))
    shelf_height = 48 if strategy != "energy_saver" else 56
    shelf_index = 0
    for row in range(storage_rows):
        row_offset = 0
        if strategy == "balanced" and row % 2:
            row_offset = min(24, column_gap / 2)
        if strategy == "energy_saver" and row % 2:
            row_offset = 36
        for column in range(shelf_columns):
            if shelf_index >= shelf_target:
                break
            x = storage_x + row_offset + column * (shelf_width + column_gap)
            if x + shelf_width > storage_x + storage_width:
                break
            y = storage_y + row * row_gap
            add(f"shelf-{shelf_index + 1:03d}", "shelf", f"高位货架 {shelf_index + 1:02d}", x, y, shelf_width, shelf_height, {
                "levels": 5 if area >= 5000 else 4,
                "capacity": max(120, math.ceil(sku_count / max(1, shelf_target)) * 8),
                "storage_type": "high_bay",
                "strategy": strategy,
                "color": strategy_color,
            })
            shelf_index += 1

    process_y = max(620, int(storage_y + storage_height + 95))
    pick_positions: list[tuple[float, float]] = []
    for index in range(pick_count):
        row, column = divmod(index, 4)
        x = storage_x + column * 135
        y = process_y + row * 92
        pick_positions.append((x, y))
        add(f"station-pick-{index + 1:02d}", "station", f"拣选工位 {index + 1}", x, y, 92, 62, {
            "station_type": "pick", "zone_role": "pick", "workflow_order": 5,
            "capacity_per_hour": 190 if strategy == "throughput" else 155,
            "color": "#f97316",
        })

    sort_x = min(canvas_width - 590, storage_x + 590)
    add("station-sort-01", "station", "订单分拣站", sort_x, process_y, 104, 62, {
        "station_type": "sort", "zone_role": "sort", "workflow_order": 6, "color": "#14b8a6",
    })
    pack_x = sort_x + 145
    pack_positions: list[tuple[float, float]] = []
    for index in range(pack_count):
        row, column = divmod(index, 2)
        x = pack_x + column * 130
        y = process_y + row * 92
        pack_positions.append((x, y))
        add(f"station-pack-{index + 1:02d}", "station", f"打包工位 {index + 1}", x, y, 94, 62, {
            "station_type": "pack", "zone_role": "pack", "workflow_order": 7,
            "capacity_per_hour": 175 if strategy == "throughput" else 145,
            "color": "#ef4444",
        })

    outbound_x = canvas_width - 245
    add("station-outbuf", "station", "出库缓存区", outbound_x, process_y, 94, 62, {
        "station_type": "outbound_buffer", "zone_role": "outbound_buffer", "workflow_order": 8, "color": "#84cc16",
    })
    add("station-ship", "station", "发货月台", canvas_width - 125, process_y, 80, 62, {
        "station_type": "outbound", "zone_role": "outbound", "workflow_order": 9, "color": "#65a30d",
    })
    add("conveyor-sort-pack", "conveyor", "分拣打包输送线", sort_x + 104, process_y + 18, max(38, pack_x - sort_x - 104), 28, {"flow": "outbound", "color": "#475569"})
    add("conveyor-outbound", "conveyor", "打包出库输送线", min(pack_x + 225, outbound_x - 90), process_y + 18, max(40, outbound_x - min(pack_x + 225, outbound_x - 90)), 28, {"flow": "outbound", "color": "#475569"})

    # Arms are assigned to concrete work cells and placed in the service strip.
    arm_targets = [
        *((x, y, f"station-pack-{index + 1:02d}") for index, (x, y) in enumerate(pack_positions)),
        *((x, y, f"station-pick-{index + 1:02d}") for index, (x, y) in enumerate(pick_positions)),
    ]
    available_arm_width = max(320, canvas_width - storage_x - 180)
    arms_per_row = max(1, int(available_arm_width / 64))
    for index in range(arm_count):
        _, _, station_id = arm_targets[index % len(arm_targets)]
        arm_row, arm_column = divmod(index, arms_per_row)
        arm_x = storage_x + arm_column * 64
        arm_y = process_y - 58 - arm_row * 54
        add(f"arm-{index + 1:03d}", "arm", f"协作机械臂 {index + 1}", arm_x, arm_y, 46, 46, {
            "station_id": station_id,
            "reach_mm": 2200, "payload_kg": 20, "color": "#f59e0b",
        })

    # Charging, maintenance and differentiated AGV parking bays.
    service_y = canvas_height - 95
    for index in range(charger_count):
        add(f"charger-{index + 1:02d}", "charger", f"智能充电桩 {index + 1}", 55 + index * 64, service_y, 42, 42, {
            "charger_type": "fast" if strategy == "throughput" else "opportunity",
            "power_kw": 30 if strategy == "throughput" else 18,
            "color": "#10b981",
        })
    add("station-maintenance", "station", "设备维修区", canvas_width - 225, service_y - 10, 140, 62, {
        "station_type": "maintenance", "zone_role": "maintenance", "color": "#64748b",
    })

    agv_start_x = 430
    agv_spacing = 52
    total_agv = tote_count + pallet_count
    for index in range(total_agv):
        row, column = divmod(index, max(1, int((canvas_width - 760) / agv_spacing)))
        agv_type = "tote_amr" if index < tote_count else "pallet_amr"
        add(f"agv-{index + 1:03d}", "agv", f"{'料箱AMR' if agv_type == 'tote_amr' else '托盘AMR'} {index + 1}", agv_start_x + column * agv_spacing, service_y - row * 48, 34 if agv_type == "tote_amr" else 44, 26 if agv_type == "tote_amr" else 32, {
            "agv_type": agv_type,
            "optimized_strategy": strategy,
            "layout_focus": layout_focus,
            "battery": 100,
            "color": strategy_color if agv_type == "tote_amr" else "#eab308",
        })

    return {
        "schema_version": "1.0",
        "canvas": {"width": canvas_width, "height": canvas_height, "scale": 1},
        "components": components,
    }
