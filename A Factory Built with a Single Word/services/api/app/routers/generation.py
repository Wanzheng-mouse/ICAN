"""AI requirement analysis and candidate scene generation endpoints."""

from __future__ import annotations

import concurrent.futures
from copy import deepcopy
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database import SessionLocal, get_db
from app.domain import (
    User,
    add_scenario_version,
    get_current_user,
    get_or_404,
    require_project_access,
    scenario_to_read,
)
from app.models import GenerationJob, Scenario, Template
from app.schemas import (
    GenerationCandidateApplyCreate,
    GenerationCandidatesRead,
    RequirementAnalysisRead,
    RequirementAnalyzeCreate,
    ScenarioData,
    ScenarioRead,
)
from app.shared import PREFIX, _requirement_profile, logger

router = APIRouter()


def _apply_confirmation_to_profile(
    profile: dict[str, Any],
    assumptions: list[str],
    questions_answers: dict[str, Any],
) -> dict[str, Any]:
    """用户确认的假设与问题答案 → 画像字段覆盖（数值/结论真实影响候选生成）。

    关键词映射与前端编辑页一致；仅当答案提供明确数值/结论时覆盖，
    避免 AI 默认值被用户无意的空格答案覆盖。
    """
    import re

    profile = deepcopy(profile)
    answer_texts = [str(v) for v in questions_answers.values() if v and str(v).strip()]
    # 数值字段关键词 → profile key
    numeric_map = [
        (["日均", "daily", "订单量"], "daily_orders"),
        (["峰值", "peak"], "peak_orders_per_hour"),
        (["sku", "品类"], "sku_count"),
        (["面积", "平方"], "warehouse_area_m2"),
        (["料箱", "tote"], "tote_agv_count"),
        (["托盘", "pallet"], "pallet_agv_count"),
        (["机械臂", "arm"], "robotic_arm_count"),
        (["拣选", "pick", "工位"], "pick_station_count"),
        (["充电", "charger"], "charger_count"),
        (["agv", "agv数量"], "agv_count"),
        (["工作时长", "小时"], "work_hours_per_day"),
    ]
    for text in answer_texts:
        # 从答案提取数字（支持"约 5000 单"、"每天 8 小时"、"面积 6000 ㎡"等）
        numbers = re.findall(r"(\d+(?:\.\d+)?)", text)
        if not numbers:
            continue
        value = float(numbers[0])
        for keywords, key in numeric_map:
            if any(kw in text.lower() for kw in keywords) and key in profile:
                profile[key] = value
                break
    # 假设确认：勾选的假设不再作为"未知"，可补默认值（如未明确时采用假设数值）
    for assumption in assumptions:
        low = assumption.lower()
        if "约" in low or "按" in low:
            numbers = re.findall(r"(\d+(?:\.\d+)?)", low)
            if numbers:
                value = float(numbers[0])
                for keywords, key in numeric_map:
                    if (
                        any(kw in low for kw in keywords)
                        and key in profile
                        and profile.get(key) is None
                    ):
                        profile[key] = value
                        break
    return profile


def _requirement_conflicts(profile: dict[str, Any]) -> list[str]:
    """确定性需求冲突检测（P1-20）：能力 vs 目标，独立于 Agnes。

    返回冲突说明列表；为空表示未发现明显矛盾。
    """
    conflicts: list[str] = []
    daily = int(profile.get("daily_orders") or 0)
    peak = int(profile.get("peak_orders_per_hour") or 0)
    work_hours = float(profile.get("work_hours_per_day") or 10.0)
    agv = int(profile.get("agv_count") or profile.get("tote_agv_count") or 0) + int(
        profile.get("pallet_agv_count") or 0
    )
    arms = int(profile.get("robotic_arm_count") or 0)
    area = int(profile.get("warehouse_area_m2") or 0)

    # 设备能力 vs 目标吞吐（经验系数：单 AGV ~30 单/小时、单机械臂 ~60 单/小时）
    if daily > 0 and work_hours > 0:
        hourly_target = daily / max(work_hours, 1)
        if agv > 0 and hourly_target > agv * 30:
            conflicts.append(
                f"AGV 能力不足：日均 {daily} 单需约 {int(hourly_target / 30) + 1} 台 AGV（当前 {agv} 台）"
            )
        if arms > 0 and hourly_target > arms * 60:
            conflicts.append(
                f"机械臂能力不足：高峰每小时约 {int(peak or hourly_target)} 单需约 {int((peak or hourly_target) / 60) + 1} 台机械臂（当前 {arms} 台）"
            )
    # 场地面积 vs 设备密度（经验系数：每台 AGV 至少 ~60㎡ 作业空间）
    if area > 0 and agv > 0 and area < agv * 60:
        conflicts.append(
            f"场地面积不足：{area}㎡ 按每台 AGV 约 60㎡ 估算仅支持约 {area // 60} 台 AGV（当前 {agv} 台）"
        )
    # 充电桩数量（经验系数：每 ~8 台 AGV 至少 1 个充电桩）
    chargers = int(profile.get("charger_count") or 0)
    if agv > 0 and chargers > 0 and agv / max(chargers, 1) > 8:
        conflicts.append(
            f"充电桩可能不足：{agv} 台 AGV 建议至少 {int(agv / 8) + 1} 个充电桩（当前 {chargers} 个）"
        )
    return conflicts


def _build_analysis(requirement: str, sources: list[dict[str, Any]]) -> dict[str, Any]:
    """Run Agnes when configured and retain a useful, explicit fallback.

    LLM 调用失败（401/超时/异常）一律降级为规则兜底并保留原因，
    不会让整条链路失败——规则结果与风险提示依然有效（P1-72）。
    """
    profile = _requirement_profile(requirement, sources)
    result: dict[str, Any] = {}
    llm_error: str | None = None
    llm_latency_ms: int | None = None
    if settings.agnes_api_key:
        from app.main import analyze_with_agnes

        # 上传附件内容参与分析：读取文本类文件内容（前 3000 字符）作为 AI 输入
        enriched_sources = _enrich_sources_with_content(sources)
        try:
            import time as _time

            _t0 = _time.perf_counter()
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(
                    analyze_with_agnes, requirement, enriched_sources, settings
                )
                result = future.result(timeout=settings.agnes_request_timeout_seconds)
            llm_latency_ms = int((_time.perf_counter() - _t0) * 1000)
        except concurrent.futures.TimeoutError:
            llm_error = "Agnes 分析超时，已降级为规则分析"
        except Exception as exc:  # noqa: BLE001
            raw_err = str(exc)
            logger.warning("Agnes LLM call failed, falling back to rules: %s", raw_err[:400])
            low_err = raw_err.lower()
            if (
                "401" in raw_err
                or "invalid token" in low_err
                or "unauthorized" in low_err
                or "api key" in low_err
            ):
                llm_error = "Agnes 模型鉴权失败（API Key 无效或已过期），已自动降级为规则解析"
            elif "429" in raw_err or "rate_limit" in low_err or "quota" in low_err:
                llm_error = "Agnes 今日额度已用完或触发限流，已自动降级为规则解析（本次未应用平面图视觉参数）"
            elif "timeout" in low_err or "timed out" in low_err:
                llm_error = "Agnes 模型响应超时，已自动降级为规则解析"
            else:
                llm_error = "Agnes 模型暂不可用，已自动降级为规则解析"

    used_llm = bool(result)
    # 画像合并：规则提取为底，Agnes 字段级覆盖（仅覆盖非 None 值），物理/业务按字段补缺
    if result.get("profile"):
        for key, value in result["profile"].items():
            if isinstance(value, dict) and isinstance(profile.get(key), dict):
                merged = dict(profile[key])
                merged.update({k: v for k, v in value.items() if v is not None})
                profile[key] = merged
            elif value is not None:
                profile[key] = value
    # 确定性冲突检测：独立于 AI 的能力/容量规则校验
    conflicts = _requirement_conflicts(profile)
    risks = list(dict.fromkeys([*(result.get("risks") or []), *conflicts]))
    if llm_error:
        risks.append(llm_error)
    # 可审计信息（P1-30）：模型、耗时、来源、Prompt 版本（无独立列，存 analysis dict）
    audit = {
        "model": settings.llm_model if used_llm else "rule-based",
        "analysis_version": int(result.get("analysis_version") or 1),
        "prompt_version": "v3-physical-business" if used_llm else None,
        "llm_latency_ms": llm_latency_ms,
        "source_file_count": len(sources),
        "truncated_sources": sum(1 for s in sources if s.get("content_truncated")),
        "llm_error": llm_error,
    }
    return {
        "profile": profile,
        "summary": "已基于业务约束完成语义分析"
        if used_llm
        else "已完成规则兜底分析；配置 Agnes API 后可获得更深入的语义推理",
        "analysis_method": "agnes_structured_output" if used_llm else "deterministic_fallback",
        "assumptions": result.get("assumptions") or [],
        "questions": result.get("questions") or [],
        "risks": risks,
        "audit": audit,
        "confidence": 82 if used_llm else 58,
        "source_summary": [
            f"{source.get('kind', 'other')}: {source.get('name', '')}" for source in sources
        ],
        "operational_design": {},
        "candidate_guidance": [],
        **result,
    }


_TEXT_EXTS = {".txt", ".csv", ".json", ".yaml", ".yml", ".md"}
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
_IMAGE_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}
_TEXT_MAX_CHARS = 3000
_IMAGE_MAX_BYTES = 4 * 1024 * 1024


def _enrich_sources_with_content(sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """把 sources 中的文本摘要与平面图图片（base64 data URL）提取出来，供 LLM 多模态解析。"""
    import base64
    from pathlib import Path

    enriched: list[dict[str, Any]] = []
    for source in sources:
        item = dict(source)
        # 1) 直接携带的内容（前端文本或 data:image/... base64）
        content = item.get("content")
        if isinstance(content, str) and content.startswith("data:image/"):
            item["image_data_url"] = content
            item["parse_status"] = "vision_ready"
            item.pop("content", None)
            enriched.append(item)
            continue

        # 2) 项目文件：file_id + project_id → uploads/{project_id}/{stored_name}
        if not content and item.get("file_id") and item.get("project_id"):
            try:
                from app.database import SessionLocal
                from app.models import ProjectFile

                with SessionLocal() as db:
                    file_row = db.get(ProjectFile, item["file_id"])
                    if file_row and file_row.project_id == item["project_id"]:
                        # 溯源字段（P0-1）：哈希 + 解析状态随附件进入分析
                        item["sha256"] = file_row.sha256
                        item["parse_status"] = file_row.parse_status or "unsupported"
                        ext = Path(file_row.stored_name).suffix.lower()
                        path = (
                            Path(settings.upload_dir).resolve()
                            / file_row.project_id
                            / file_row.stored_name
                        )
                        if ext in _TEXT_EXTS and path.exists():
                            raw = path.read_bytes()[: _TEXT_MAX_CHARS * 4]
                            content = raw.decode("utf-8", errors="ignore")[:_TEXT_MAX_CHARS]
                        elif ext in _IMAGE_EXTS and path.exists():
                            img_bytes = path.read_bytes()
                            if 0 < len(img_bytes) <= _IMAGE_MAX_BYTES:
                                mime = _IMAGE_MIME.get(ext, "image/png")
                                b64 = base64.b64encode(img_bytes).decode("ascii")
                                item["image_data_url"] = f"data:{mime};base64,{b64}"
                                item["parse_status"] = "vision_ready"
            except Exception:  # noqa: BLE001  # 附件读取失败不阻塞分析
                content = None
        if content:
            item["content_preview"] = content
            # 截断标记：让 AI/用户知道仅分析了文件开头部分
            file_size = (source.get("size") or 0) or (len(content) * 4 if content else 0)
            if file_size > _TEXT_MAX_CHARS * 4 or len(content) >= _TEXT_MAX_CHARS:
                item["content_truncated"] = True
        enriched.append(item)
    return enriched


def _analysis_read(job: GenerationJob) -> RequirementAnalysisRead:
    analysis = job.analysis or {}
    return RequirementAnalysisRead(
        job_id=job.id,
        status=job.status,
        summary=str(analysis.get("summary") or "需求已分析"),
        analysis_method=str(analysis.get("analysis_method") or "deterministic_fallback"),
        profile=analysis.get("profile") or {},
        assumptions=analysis.get("assumptions") or [],
        questions=analysis.get("questions") or [],
        risks=analysis.get("risks") or [],
        confidence=int(analysis.get("confidence") or 0),
        source_summary=analysis.get("source_summary") or [],
        operational_design=analysis.get("operational_design") or {},
        candidate_guidance=analysis.get("candidate_guidance") or [],
    )


def _run_analysis_job(job_id: str) -> None:
    """Background worker using its own database session."""
    db = SessionLocal()
    try:
        job = db.get(GenerationJob, job_id)
        if job is None:
            return
        job.status = "analyzing"
        db.commit()
        try:
            job.analysis = _build_analysis(job.requirement, job.source_files or [])
            job.status = "analyzed"
        except Exception as exc:  # noqa: BLE001  # 仅内部硬错误（非 LLM 层）置失败
            logger.exception("Requirement analysis crashed for job %s", job.id)
            job.status = "failed"
            job.analysis = {
                "profile": _requirement_profile(job.requirement, job.source_files or []),
                "error": f"需求分析内部错误：{exc}",
            }
        db.commit()
    finally:
        db.close()


@router.post(
    f"{PREFIX}/generation/analyze", response_model=RequirementAnalysisRead, tags=["generation"]
)
def analyze_requirement(
    payload: RequirementAnalyzeCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RequirementAnalysisRead:
    sources = [source.model_dump() for source in (payload.sources or [])]
    job = GenerationJob(
        user_id=user.id,
        project_id=payload.project_id,
        requirement=payload.requirement.strip(),
        source_files=sources,
        status="analyzing",
    )
    db.add(job)
    db.flush()
    try:
        job.analysis = _build_analysis(job.requirement, sources)
        job.status = "analyzed"
    except concurrent.futures.TimeoutError:
        job.status = "failed"
        job.analysis = {
            "profile": _requirement_profile(job.requirement, sources),
            "error": "Agnes 分析超过 5 分钟，请稍后重试",
        }
        db.commit()
        raise HTTPException(status_code=504, detail=job.analysis["error"]) from None
    except Exception as exc:
        logger.exception("Agnes analysis failed for job %s", job.id)
        job.status = "failed"
        job.analysis = {
            "profile": _requirement_profile(job.requirement, sources),
            "error": f"Agnes 分析失败：{exc}",
        }
        db.commit()
        raise HTTPException(status_code=502, detail=job.analysis["error"]) from exc
    db.commit()
    db.refresh(job)
    return _analysis_read(job)


@router.post(f"{PREFIX}/generation/analyze-async", tags=["generation"], status_code=202)
def analyze_requirement_async(
    payload: RequirementAnalyzeCreate,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    sources = [source.model_dump() for source in (payload.sources or [])]
    job = GenerationJob(
        user_id=user.id,
        project_id=payload.project_id,
        requirement=payload.requirement.strip(),
        source_files=sources,
        status="queued",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    background_tasks.add_task(_run_analysis_job, job.id)
    return {"job_id": job.id, "status": job.status, "stage": "queued"}


@router.get(f"{PREFIX}/generation/{{job_id}}", tags=["generation"])
def get_generation_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any] | RequirementAnalysisRead:
    job = get_or_404(GenerationJob, job_id, db, "Generation job")
    if job.user_id != user.id and user.role != "admin":
        raise HTTPException(status_code=404, detail="需求分析任务不存在")
    if job.status == "analyzed":
        return _analysis_read(job)
    return {
        "job_id": job.id,
        "status": job.status,
        "stage": job.status,
        "error": (job.analysis or {}).get("error"),
    }


def _candidate_metrics(
    profile: dict[str, Any], strategy: str, deployment: dict[str, Any]
) -> dict[str, float]:
    daily_orders = max(1, int(profile.get("daily_orders") or 3000))
    peak_orders = max(1, int(profile.get("peak_orders_per_hour") or daily_orders / 10))
    tote = max(
        0, int(profile.get("tote_agv_count") or 0) + int(deployment.get("tote_agv_delta") or 0)
    )
    pallet = max(
        0, int(profile.get("pallet_agv_count") or 0) + int(deployment.get("pallet_agv_delta") or 0)
    )
    generic = max(0, int(profile.get("agv_count") or 0)) if tote + pallet == 0 else 0
    arms = max(
        0,
        int(profile.get("robotic_arm_count") or 0) + int(deployment.get("robotic_arm_delta") or 0),
    )
    stations = max(
        1,
        int(profile.get("pick_station_count") or 2)
        + int(deployment.get("pick_station_delta") or 0),
    )
    chargers = max(
        1, int(profile.get("charger_count") or 2) + int(deployment.get("charger_delta") or 0)
    )
    factors = {
        "balanced": (1.0, 1.0, 1.0),
        "throughput": (1.16, 0.78, 1.18),
        "energy_saver": (0.90, 1.18, 0.74),
    }
    capacity_factor, wait_factor, energy_factor = factors[strategy]
    robot_capacity = (tote * 58 + pallet * 34 + generic * 48) * capacity_factor
    station_capacity = (stations * 190 + arms * 105) * capacity_factor
    hourly_capacity = max(
        1.0, min(robot_capacity or station_capacity, station_capacity or robot_capacity)
    )
    completion = min(99.5, 76 + 23 * min(1.0, hourly_capacity / peak_orders))
    wait_seconds = max(8.0, (peak_orders / hourly_capacity) * 18 * wait_factor)
    energy = min(100.0, (42 + (tote + pallet + generic) * 2.2 + chargers * 1.4) * energy_factor)
    return {
        "throughput": round(completion, 1),
        "wait_seconds": round(wait_seconds, 1),
        "energy": round(energy, 1),
        "estimated_hourly_capacity": round(hourly_capacity, 1),
    }


def _candidate_suitability(
    profile: dict[str, Any], strategy: str, metrics: dict[str, float], guidance: dict[str, Any]
) -> int:
    key_fields = (
        "warehouse_area_m2",
        "daily_orders",
        "peak_orders_per_hour",
        "sku_count",
        "tote_agv_count",
        "pallet_agv_count",
    )
    completeness = sum(profile.get(key) not in (None, "", 0) for key in key_fields) / len(
        key_fields
    )
    target_completion = float(
        (profile.get("targets") or {}).get("order_completion_rate")
        or (profile.get("targets") or {}).get("completion_rate")
        or 98
    )
    target_wait = float((profile.get("targets") or {}).get("average_wait_seconds") or 30)
    score = 58 + completeness * 22
    score += max(-12, min(10, (metrics["throughput"] - target_completion) * 1.5))
    score += max(-10, min(8, (target_wait - metrics["wait_seconds"]) / 3))
    objectives = " ".join(str(item) for item in (profile.get("objectives") or []))
    if strategy == "throughput" and any(word in objectives for word in ("吞吐", "完成率", "高峰")):
        score += 6
    if strategy == "energy_saver" and any(word in objectives for word in ("能耗", "节能", "空驶")):
        score += 6
    if strategy == "balanced" and not guidance:
        score += 2
    return max(35, min(97, round(score)))


@router.post(
    f"{PREFIX}/generation/{{job_id}}/candidates",
    response_model=GenerationCandidatesRead,
    tags=["generation"],
)
def generate_candidates(
    job_id: str,
    payload: dict[str, Any] | None = Body(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    job = get_or_404(GenerationJob, job_id, db, "Generation job")
    if job.user_id != user.id and user.role != "admin":
        raise HTTPException(status_code=404, detail="需求分析任务不存在")
    if job.status not in {"analyzed", "ready"}:
        raise HTTPException(status_code=409, detail="需求分析尚未完成")

    profile = deepcopy(
        (payload and payload.get("profile")) or (job.analysis or {}).get("profile") or {}
    )
    # Retain original single-word prompt so deterministic overrides (speed/ratio/counts) match user intent.
    if job.requirement and not profile.get("raw_text"):
        profile["raw_text"] = job.requirement
    # 用户确认的假设与问题答案真正影响候选：解析答案中的数值/结论覆盖画像字段
    questions_answers = (payload and payload.get("questions")) or {}
    assumptions = (payload and payload.get("assumptions")) or []
    profile = _apply_confirmation_to_profile(profile, assumptions, questions_answers)
    templates = (
        db.query(Template).filter(Template.category == "scene", Template.published.is_(True)).all()
    )
    modes = [
        ("balanced", "均衡调度方案", "在吞吐、等待、设备利用率与能耗之间取得稳定平衡。"),
        ("throughput", "峰值吞吐方案", "围绕高峰订单进行并行分区、快慢车道和工位扩容。"),
        ("energy_saver", "节能韧性方案", "采用错峰充电、任务合并与短路径策略降低空驶和能耗。"),
    ]
    guidance = {
        str(item.get("strategy")): item
        for item in (job.analysis or {}).get("candidate_guidance", [])
        if isinstance(item, dict) and item.get("strategy")
    }
    candidates: list[dict[str, Any]] = []
    for index, (strategy, default_title, default_description) in enumerate(modes):
        llm_guidance = guidance.get(strategy) or {}
        deployment = (
            llm_guidance.get("deployment")
            if isinstance(llm_guidance.get("deployment"), dict)
            else {}
        )
        from app.services.floorplan_builder import (
            build_candidate_from_blueprint,
            is_usable_blueprint,
        )
        from app.services.golden_templates import build_candidate_from_golden_template

        blueprint = (job.analysis or {}).get("layout_blueprint")
        if is_usable_blueprint(blueprint):
            built_tpl = build_candidate_from_blueprint(blueprint, profile, strategy, deployment)
        else:
            built_tpl = build_candidate_from_golden_template(profile, strategy, deployment)
        data = built_tpl["data"]
        ScenarioData.model_validate(data)
        metrics = _candidate_metrics(profile, strategy, deployment)
        template = templates[min(index, len(templates) - 1)] if templates else None
        reasons = [str(item) for item in (llm_guidance.get("reasons") or [])]
        if not reasons:
            source_label = (
                "平面图实际坐标还原"
                if built_tpl["template_id"] == "floorplan_blueprint_v1"
                else f"命中样板「{built_tpl['name']}」"
            )
            reasons = [
                f"{source_label}：货架 {built_tpl['summary'].get('racks', built_tpl['params']['rack_rows'] * built_tpl['params']['rack_cols'])} 组、机械臂 {built_tpl['params']['inbound_arms']}+{built_tpl['params']['outbound_arms']}、AGV {built_tpl['params']['agv_count']} 台、速度 {built_tpl['params']['agv_speed_factor']}x、入库占比 {int(built_tpl['params']['inbound_ratio'] * 100)}%",
                f"依据日均 {int(profile.get('daily_orders') or 3000)} 单与峰值 {int(profile.get('peak_orders_per_hour') or (profile.get('daily_orders') or 3000) / 10)} 单/小时核算设备能力",
            ]
        candidate = {
            "id": f"{job.id[:8]}-{strategy}",
            "title": str(llm_guidance.get("title") or default_title),
            "strategy": strategy,
            "description": str(llm_guidance.get("description") or default_description),
            "template_id": template.id if template else None,
            "golden_template_id": built_tpl["template_id"],
            "golden_template_params": built_tpl["params"],
            "suitability": _candidate_suitability(profile, strategy, metrics, llm_guidance),
            "reasons": reasons,
            "cautions": [str(item) for item in (llm_guidance.get("cautions") or [])],
            "expected_metrics": metrics,
            "data": data,
        }
        candidates.append(candidate)

    job.analysis = {**(job.analysis or {}), "profile": profile}
    job.candidates = candidates
    job.status = "ready"
    db.commit()
    return {"job_id": job_id, "status": job.status, "candidates": candidates}


@router.post(
    f"{PREFIX}/generation/{{job_id}}/candidates/{{candidate_id}}/apply",
    response_model=ScenarioRead,
    status_code=201,
    tags=["generation"],
)
def apply_generation_candidate(
    job_id: str,
    candidate_id: str,
    payload: GenerationCandidateApplyCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScenarioRead:
    job = get_or_404(GenerationJob, job_id, db, "Generation job")
    if job.user_id != user.id and user.role != "admin":
        raise HTTPException(status_code=404, detail="需求分析任务不存在")
    project = require_project_access(payload.project_id, user, db, write=True)
    if job.project_id and job.project_id != payload.project_id:
        raise HTTPException(status_code=409, detail="候选方案与目标项目不一致")

    if job.selected_candidate_id == candidate_id and job.scenario_id:
        existing = db.get(Scenario, job.scenario_id)
        if existing and existing.project_id == payload.project_id:
            return scenario_to_read(existing, db)

    candidate = next(
        (
            item
            for item in (job.candidates or [])
            if isinstance(item, dict) and item.get("id") == candidate_id
        ),
        None,
    )
    if candidate is None:
        raise HTTPException(status_code=404, detail="候选方案不存在或尚未生成")
    data = ScenarioData.model_validate(candidate.get("data") or {}).model_dump()
    from app.services.navigation_graph import build_navigation_graph, validate_navigation_graph

    nav_graph = build_navigation_graph(data, grid_size=40.0, clearance=24.0)
    nav_graph["validation"] = validate_navigation_graph(nav_graph)
    scenario = Scenario(
        project_id=payload.project_id,
        name=payload.name or f"{candidate.get('title', '智能仓储方案')}场景",
        data=data,
        navigation_graph=nav_graph,
        # 上游追溯：场景 ← 需求分析任务（P0-9/P1-43 反向链路）
        generation_job_id=job_id,
        analysis_version=int((job.analysis or {}).get("analysis_version") or 1),
    )
    db.add(scenario)
    db.flush()
    add_scenario_version(db, scenario, 1)
    project.active_scene_id = scenario.id
    job.project_id = payload.project_id
    job.selected_candidate_id = candidate_id
    job.scenario_id = scenario.id
    job.status = "applied"
    db.commit()
    db.refresh(scenario)
    return scenario_to_read(scenario, db)
