"""requirement_detector.py — Requirement 冲突与缺失检测（Phase B4）

- RequirementConflictDetector：同字段多来源值冲突 → CONFLICT（禁止 AI 静默选择）
- 缺失关键字段标记：MISSING_REQUIRED（不随便填默认值）
- 溯源优先级：USER_CONFIRMED > STRUCTURED_FILE > RULE_EXTRACTION > AI_EXTRACTION > DEFAULT
"""

from __future__ import annotations

import re
from typing import Any

# 关键字段（缺失即 MISSING_REQUIRED，方案第十条）
REQUIRED_FIELDS: dict[str, str] = {
    "warehouse_area_m2": "仓库面积",
    "daily_orders": "日订单量",
    "tote_agv_count": "AGV 数量",
    "robotic_arm_count": "机械臂数量",
    "pick_station_count": "拣选工位",
    "charger_count": "充电桩",
}
# 缺失时可以给出 AI 建议值（value 与 suggested_value 分离，方案第十一条）
SUGGESTABLE_FIELDS: dict[str, Any] = {
    "warehouse_area_m2": 2000,
    "daily_orders": 2000,
    "tote_agv_count": 6,
    "robotic_arm_count": 2,
    "pick_station_count": 3,
    "charger_count": 2,
}

SOURCE_PRIORITY = ["USER_CONFIRMED", "STRUCTURED_FILE", "RULE_EXTRACTION", "AI_EXTRACTION", "DEFAULT"]


def _extract_values_from_text(text: str, field: str) -> list[float]:
    """从文本提取该字段的数值（用于跨文件冲突检测）。"""
    patterns = {
        "warehouse_area_m2": [r"(?:面积|仓库面积|建筑面积)\D{0,8}(\d+(?:\.\d+)?)", r"(\d+(?:\.\d+)?)\s*(?:平方米|平米|㎡)"],
        "daily_orders": [r"(?:每日|每天|日均|日处理|日订单量)\D{0,8}(\d+(?:\.\d+)?)", r"daily\s*orders?\D{0,5}(\d+)"],
        "tote_agv_count": [r"(\d+)\s*台?\s*(?:料箱|潜伏式|tote)\s*(?:agv|amr)", r"(\d+)\s*台?\s*(?:agv|amr)"],
        "robotic_arm_count": [r"(\d+)\s*台?\s*机械臂", r"robotic?\s*arms?\D{0,5}(\d+)"],
        "pick_station_count": [r"(\d+)\s*个?\s*拣选工位", r"pick(?:ing)?\s*stations?\D{0,5}(\d+)"],
        "charger_count": [r"(\d+)\s*个?\s*充电桩", r"chargers?\D{0,5}(\d+)"],
    }
    values: list[float] = []
    for pattern in patterns.get(field, []):
        values.extend(float(m.group(1)) for m in re.finditer(pattern, text, re.IGNORECASE))
    return values


def detect_field_conflicts(
    sources: list[dict[str, Any]], profile: dict[str, Any]
) -> list[dict[str, Any]]:
    """跨来源冲突检测（方案第九条）：同字段多个来源给出不同值 → CONFLICT。

    返回 [{field, values, sources, resolved: False}]；冲突绝不静默覆盖，
    由 resolve_conflicts 端点由用户裁决。
    """
    conflicts: list[dict[str, Any]] = []
    field_values: dict[str, dict[str, Any]] = {}
    for source in sources:
        name = str(source.get("name") or source.get("kind") or "source")
        text = str(source.get("content") or source.get("content_preview") or "")
        for field in REQUIRED_FIELDS:
            for value in _extract_values_from_text(text, field):
                field_values.setdefault(field, {"values": [], "sources": []})
                field_values[field]["values"].append(value)
                field_values[field]["sources"].append(name)
    for field, info in field_values.items():
        values = info["values"]
        if len(values) >= 2 and max(values) - min(values) > 1e-6:
            conflicts.append(
                {
                    "field": field,
                    "values": values,
                    "sources": info["sources"],
                    "resolved": False,
                }
            )
    # 与规则提取画像值冲突（AI 结果 vs 规则结果）
    for field in REQUIRED_FIELDS:
        rule_value = profile.get(field)
        if rule_value is not None and field in field_values:
            if any(abs(float(v) - float(rule_value)) > 1e-6 for v in field_values[field]["values"]):
                conflicts.append(
                    {
                        "field": field,
                        "values": [*field_values[field]["values"], float(rule_value)],
                        "sources": [*field_values[field]["sources"], "rule_extraction"],
                        "resolved": False,
                    }
                )
    return conflicts


def detect_missing_fields(profile: dict[str, Any]) -> list[dict[str, Any]]:
    """缺失关键字段检测（方案第十条）：标记 MISSING_REQUIRED，不填默认值。

    建议值放 suggested_value（方案第十一条），用户确认后才进入正式画像。
    """
    missing: list[dict[str, Any]] = []
    for field, label in REQUIRED_FIELDS.items():
        value = profile.get(field)
        if value is None or (isinstance(value, (int, float)) and float(value) <= 0):
            missing.append(
                {
                    "field": field,
                    "label": label,
                    "status": "MISSING_REQUIRED",
                    "suggested_value": SUGGESTABLE_FIELDS.get(field),
                    "confirmed": False,
                }
            )
    return missing


def apply_user_confirmation(
    profile: dict[str, Any],
    confirmed_fields: dict[str, Any],
    source: str = "USER_CONFIRMED",
) -> dict[str, Any]:
    """用户确认值覆盖（方案第八条）：USER_CONFIRMED 优先级最高，AI 不得覆盖。"""
    updated = dict(profile)
    for field, value in (confirmed_fields or {}).items():
        if value is None:
            continue
        if isinstance(value, dict):
            value = value.get("value", value)
        updated[field] = value
        updated[f"{field}_source"] = source
    return updated
