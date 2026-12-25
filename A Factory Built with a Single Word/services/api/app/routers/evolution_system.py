"""Evolution 路由：实验 CRUD / 诊断 / 目标 / 搜索 / 候选 / Pareto / 推荐 / 应用 / AI。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.domain import get_current_user, record_audit, require_project_access
from app.models import EvolutionCandidate, EvolutionExperiment, User
from app.services.ai_advisor import get_ai_advisor
from app.services.evolution_manager import EvolutionManager
from app.shared import PREFIX

router = APIRouter()


def _manager(db: Session) -> EvolutionManager:
    return EvolutionManager(db)


def _get_exp(db: Session, experiment_id: str, project_id: str | None = None) -> EvolutionExperiment:
    exp = db.get(EvolutionExperiment, experiment_id)
    if exp is None:
        raise HTTPException(status_code=404, detail="进化实验不存在")
    if project_id and exp.project_id != project_id:
        raise HTTPException(status_code=403, detail="实验不属于该项目")
    return exp


@router.post(f"{PREFIX}/projects/{{project_id}}/evolutions", status_code=201, tags=["evolution"])
def create_evolution_experiment(
    project_id: str,
    payload: dict[str, Any],
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    require_project_access(project_id, user, db, write=True)
    baseline_run_id = str(payload.get("baseline_run_id", ""))
    if not baseline_run_id:
        raise HTTPException(status_code=400, detail="baseline_run_id 必填")
    exp = _manager(db).create_experiment(
        project_id, baseline_run_id,
        scenario_id=str(payload.get("scenario_id", "")),
        mode=str(payload.get("mode", "FAST")),
        optimizer=str(payload.get("optimizer", "NSGA2")),
        intent_text=str(payload.get("intent_text", "")),
        seeds=int(payload.get("seeds", 1) or 1),
    )
    # 自动快照 + 诊断 + 聚焦真实生效变量 + 默认目标/约束 + 自动生成 AI/规则基线诊断摘要
    manager = _manager(db)
    snapshot = manager.create_snapshot(exp, "baseline")
    findings = manager.diagnose(exp)
    from app.services.evolution_optim import select_effective_variables

    explicit_vars = payload.get("variables") or list(payload.get("fixed_variables", {}).keys()) or None
    effective_vars = select_effective_variables(findings, explicit_vars)
    manager.set_objectives(exp, str(payload.get("objective_preset", "BALANCED")), payload.get("objectives"))
    manager.set_constraints(exp, payload.get("constraints"))
    manager.set_variables(exp, effective_vars, payload.get("fixed_variables"))
    try:
        advisor = get_ai_advisor()
        metrics = snapshot.get("metrics", {})
        scene_summary = {"scenario_id": exp.scenario_id, "baseline_run": exp.baseline_run_id, "focused_variables": effective_vars}
        analysis = advisor.analyze_baseline(metrics, findings, scene_summary, {})
        exp.ai_summary = str(analysis.get("summary") or "")
        manager.record_ai(exp, "diagnose", str(analysis.get("provider", "rule")), {"findings": findings, "focused_variables": effective_vars}, analysis)
        db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()
    record_audit(db, user, "evolution.create", "evolution", exp.id, {"mode": exp.mode, "variables": effective_vars})
    return _serialize_exp(db, exp)


@router.get(f"{PREFIX}/projects/{{project_id}}/evolutions", tags=["evolution"])
def list_evolutions(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    require_project_access(project_id, user, db)
    return _manager(db).history(project_id)


@router.get(f"{PREFIX}/evolution-experiments/{{experiment_id}}", tags=["evolution"])
def get_evolution(experiment_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    require_project_access(_get_exp(db, experiment_id).project_id, user, db)
    return _serialize_exp(db, _get_exp(db, experiment_id))


@router.post(f"{PREFIX}/evolutions/{{experiment_id}}/snapshot", tags=["evolution"])
def create_evolution_snapshot(experiment_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    exp = _get_exp(db, experiment_id)
    require_project_access(exp.project_id, user, db)
    return _manager(db).create_snapshot(exp, "provisional")


@router.post(f"{PREFIX}/evolutions/{{experiment_id}}/diagnose", tags=["evolution"])
def diagnose_experiment(experiment_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    exp = _get_exp(db, experiment_id)
    require_project_access(exp.project_id, user, db)
    findings = _manager(db).diagnose(exp)
    return {"findings": findings}


@router.post(f"{PREFIX}/evolutions/{{experiment_id}}/objectives", tags=["evolution"])
def set_objectives(experiment_id: str, payload: dict[str, Any], user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    exp = _get_exp(db, experiment_id)
    require_project_access(exp.project_id, user, db)
    manager = _manager(db)
    manager.set_objectives(exp, str(payload.get("preset", "BALANCED")), payload.get("objectives"))
    manager.set_constraints(exp, payload.get("constraints"))
    manager.set_variables(exp, payload.get("variables"), payload.get("fixed_variables"))
    return {"objectives": exp.objectives, "constraints": exp.constraints, "variables": exp.variables}


@router.post(f"{PREFIX}/evolutions/{{experiment_id}}/start", tags=["evolution"])
def start_evolution(experiment_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    exp = _get_exp(db, experiment_id)
    require_project_access(exp.project_id, user, db)
    if exp.status not in {"DRAFT", "READY", "PAUSED"}:
        raise HTTPException(status_code=409, detail=f"实验状态 {exp.status} 不允许开始搜索")
    # 后台线程执行（Headless Simulation 不阻塞请求；前端轮询 GET 获取进度）
    import threading

    def _worker(exp_id: str) -> None:
        from app.database import SessionLocal as _SL

        worker_db = _SL()
        try:
            worker_exp = worker_db.get(EvolutionExperiment, exp_id)
            if worker_exp is None:
                return
            EvolutionManager(worker_db).run_search(worker_exp)
        except Exception as exc:  # noqa: BLE001  # 后台失败记录到实验
            try:
                worker_db.rollback()
                worker_exp = worker_db.get(EvolutionExperiment, exp_id)
                if worker_exp:
                    worker_exp.status = "FAILED"
                    worker_exp.ai_summary = f"[worker] {type(exc).__name__}: {str(exc)[:400]}"
                    worker_db.commit()
            except Exception:  # noqa: BLE001
                worker_db.rollback()
        finally:
            worker_db.close()

    thread = threading.Thread(target=_worker, args=(exp.id,), daemon=True)
    thread.start()
    return _serialize_exp(db, exp)


@router.post(f"{PREFIX}/evolutions/{{experiment_id}}/pause", tags=["evolution"])
def pause_evolution(experiment_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    exp = _get_exp(db, experiment_id)
    require_project_access(exp.project_id, user, db)
    if exp.status == "RUNNING":
        exp.status = "PAUSED"
        db.commit()
    return {"status": exp.status}


@router.post(f"{PREFIX}/evolutions/{{experiment_id}}/resume", tags=["evolution"])
def resume_evolution(experiment_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    exp = _get_exp(db, experiment_id)
    require_project_access(exp.project_id, user, db)
    if exp.status == "PAUSED":
        _manager(db).run_search(exp)
    return _serialize_exp(db, exp)


@router.post(f"{PREFIX}/evolutions/{{experiment_id}}/cancel", tags=["evolution"])
def cancel_evolution(experiment_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    exp = _get_exp(db, experiment_id)
    require_project_access(exp.project_id, user, db)
    exp.status = "CANCELLED"
    db.commit()
    return {"status": exp.status}


@router.get(f"{PREFIX}/evolutions/{{experiment_id}}/candidates", tags=["evolution"])
def list_candidates(experiment_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    exp = _get_exp(db, experiment_id)
    require_project_access(exp.project_id, user, db)
    rows = (
        db.query(EvolutionCandidate)
        .filter(EvolutionCandidate.experiment_id == experiment_id)
        .order_by(EvolutionCandidate.generation.asc(), EvolutionCandidate.created_at.asc())
        .all()
    )
    return [
        {
            "id": c.id,
            "generation": c.generation,
            "parameters": c.parameters,
            "status": c.status,
            "metrics": c.metrics,
            "fitness": c.fitness,
            "constraint_violations": c.constraint_violations,
            "pareto_rank": c.pareto_rank,
            "crowding_distance": c.crowding_distance,
            "reason": c.reason,
        }
        for c in rows
    ]


@router.get(f"{PREFIX}/evolutions/{{experiment_id}}/pareto", tags=["evolution"])
def get_pareto(experiment_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    exp = _get_exp(db, experiment_id)
    require_project_access(exp.project_id, user, db)
    rows = (
        db.query(EvolutionCandidate)
        .filter(EvolutionCandidate.experiment_id == experiment_id, EvolutionCandidate.status == "VALID")
        .all()
    )
    return {
        "front": [
            {
                "id": c.id,
                "pareto_rank": c.pareto_rank,
                "item_throughput_per_hour": c.metrics.get("item_throughput_per_hour", 0),
                "average_duration": c.metrics.get("average_duration", 0),
                "energy": c.metrics.get("energy", 0),
                "congestion_count": c.metrics.get("congestion_count", 0),
            }
            for c in rows
        ],
        "objectives": exp.objectives,
    }


@router.post(f"{PREFIX}/evolutions/{{experiment_id}}/recommend", tags=["evolution"])
def recommend(experiment_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    exp = _get_exp(db, experiment_id)
    require_project_access(exp.project_id, user, db)
    return _manager(db).recommend(exp)


@router.post(f"{PREFIX}/evolutions/{{experiment_id}}/apply/{{candidate_id}}", tags=["evolution"])
def apply_candidate(
    experiment_id: str, candidate_id: str, payload: dict[str, Any] | None = None,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> dict[str, Any]:
    exp = _get_exp(db, experiment_id)
    require_project_access(exp.project_id, user, db)
    body = payload or {}
    version = _manager(db).apply_candidate(exp, candidate_id, str(body.get("name", "进化方案")))
    record_audit(db, user, "evolution.apply", "evolution", exp.id, {"candidate": candidate_id, "version": version.id})
    return {
        "strategy_version": {
            "id": version.id, "project_id": version.project_id, "name": version.name,
            "version": version.version, "parent_version_id": version.parent_version_id,
            "parameters": version.parameters, "status": version.status,
            "metrics": version.metrics,
        }
    }


@router.post(f"{PREFIX}/projects/{{project_id}}/strategies/{{version_id}}/activate", tags=["evolution"])
def activate_strategy(project_id: str, version_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    require_project_access(project_id, user, db)
    version = _manager(db).activate_strategy(version_id)
    record_audit(db, user, "evolution.activate", "evolution", version.id, {"version": version.version})
    return {"id": version.id, "status": version.status, "version": version.version}


@router.get(f"{PREFIX}/projects/{{project_id}}/strategies", tags=["evolution"])
def list_strategies(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    require_project_access(project_id, user, db)
    from app.models import StrategyVersion

    rows = (
        db.query(StrategyVersion)
        .filter(StrategyVersion.project_id == project_id)
        .order_by(StrategyVersion.version.desc())
        .all()
    )
    return [
        {
            "id": v.id, "name": v.name, "version": v.version,
            "parent_version_id": v.parent_version_id, "source_evolution_id": v.source_evolution_id,
            "parameters": v.parameters, "status": v.status,
            "metrics": v.metrics, "activated_at": v.activated_at.isoformat() if v.activated_at else None,
            "created_at": v.created_at.isoformat() if v.created_at else None,
        }
        for v in rows
    ]


@router.post(f"{PREFIX}/projects/{{project_id}}/strategies/{{version_id}}/rollback", tags=["evolution"])
def rollback_strategy(project_id: str, version_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    require_project_access(project_id, user, db)
    version = _manager(db).rollback(project_id, version_id)
    record_audit(db, user, "evolution.rollback", "evolution", version.id, {"version": version.version})
    return {"id": version.id, "status": version.status, "version": version.version}


# ============ AI API ============

@router.post(f"{PREFIX}/evolutions/{{experiment_id}}/ai/parse-intent", tags=["evolution"])
def ai_parse_intent(experiment_id: str, payload: dict[str, Any], user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    exp = _get_exp(db, experiment_id)
    require_project_access(exp.project_id, user, db)
    text = str(payload.get("text", ""))
    advisor = get_ai_advisor()
    result = advisor.parse_intent(text)
    _manager(db).record_ai(exp, "intent", result.get("provider", "rule"), {"text": text}, result)
    if result.get("objectives"):
        exp.objectives = result["objectives"]
    if result.get("constraints"):
        exp.constraints = result["constraints"]
    if result.get("fixed_variables"):
        exp.fixed_variables = result["fixed_variables"]
    db.commit()
    return result


@router.post(f"{PREFIX}/evolutions/{{experiment_id}}/ai/diagnose", tags=["evolution"])
def ai_diagnose(experiment_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    exp = _get_exp(db, experiment_id)
    require_project_access(exp.project_id, user, db)
    manager = _manager(db)
    findings = manager.diagnose(exp)
    metrics = exp.baseline_snapshot.get("metrics", {})
    scene_summary = {"scenario_id": exp.scenario_id, "baseline_run": exp.baseline_run_id}
    advisor = get_ai_advisor()
    result = advisor.analyze_baseline(metrics, findings, scene_summary, {})
    manager.record_ai(exp, "diagnose", result.get("provider", "rule"), {"findings": findings}, result)
    exp.ai_summary = result.get("summary", "")
    db.commit()
    return {"findings": findings, "analysis": result}


@router.post(f"{PREFIX}/evolutions/{{experiment_id}}/ai/explain/{{candidate_id}}", tags=["evolution"])
def ai_explain_candidate(experiment_id: str, candidate_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    exp = _get_exp(db, experiment_id)
    require_project_access(exp.project_id, user, db)
    cand = db.get(EvolutionCandidate, candidate_id)
    if cand is None or cand.experiment_id != experiment_id:
        raise HTTPException(status_code=404, detail="候选不存在")
    baseline = exp.baseline_snapshot.get("metrics", {})
    advisor = get_ai_advisor()
    result = advisor.explain_candidate(
        {"parameters": cand.parameters, "metrics": cand.metrics, "fitness": cand.fitness},
        baseline,
        exp.objectives,
    )
    _manager(db).record_ai(exp, "explain", result.get("provider", "rule"),
                           {"candidate_id": candidate_id}, result)
    return result


def _serialize_exp(db: Session, exp: EvolutionExperiment) -> dict[str, Any]:
    candidate_count = (
        db.query(EvolutionCandidate).filter(EvolutionCandidate.experiment_id == exp.id).count()
    )
    valid_count = (
        db.query(EvolutionCandidate)
        .filter(EvolutionCandidate.experiment_id == exp.id, EvolutionCandidate.status == "VALID")
        .count()
    )
    selected = (
        db.query(EvolutionCandidate)
        .filter(EvolutionCandidate.experiment_id == exp.id, EvolutionCandidate.status == "SELECTED")
        .first()
    )
    return {
        "id": exp.id,
        "project_id": exp.project_id,
        "scenario_id": exp.scenario_id,
        "baseline_run_id": exp.baseline_run_id,
        "baseline_strategy_id": exp.baseline_strategy_id,
        "status": exp.status,
        "optimizer": exp.optimizer,
        "mode": exp.mode,
        "population_size": exp.population_size,
        "generations": exp.generations,
        "current_generation": exp.current_generation,
        "seeds": exp.seeds,
        "objectives": exp.objectives,
        "constraints": exp.constraints,
        "variables": exp.variables,
        "fixed_variables": exp.fixed_variables,
        "intent_text": exp.intent_text,
        "diagnosis": exp.diagnosis,
        "baseline_snapshot": exp.baseline_snapshot,
        "ai_summary": exp.ai_summary,
        "candidate_count": candidate_count,
        "valid_count": valid_count,
        "selected_candidate": {
            "id": selected.id, "parameters": selected.parameters, "metrics": selected.metrics
        } if selected else None,
        "created_at": exp.created_at.isoformat() if exp.created_at else None,
        "started_at": exp.started_at.isoformat() if exp.started_at else None,
        "completed_at": exp.completed_at.isoformat() if exp.completed_at else None,
    }
