"""Unit tests for generation constraints, SCC validation, preflight gates, and directed A*."""

from __future__ import annotations

from types import SimpleNamespace

from app.services.blueprint_validator import auto_repair_blueprint, validate_blueprint
from app.services.navigation_graph import validate_navigation_graph
from app.services.simulation import _astar_route
from app.services.simulation_preflight import CheckStatus, SimulationPreflightChecker


def _base_blueprint() -> dict:
    return {
        "warehouseBoundary": {"width": 40.0, "height": 30.0},
        "zones": [{"id": "Z1", "type": "STORAGE", "x": 0, "y": 0, "width": 40, "height": 30}],
        "racks": [{"rackId": "R1", "x": 4, "y": 4, "width": 2, "depth": 8}],
        "aisles": [{"aisleId": "A1", "width": 2.4}],
        "stations": [{"stationId": "S1", "x": 20, "y": 10, "width": 2.0, "height": 1.6}],
        "chargingStations": [{"id": "C1", "x": 35, "y": 25, "width": 0.8, "height": 0.8}],
        "workcells": [
            {
                "workcellId": "WC1",
                "robotArmId": "ARM-1",
                "armType": "palletizer",
                "armBase": {"x": 23.2, "y": 10.8},
                "armFootprintRadius": 0.45,
                "waitPoint": {"x": 23.0, "y": 8.5},
                "dockPoint": {"x": 24.4, "y": 10.8},
                "conveyorPoint": {"x": 22.0, "y": 10.8},
                "exitPoint": {"x": 25.5, "y": 10.8},
                "safetyZone": {"x": 22.2, "y": 9.5, "width": 2.4, "height": 2.6},
            }
        ],
    }


def test_valid_blueprint_passes_full_constraints():
    res = validate_blueprint(_base_blueprint(), {"editor_to_meter": 1.0})
    assert res["status"] == "VALID", res


def test_entity_overlap_arm_base_and_station_detected():
    bp = _base_blueprint()
    bp["workcells"][0]["armBase"] = {"x": 21.0, "y": 10.8}  # Inside station S1 (20..22, 10..11.6)
    res = validate_blueprint(bp, {"editor_to_meter": 1.0})
    assert res["status"] == "INVALID"
    assert any(i["code"] == "ENTITY_OVERLAP" for i in res["issues"])


def test_charger_overlapping_rack_detected():
    bp = _base_blueprint()
    bp["chargingStations"][0] = {"id": "C1", "x": 4.2, "y": 5.0, "width": 0.8, "height": 0.8}
    res = validate_blueprint(bp, {"editor_to_meter": 1.0})
    assert res["status"] == "INVALID"
    assert any(i["code"] == "CHARGER_BLOCKS_LANE" for i in res["issues"])


def test_workcell_reachability_annulus_enforced():
    bp = _base_blueprint()
    bp["workcells"][0]["dockPoint"] = {"x": 30.0, "y": 10.8}  # Way beyond palletizer 0.85 * 3.2m
    res = validate_blueprint(bp, {"editor_to_meter": 1.0})
    assert res["status"] == "INVALID"
    assert any(i["code"] == "DOCK_ARM_REACHABILITY_FAILED" for i in res["issues"])

    bp2 = _base_blueprint()
    bp2["workcells"][0]["conveyorPoint"] = {"x": 23.25, "y": 10.8}  # Inside min radius 0.45m
    res2 = validate_blueprint(bp2, {"editor_to_meter": 1.0})
    assert res2["status"] == "INVALID"
    assert any(i["code"] == "DOCK_ARM_REACHABILITY_FAILED" for i in res2["issues"])


def test_workcell_safety_zone_out_of_bound():
    bp = _base_blueprint()
    bp["workcells"][0]["safetyZone"] = {"x": 39.0, "y": 29.0, "width": 3.0, "height": 3.0}
    res = validate_blueprint(bp, {"editor_to_meter": 1.0})
    assert res["status"] == "INVALID"
    assert any(i["code"] == "WORKCELL_OUT_OF_BOUND" for i in res["issues"])


def test_auto_repair_pushes_overlapping_arm_base_clear():
    bp = _base_blueprint()
    bp["workcells"][0]["armBase"] = {"x": 21.0, "y": 10.8}
    repaired, repairs = auto_repair_blueprint(bp, max_rounds=2, clearance=0.6)
    assert repairs, "Expected at least one repair action"
    assert repaired["workcells"][0]["armBase"]["x"] > 22.45
    res = validate_blueprint(repaired, {"editor_to_meter": 1.0})
    assert not any(i["code"] == "ENTITY_OVERLAP" for i in res["issues"])


def test_navigation_graph_scc_detects_one_way_dead_end():
    graph = {
        "nodes": [
            {"id": "N0", "x": 0, "y": 0},
            {"id": "N1", "x": 40, "y": 0},
            {"id": "N2", "x": 80, "y": 0},
        ],
        "edges": [
            {"id": "E0", "from": "N0", "to": "N1", "direction": "two_way"},
            {"id": "E1", "from": "N1", "to": "N2", "direction": "one_way"},
        ],
        "berths": [
            {"id": "B0", "role": "pick", "node": "N0"},
            {"id": "B1", "role": "drop", "node": "N2"},
        ],
        "lanes": [{"id": "L0", "nodes": ["N1", "N2"], "edges": ["E1"], "direction": "+x"}],
    }
    result = validate_navigation_graph(graph)
    assert result["status"] == "invalid"
    assert any(i.get("code") == "NAVIGATION_GRAPH_SCC_FAILED" for i in result["issues"])


def test_navigation_graph_scc_passes_on_closed_loop():
    graph = {
        "nodes": [
            {"id": "N0", "x": 0, "y": 0},
            {"id": "N1", "x": 40, "y": 0},
            {"id": "N2", "x": 40, "y": 40},
            {"id": "N3", "x": 0, "y": 40},
        ],
        "edges": [
            {"id": "E0", "from": "N0", "to": "N1", "direction": "one_way"},
            {"id": "E1", "from": "N1", "to": "N2", "direction": "one_way"},
            {"id": "E2", "from": "N2", "to": "N3", "direction": "one_way"},
            {"id": "E3", "from": "N3", "to": "N0", "direction": "one_way"},
            {"id": "E4", "from": "N0", "to": "N2", "direction": "two_way"},
        ],
        "berths": [
            {"id": "B0", "role": "pick", "node": "N0"},
            {"id": "B1", "role": "drop", "node": "N2"},
        ],
        "lanes": [{"id": "L0", "nodes": ["N0", "N1"], "edges": ["E0"], "direction": "+x"}],
    }
    result = validate_navigation_graph(graph)
    assert result["status"] == "valid", result
    assert result["scc_size"] == 4


class _FakeDB:
    def __init__(self, scenario=None, simulation=None):
        self._scenario = scenario
        self._simulation = simulation

    def get(self, model, obj_id):
        if model.__name__ == "Scenario":
            return self._scenario
        if model.__name__ == "SimulationRun":
            return self._simulation
        return None


def test_preflight_blocks_broken_graph_and_workcell_violations():
    bad_graph = {"nodes": [], "edges": []}
    scenario = SimpleNamespace(navigation_graph=bad_graph, data=_base_blueprint())
    checker = SimulationPreflightChecker(_FakeDB(scenario=scenario))
    nav_res = checker.check_navigation_graph("s1")
    assert nav_res.status == CheckStatus.FAIL

    # Ensure P0 gate marks report.blocked = True
    from app.services.simulation_preflight import PreflightReport

    report = PreflightReport(simulation_id="sim1", project_id="p1", scenario_id="s1")
    report.add_check(nav_res)
    assert report.blocked is True

    # Workcell overlap also triggers hard gate
    bp = _base_blueprint()
    bp["workcells"][0]["armBase"] = {"x": 21.0, "y": 10.8}
    wc_res = SimulationPreflightChecker(_FakeDB(scenario=SimpleNamespace(navigation_graph=None, data=bp))).check_workcell_constraints("s1")
    assert wc_res.status == CheckStatus.FAIL
    codes = {i["code"] for i in wc_res.details["issues"]}
    assert "ENTITY_OVERLAP" in codes
    assert "DOCK_ARM_REACHABILITY_FAILED" in codes
    report2 = PreflightReport(simulation_id="sim2", project_id="p1", scenario_id="s1")
    report2.add_check(wc_res)
    assert report2.blocked is True


def test_preflight_legacy_missing_graph_remains_warn():
    scenario = SimpleNamespace(navigation_graph=None, data={"shelves": [{}], "stations": [{}], "agvs": [{}]})
    checker = SimulationPreflightChecker(_FakeDB(scenario=scenario))
    res = checker.check_navigation_graph("s1")
    assert res.status == CheckStatus.WARN


def test_astar_obeys_one_way_edges():
    # Direct top corridor (y=40) is one_way LEFT (N2->N1->N0), so going RIGHT (x=0 -> x=80)
    # must detour down through y=80 (two_way).
    nav = {
        "width": 200,
        "height": 200,
        "grid_size": 40,
        "clearance": 10,
        "obstacles": [],
        "graph": {
            "nodes": [
                {"id": "N0", "x": 40, "y": 40},
                {"id": "N1", "x": 80, "y": 40},
                {"id": "N2", "x": 120, "y": 40},
                {"id": "N3", "x": 40, "y": 80},
                {"id": "N4", "x": 80, "y": 80},
                {"id": "N5", "x": 120, "y": 80},
            ],
            "edges": [
                # Top row strictly westward (N2 -> N1 -> N0)
                {"id": "E1", "from": "N2", "to": "N1", "direction": "one_way"},
                {"id": "E2", "from": "N1", "to": "N0", "direction": "one_way"},
                # Bottom row & vertical connectors bidirectional
                {"id": "E3", "from": "N0", "to": "N3", "direction": "two_way"},
                {"id": "E4", "from": "N3", "to": "N4", "direction": "two_way"},
                {"id": "E5", "from": "N4", "to": "N5", "direction": "two_way"},
                {"id": "E6", "from": "N5", "to": "N2", "direction": "two_way"},
            ],
        },
    }
    route = _astar_route({"x": 40, "y": 40}, {"x": 120, "y": 40}, nav, path_strategy="shortest")
    assert route
    # Must go down to y=80 rather than violating one_way along y=40
    assert any(abs(p["y"] - 80.0) < 1e-6 for p in route), f"Violated one_way lane: {route}"


def test_astar_detour_does_not_force_far_row_when_empty():
    nav = {
        "width": 800,
        "height": 600,
        "grid_size": 40,
        "clearance": 10,
        "obstacles": [],
        "graph": {},
    }
    route = _astar_route({"x": 80, "y": 80}, {"x": 360, "y": 80}, nav, lane=4, path_strategy="detour")
    assert len(route) == 2, f"Expected direct line with zero congestion/obstacles, got {route}"
    assert all(abs(p["y"] - 80.0) < 1e-6 for p in route)


def test_scene_compiler_produces_rigid_workcell_and_graph_validation():
    from app.services.scene_compiler import compile_scene_model

    bp = _base_blueprint()
    bp["workcells"][0]["armBase"] = {"x": 21.0, "y": 10.8}  # Overlaps station S1 -> auto-repaired
    model = compile_scene_model(bp, physical_units={"editor_to_meter": 1.0})
    assert model["repairs"], "Expected auto-repair log for overlapping armBase"
    wc = model["workcells"][0]
    assert "armBase" in wc and "conveyorPoint" in wc
    assert isinstance(wc["facingAngle"], float) and isinstance(wc["transferAngle"], float)
    assert model["navigationGraph"]["validation"] is not None
    assert "scc_size" in model["navigationGraph"]["validation"]
    assert "validation" in model


def test_simulation_preflight_accepts_modern_components_schema():
    data = {
        "schema_version": 2,
        "canvas": {"width": 1200, "height": 800},
        "components": [
            {"id": "S1", "type": "shelf", "properties": {"rows": 2, "cols": 4}},
            {"id": "ST1", "type": "station"},
            {"id": "A1", "type": "agv", "properties": {"agv_type": "tote_amr"}},
            {"id": "C1", "type": "charger"},
        ],
    }
    checker = SimulationPreflightChecker(_FakeDB(scenario=SimpleNamespace(navigation_graph=None, data=data)))
    conn = checker.check_scenario_connectivity("s1")
    res = checker.check_resource_adequacy("p1", "s1")
    assert conn.status == CheckStatus.PASS, conn.to_dict()
    assert conn.details == {"shelves": 1, "stations": 1, "agvs": 1}
    assert res.status == CheckStatus.PASS, res.to_dict()
    assert res.details == {"agvs": 1, "chargers": 1, "stations": 1}


def test_agv_speed_and_wall_clamping_realism():
    from app.services.simulation import BASE_AGV_SPEED, WALL_CLEARANCE, SimulationService

    assert BASE_AGV_SPEED >= 120.0
    robot = {
        "x": 100.0,
        "y": 100.0,
        "route": [{"x": 100.0, "y": 100.0}, {"x": 0.0, "y": 100.0}, {"x": 1900.0, "y": 1300.0}],
        "target_index": 1,
        "heading": 0.0,
        "distance": 0.0,
        "energy": 0.0,
        "battery": 100.0,
        "waiting_seconds": 0.0,
        "collision_radius": 14.0,
        "load_status": "empty",
        "route_lane": 0,
    }
    SimulationService._move(robot, 1.0, 1.0, [], bounds=(1800.0, 1200.0))
    assert robot["x"] >= WALL_CLEARANCE, f"AGV clipped left wall: {robot['x']}"
    assert robot["distance"] >= 60.0

    robot["target_index"] = 2
    for _ in range(30):
        SimulationService._move(robot, 1.0, 1.0, [], bounds=(1800.0, 1200.0))
    assert robot["x"] <= 1800.0 - WALL_CLEARANCE
    assert robot["y"] <= 1200.0 - WALL_CLEARANCE


def test_order_wave_pull_and_real_rack_stock_depletion():
    from app.services.simulation import SimulationService, _initial_runtime

    svc = SimulationService()
    runtime = _initial_runtime(
        robot_count=9,
        order_count=30,
        seed=42,
        enable_orders=True,
        rack_count=8,
    )
    # Every physical rack should have slots and realistic initial on-shelf stock (>= 6 totes/rack)
    rack_ids = {s["rack_id"] for s in runtime["rack_slots"].values()}
    assert len(rack_ids) >= 8
    for rid in rack_ids:
        rcount = sum(len(s["cargo_ids"]) for s in runtime["rack_slots"].values() if s["rack_id"] == rid)
        assert rcount >= 6, f"Expected rack {rid} realistically stocked (>=6), got {rcount}"
    initial_qty = sum(s["quantity"] for s in runtime["rack_slots"].values())
    initial_cargo_count = sum(len(s["cargo_ids"]) for s in runtime["rack_slots"].values())
    assert initial_qty > 0 and initial_cargo_count > 0

    # At t=0, wave-pulling should release enough orders to keep fleet busy instead of parking
    svc._release_orders(runtime)
    active_or_pending = [
        t for t in runtime["tasks"]
        if t["status"] in {"pending", "active", "quality_check", "inbound_buffer"}
    ]
    assert len(active_or_pending) >= 9, f"Expected >= 9 inflight tasks, got {len(active_or_pending)}"

    # Releasing outbound orders must bind existing rack stock instead of adding fake stock
    after_release_qty = sum(s["quantity"] for s in runtime["rack_slots"].values())
    assert after_release_qty <= initial_qty, (
        f"Outbound release inflated rack stock: {initial_qty} -> {after_release_qty}"
    )

    # Advance 40 seconds and verify multiple AGVs move and rack stock decreases after pickups
    for _ in range(40):
        svc._advance(runtime, 1.0, "balanced")
    moving_or_working = [r for r in runtime["robots"] if r["distance"] > 200.0]
    assert len(moving_or_working) >= 6, f"Only {len(moving_or_working)} AGVs moved >200 units"
    after_pick_qty = sum(s["quantity"] for s in runtime["rack_slots"].values())
    assert after_pick_qty < initial_qty, (
        f"Expected rack stock to decrease after pickups: {initial_qty} -> {after_pick_qty}"
    )
    assert all(36.0 <= r["x"] <= 1764.0 and 36.0 <= r["y"] <= 1164.0 for r in runtime["robots"])


def test_workcell_distinct_stations_and_real_dock_arm_motion():
    from app.services.simulation import SimulationService

    svc = SimulationService()
    scenario_data = {
        "canvas": {"width": 1800, "height": 1200},
        "components": [
            {"id": "shelf-1", "type": "shelf", "x": 300, "y": 200, "width": 180, "height": 48},
            {"id": "shelf-2", "type": "shelf", "x": 300, "y": 320, "width": 180, "height": 48},
            {"id": "pack-1", "type": "station", "x": 1100, "y": 580, "width": 80, "height": 80, "properties": {"station_type": "pack"}},
            {"id": "pack-2", "type": "station", "x": 1280, "y": 580, "width": 80, "height": 80, "properties": {"station_type": "pack"}},
            {"id": "pack-3", "type": "station", "x": 1460, "y": 580, "width": 80, "height": 80, "properties": {"station_type": "pack"}},
            {"id": "arm-1", "type": "arm", "x": 1110, "y": 520, "width": 40, "height": 40, "properties": {"station_id": "pack"}},
            {"id": "arm-2", "type": "arm", "x": 1190, "y": 520, "width": 40, "height": 40, "properties": {"station_id": "pack"}},
            {"id": "arm-3", "type": "arm", "x": 1470, "y": 520, "width": 40, "height": 40, "properties": {"station_id": "pack"}},
            {"id": "conv-1", "type": "conveyor", "x": 1100, "y": 460, "width": 200, "height": 32},
            {"id": "agv-1", "type": "agv", "x": 200, "y": 500, "width": 32, "height": 32},
            {"id": "agv-2", "type": "agv", "x": 260, "y": 500, "width": 32, "height": 32},
        ],
    }
    payload = SimpleNamespace(
        project_id="p1",
        scenario_id="s1",
        robot_count=None,
        order_count=10,
        random_seed=7,
    )
    run = svc.create(payload, scenario_data=scenario_data)
    rt = run.config["runtime_snapshot"]
    bound_stations = [wc["station_id"] for wc in rt["workcells"]["workcells"].values()]
    assert len(set(bound_stations)) == 3, f"Expected 3 distinct arm stations, got {bound_stations}"

    # Verify AGV cannot prematurely lock for unload 500+ units away from dock
    wc = next(iter(rt["workcells"]["workcells"].values()))
    arm = rt["workcells"]["arms"][wc["robot_arm_id"]]
    robot = rt["robots"][0]
    task = rt["tasks"][0]
    task["kind"] = "outbound"
    task["workcell_id"] = wc["id"]
    robot.update(
        x=600.0, y=620.0, state="to_dock", task_id=task["id"],
        workcell_id=wc["id"], load_status="loaded",
        cargo={"id": "C1", "sku": "SKU-1", "quantity": 1}, route=[], target_index=0,
    )
    wc.update(dock_state="RESERVED", dock_reserved_by=robot["id"], status="IDLE")
    svc._advance(rt, 1.0, "balanced")
    assert robot["state"] == "to_dock", f"AGV locked prematurely at x={robot['x']}"
    assert robot["x"] > 650.0, f"Expected AGV to travel toward dock, stayed at {robot['x']}"

    # Advance until AGV docks and arm actually leaves IDLE/HOME
    arm_states_seen = set()
    for _ in range(25):
        svc._advance(rt, 1.0, "balanced")
        arm_states_seen.add(arm["state"])
    assert arm_states_seen - {"IDLE", "WAITING_AGV"}, f"Arm never animated! Seen: {arm_states_seen}"


def test_golden_symmetric_template_dual_end_arms_and_orthogonal_graph():
    from app.services.golden_templates import build_symmetric_warehouse_template
    from app.services.simulation import SimulationService

    tpl = build_symmetric_warehouse_template(
        rack_rows=2, rack_cols=6, inbound_arms=2, outbound_arms=2, agv_count=9, charger_count=2
    )
    summary = tpl["summary"]
    assert summary["racks"] == 12
    assert summary["inbound_arms"] == 2
    assert summary["outbound_arms"] == 2
    assert summary["conveyors"] == 2
    assert summary["orthogonal_only"] is True, "Navigation graph must have zero diagonal edges!"
    assert tpl["navigation_graph"]["nodes"] and tpl["navigation_graph"]["edges"]

    # Verify zero-gap conveyor alignment on both ends
    comps = {c["id"]: c for c in tpl["data"]["components"]}
    recv = comps["sym-receiving"]
    in_conv = comps["sym-inbound-conveyor"]
    sort_hub = comps["sym-sort-hub"]
    out_conv = comps["sym-outbound-conveyor"]
    ship = comps["sym-shipping"]
    assert in_conv["x"] <= recv["x"] + recv["width"]
    assert in_conv["x"] + in_conv["width"] >= sort_hub["x"]
    assert out_conv["x"] <= sort_hub["x"] + sort_hub["width"]
    assert out_conv["x"] + out_conv["width"] >= ship["x"]

    # Verify adjacent arm spacing prevents overlapping safety rings (>= 190px center-to-center)
    in_arm_1, in_arm_2 = comps["sym-inbound-arm-1"], comps["sym-inbound-arm-2"]
    out_arm_1, out_arm_2 = comps["sym-outbound-arm-1"], comps["sym-outbound-arm-2"]
    assert abs((in_arm_2["x"] + 35) - (in_arm_1["x"] + 35)) >= 190
    assert abs((out_arm_2["x"] + 35) - (out_arm_1["x"] + 35)) >= 190

    # Verify simulation binds BOTH inbound (LOAD_AGV) and outbound (UNLOAD_AGV) arms cleanly
    svc = SimulationService()
    run = svc.create(
        SimpleNamespace(project_id="p1", scenario_id="sym1", robot_count=None, order_count=30, random_seed=42),
        scenario_data=tpl["data"],
        navigation_graph=tpl["navigation_graph"],
    )
    rt = run.config["runtime_snapshot"]
    wcs = rt["workcells"]["workcells"]
    in_wcs = [wc for wc in wcs.values() if wc.get("work_mode") == "LOAD_AGV"]
    out_wcs = [wc for wc in wcs.values() if wc.get("work_mode") == "UNLOAD_AGV"]
    assert len(in_wcs) == 2 and len(out_wcs) == 2
    assert all("inbound" in wc["conveyor_id"] for wc in in_wcs)
    assert all("outbound" in wc["conveyor_id"] for wc in out_wcs)

    # Verify inbound and outbound task routing selects matching arm mode
    in_wc = svc._select_workcell(rt, rt["robots"][0], {"kind": "inbound"})
    out_wc = svc._select_workcell(rt, rt["robots"][0], {"kind": "outbound"})
    assert in_wc is not None and in_wc["work_mode"] == "LOAD_AGV"
    assert out_wc is not None and out_wc["work_mode"] == "UNLOAD_AGV"

    # Run 60 ticks and confirm ALL racks stay in bounds and BOTH ends process cargo
    arm_seen = {aid: set() for aid in rt["workcells"]["arms"]}
    for _ in range(60):
        svc._advance(rt, 1.0, "balanced")
        for aid, av in rt["workcells"]["arms"].items():
            arm_seen[aid].add(av["state"])
    active_out = any(arm_seen[wc["robot_arm_id"]] - {"IDLE", "WAITING_AGV"} for wc in out_wcs)
    active_in = any(arm_seen[wc["robot_arm_id"]] - {"IDLE", "WAITING_AGV"} for wc in in_wcs)
    assert active_out, f"Outbound arms never moved! {arm_seen}"
    assert active_in, f"Inbound arms never moved! {arm_seen}"


def test_all_three_golden_templates_and_requirement_selector():
    from app.schemas import ScenarioData
    from app.services.golden_templates import (
        build_candidate_from_golden_template,
        list_golden_templates,
        select_template_and_params,
    )
    from app.services.simulation import SimulationService

    templates = list_golden_templates()
    assert {t["template_id"] for t in templates} == {
        "symmetric_dual_end_v1",
        "pallet_highbay_v1",
        "compact_cold_3c_v1",
    }

    # Requirement selector routes industries & strategies cleanly
    tid_cold, p_cold = select_template_and_params(
        {"industry": "冷链医药", "daily_orders": 2000}, strategy="throughput"
    )
    assert tid_cold == "compact_cold_3c_v1"
    assert p_cold["agv_speed_factor"] > 1.15
    assert p_cold["inbound_arms"] == 2 and p_cold["outbound_arms"] == 2

    tid_pallet, p_pallet = select_template_and_params(
        {"industry": "重型制造托盘仓", "daily_orders": 9000}, strategy="balanced"
    )
    assert tid_pallet == "pallet_highbay_v1"
    assert p_pallet["rack_rows"] == 3
    assert p_pallet["agv_count"] >= 12

    tid_std, p_std = select_template_and_params(
        {"industry": "电商综合", "daily_orders": 3000}, strategy="energy_saver"
    )
    assert tid_std == "symmetric_dual_end_v1"
    assert p_std["agv_speed_factor"] < 1.0

    # Every template candidate strictly satisfies ScenarioData (schema_version="1.0", extra="forbid")
    # and passes speed/inbound_ratio into SimulationService runtime["rules"]
    svc = SimulationService()
    for profile in (
        {"industry": "电商综合"},
        {"industry": "重型托盘制造"},
        {"industry": "冷链3C医药"},
    ):
        built = build_candidate_from_golden_template(profile, strategy="throughput")
        validated = ScenarioData.model_validate(built["data"])
        assert validated.schema_version == "1.0"
        assert built["summary"]["orthogonal_only"] is True
        run = svc.create(
            SimpleNamespace(project_id="p1", scenario_id="s1", robot_count=None, order_count=20, random_seed=11),
            scenario_data=validated.model_dump(),
            navigation_graph=built["navigation_graph"],
        )
        rules = run.config["runtime_snapshot"]["rules"]
        assert rules["agv_speed_factor"] == built["params"]["agv_speed_factor"]
        assert rules["inbound_ratio"] == built["params"]["inbound_ratio"]


def test_leaving_recovery_parking_spacing_and_prompt_param_extraction():
    from app.services.golden_templates import extract_prompt_overrides, select_template_and_params
    from app.services.simulation import SimulationService, _initial_runtime

    # 1. Explicit user prompt numbers must drive golden template selection & parameters
    text = "需要建一个冷链医药仓，配置12台AGV、3排货架、速度1.3倍、入库占比55%、3个充电桩、4台机械臂"
    ov = extract_prompt_overrides(text)
    assert ov["agv_count"] == 12
    assert ov["rack_rows"] == 3
    assert abs(ov["agv_speed_factor"] - 1.3) < 1e-6
    assert abs(ov["inbound_ratio"] - 0.55) < 1e-6
    assert ov["charger_count"] == 3
    assert ov["inbound_arms"] == 2 and ov["outbound_arms"] == 2

    tid, params = select_template_and_params({"requirement": text}, strategy="balanced")
    assert tid == "compact_cold_3c_v1"
    assert params["agv_count"] == 12
    assert params["rack_rows"] == 3
    assert abs(params["agv_speed_factor"] - 1.3) < 1e-6
    assert abs(params["inbound_ratio"] - 0.55) < 1e-6

    # 2. Parking slots must be well-spaced inside wall bounds (never 14px apart overlapping)
    rt = _initial_runtime(robot_count=9, order_count=10, seed=5, enable_orders=True)
    slots = list(rt["parking_slots"].values())
    assert len(slots) == 9
    for i in range(len(slots)):
        assert 50.0 <= slots[i]["x"] <= 1750.0 and 50.0 <= slots[i]["y"] <= 1150.0
        for j in range(i + 1, len(slots)):
            dist = ((slots[i]["x"] - slots[j]["x"]) ** 2 + (slots[i]["y"] - slots[j]["y"]) ** 2) ** 0.5
            assert dist >= 80.0, f"Parking slots too close: {dist:.1f}px"

    # 3. AGVs in `leaving` state must recover automatically into `returning`/`idle` (never freeze!)
    svc = SimulationService()
    agv = rt["robots"][0]
    agv.update(state="leaving", task_id=None, workcell_id="P01", x=1200.0, y=620.0, speed=0.0)
    svc._advance(rt, 1.0, "balanced")
    assert agv["state"] in {"returning", "idle", "to_pickup"}, f"AGV stayed frozen in {agv['state']}"
    assert agv["workcell_id"] is None


def test_sim_events_have_zero_mojibake_and_stay_compact():
    from app.services.golden_templates import build_symmetric_warehouse_template
    from app.services.simulation import SimulationService

    tpl = build_symmetric_warehouse_template()
    svc = SimulationService()
    run = svc.create(
        SimpleNamespace(project_id="p1", scenario_id="sym", robot_count=None, order_count=20, random_seed=9),
        scenario_data=tpl["data"],
        navigation_graph=tpl["navigation_graph"],
    )
    rt = run.config["runtime_snapshot"]
    for _ in range(90):
        svc._advance(rt, 1.0, "balanced")

    garb = ("闂", "閳", "闁", "婵", "濠", "鐎", "缂", "娴", "閸", "閻")
    events = rt.get("sim_events", [])
    assert len(events) > 10
    for ev in events:
        msg = str(ev.get("message", ""))
        assert len(msg) <= 240, f"Event message bloated ({len(msg)} chars): {msg[:80]}"
        assert not any(c in msg for c in garb), f"Mojibake in event message: {msg[:80]}"
        assert "AGV--" not in msg, f"Double-dash AGV id slice in event: {msg}"



