/**
 * 鍚庣 FastAPI 鍘熷鍝嶅簲 DTO
 *
 * 涓ユ牸瀵瑰簲 services/api/app/main.py 鐨?Pydantic models銆?
 * 2026-07-15 涓?main.py 绗笁鍛ㄥ満鏅绾﹂€愬瓧娈靛榻愩€?
 */

import type { SceneComponent } from '@ican/contracts';

// ===== Project =====
export interface ProjectRead {
  id: string;
  name: string;
  requirement: string;
  status: string;          // 'draft' | 'active'
  created_at: string;
}

export interface ProjectCreate {
  name: string;
  requirement?: string;
}

// ===== Template =====
export interface TemplateRead {
  id: string;
  category: string;
  title: string;
  description: string;
  cover: string;
  industry: string;
  difficulty: string;
  downloads: number;
  views: number;
  updatedAt: string;       // serialization_alias
}

export interface ScenarioData {
  components: SceneComponent[];
  canvas: { width: number; height: number; scale: number };
  schema_version: string;
}

export interface TemplateDetailRead extends TemplateRead {
  data: ScenarioData;
}

export interface TemplateApplyCreate {
  project_id: string;
  name?: string;
}

// ===== Scenario =====
export interface ScenarioRead {
  id: string;
  project_id: string;
  name: string;
  data: ScenarioData;
  version: number;
  updated_at: string;
}

export interface ScenarioCreate {
  project_id: string;
  name: string;
  data?: ScenarioData;
}

export interface ScenarioUpdate {
  name?: string;
  data: ScenarioData;
  expected_version?: number;
}

export interface ScenarioValidationIssue {
  code: string;
  message: string;
  component_ids: string[];
  field?: string;
}

export interface ScenarioValidationRead {
  valid: boolean;
  errors: ScenarioValidationIssue[];
  warnings: ScenarioValidationIssue[];
}

export interface ScenarioAutoLayoutRead {
  data: ScenarioData;
  validation: ScenarioValidationRead;
}

export interface ScenarioVersionRead {
  id: string;
  scenario_id: string;
  version: number;
  name: string;
  data: ScenarioData;
  created_at: string;
}
// ===== Simulation =====
export interface SimulationRobotRead {
  id: string;
  name: string;
  state: string;
  battery: number;
  position: { x: number; y: number };
  path: Array<{ x: number; y: number }>;
  path_index: number;
  current_task_id?: string | null;
  completed_tasks: number;
  wait_ticks: number;
}

export interface SimulationTaskRead {
  id: string;
  status: 'pending' | 'running' | 'completed';
  priority: 'high' | 'normal' | 'low';
  pickup: { x: number; y: number };
  dropoff: { x: number; y: number };
  assigned_robot_id?: string | null;
  progress: number;
}

export interface SimulationEventRead {
  id: string;
  type: string;
  level: 'info' | 'warn' | 'error' | 'success';
  time: string;
  message: string;
  source: string;
  data: Record<string, unknown>;
}

export interface SimulationRead {
  id: string;
  project_id: string;
  scenario_id: string;
  // 鍚庣 schema 涓?status 涓鸿嚜鐢卞瓧绗︿覆锛坰tr锛夛紝姝ゅ浠?string 鎺ユ敹锛?
  // 鐢?simulationReadToRun 褰掍竴涓哄墠绔?RunStatus 鑱斿悎绫诲瀷銆?
  status: string;
  config: {
    robot_count: number;
    order_count: number;
    random_seed: number;
    engine_version?: string;
    // 鍚庣 run.config 瀹為檯瀛樺偍鐨勫瓧娈碉紙瑙?services/api 浠跨湡鎸佷箙鍖栵級
    scenario_snapshot?: unknown;
    scenario_version?: number;
    scenario_hash?: string;
    scene_robot_count?: number;
    fallback?: boolean;
  };
  metrics: Record<string, number>;
  events: SimulationEventRead[];
  robots: SimulationRobotRead[];
  tasks: SimulationTaskRead[];
  sim_time: number;
  created_at: string;
}

export interface SimulationTickMessage {
  type: 'simulation_tick';
  run_id: string;
  time: number;
  robots: SimulationRobotRead[];
  tasks: SimulationTaskRead[];
  events: SimulationEventRead[];
  metrics: Record<string, number>;
  generated_at?: string;
}

/**
 * 鍚庣 WebSocket 瀹炴椂甯х殑鐪熷疄褰㈢姸锛堜笌 SimulationTickMessage 涓嶅悓锛夈€?
 *
 * 鍏抽敭绾﹀畾锛?
 * - `tasks` 鏄?*鑱氬悎瀵硅薄** `{ total, completed }`锛屼笉鏄暟缁?鈥斺€?涓嶈瀵瑰叾璋冪敤
 *   鏁扮粍鏂规硶锛堣繖姝ｆ槸姝ゅ墠 RuntimeSubView 宕╂簝鐨勬牴鍥狅級銆?
 * - 閫愭潯浠诲姟鏄庣粏鍦?`task_items` 鏁扮粍涓€?
 * - 涓嬪垪 `Simulation*TickRead` 涓哄疄鏃跺抚閫愬厓绱犲舰鐘讹紝鍙栦唬姝ゅ墠鐨?`any[]`锛?
 *   涓?REST DTO锛圫imulation*Read锛夊瓧娈典笉鍚岋紝鐢卞悇鑷殑娑堣垂缁勪欢璐熻矗鏄犲皠銆?
 */
export interface SimulationRobotTickRead {
  id: string;
  name?: string;
  battery: number;
  state: string;
  x?: number;
  y?: number;
  route?: Array<{ x: number; y: number }>;
  load_status?: 'empty' | 'loaded';
  task_id?: string | null;
  cargo_id?: string | null;
  cargo_ids?: string[];
  workcell_id?: string | null;
  station_id?: string | null;
  dock_state?: string | null;
  target_x?: number;
  target_y?: number;
  route_version?: number;
  completed_tasks?: number;
  wait_ticks?: number;
  lane?: number;
  path_strategy?: string;
  station_wait_seconds?: number;
  station_queue_wait_seconds?: number;
  waiting_seconds?: number;
  blocked_streak?: number;
  stuck_seconds?: number;
  heading?: number;
  distance?: number;
  speed?: number;
  is_blocked?: boolean;
  remaining_seconds?: number;
  type?: 'tote_amr' | 'pallet_amr';
}

export interface SimulationTaskTickRead {
  id: string;
  kind?: string;
  status: string;
  assigned_robot?: string | null;
  source?: string;
  destination?: string;
  priority?: number;
  waiting_seconds?: number;
  heading?: number;
  distance?: number;
  speed?: number;
  is_blocked?: boolean;
  remaining_seconds?: number;
  type?: 'tote_amr' | 'pallet_amr';
  created_at?: number;
  started_at?: number;
  completed_at?: number;
}

export interface SimulationCargoTickRead {
  id: string;
  sku?: string;
  type?: string;
  quantity?: number;
  weight?: number;
  status?: string;
  location_id?: string;
  order_id?: string;
  /** Runtime DTO field. */
  holder_type?: string;
  holder_id?: string;
  task_id?: string;
  station_id?: string;
  workcell_id?: string;
}

export interface ArmStateRead {
  id: string;
  station_id: string;
  state: 'idle' | 'working' | 'error';
  /** 鍔ㄧ敾鐩镐綅锛欻OME / PRE_PICK / PICK / LIFT / TRANSFER / PLACE / RETRACT */
  phase?: string;
  current_agv?: string | null;
  current_cargo?: string | null;
  current_task_id?: string | null;
  current_action_id?: string | null;
  current_action_type?: string | null;
  phase_started_at?: number;
  phase_duration?: number;
  progress?: number;
  task_count?: number;
  success_count?: number;
  success_rate?: number;
  utilization?: number;
  load_count?: number;
  unload_count?: number;
}

export interface SimulationEventTickRead {
  id?: string;
  type: string;
  description?: string;
  severity?: 'info' | 'warn' | 'error' | 'success';
  [key: string]: unknown;
}

export interface SimulationTickRead {
  type: 'simulation_tick';
  run_id: string;
  project_id?: string;
  /** Monotonic server tick metadata. */
  sequence?: number;
  attempt_id?: string;
  scenario_version?: number;
  time: number;
  robots: SimulationRobotTickRead[];
  tasks: { total: number; completed: number; running?: number; pending?: number };
  task_items: SimulationTaskTickRead[];
  cargos: SimulationCargoTickRead[];
  stations: Record<string, unknown>;
  events: SimulationEventTickRead[];
  metrics: Record<string, number>;
  generated_at?: string;
  server_time?: string;
  /** Per-arm live state from the backend (loading 鈫?arm `working`). */
  arm_states?: ArmStateRead[];
  /** Runtime DTO field. */
  orders?: Array<{
    id: string;
    priority: number;
    status: string;
    items: Array<{ sku: string; quantity: number }>;
    created_at?: number;
    deadline?: number;
  }>;
  /** Inventory snapshot. */
  inventory?: Array<{ sku: string; quantity: number; reserved: number }>;
  /** Conveyor runtime state. */
  conveyors?: Array<{
    id: string;
    state: string;
    speed: number;
    length?: number;
    cargo: string[];
    cargo_on_belt?: Array<{ id: string; position: number; inbound?: boolean }>;
  }>;
  /** Runtime DTO field. */
  packing_stations?: Array<{ id: string; state: string; queue: string[]; current_cargo?: string | null; packed_count: number }>;
  /** Traffic-control metrics. */
  traffic_metrics?: Record<string, number>;
  /** Runtime DTO field. */
  sim_events?: Array<{ time: string; category: string; message: string }>;
  /** Runtime DTO field. */
  workcell_states?: Array<{
    id: string;
    robot_arm_id?: string;
    conveyor_id?: string;
    status?: string;
    dock_state?: string;
    dock_reserved_by?: string | null;
    current_agv_id?: string | null;
    current_task_id?: string | null;
    queue_length?: number;
    queue?: string[];
    task_count?: number;
    utilization?: number;
  }>;
  /** RobotUnloadTask 鍒楄〃 */
  unload_tasks?: Array<{
    id: string;
    type: string;
    order_id?: string;
    cargo_id?: string;
    agv_id: string;
    workcell_id: string;
    robot_arm_id: string;
    status: string;
  }>;
  /** Runtime DTO field. */
  rack_slots?: Record<string, {
    slot_id?: string;
    rack_id?: string;
    quantity?: number;
    reserved_quantity?: number;
    cargo_ids?: string[];
  }>;
  /** Runtime DTO field. */
  runtime_auxiliary?: {
    parking: Array<{ slot_id: string; x: number; y: number; agv_id?: string | null }>;
    maintenance: Array<{ bay_id: string; x: number; y: number; agv_id?: string | null }>;
    buffers?: { inbound: number; inbound_capacity: number; outbound: number; outbound_capacity: number };
  };
}

export interface SimulationEventMessage {
  type: 'simulation_event';
  run_id: string;
  event: SimulationEventRead;
}

export interface SimulationCreate {
  project_id: string;
  scenario_id: string;
  scenario_version?: number;
  robot_count?: number;
  order_count?: number;
  random_seed?: number;
}

export interface SimulationControl {
  action: 'start' | 'pause' | 'stop' | 'restart';
}

export interface AnomalyCreate {
  type: 'road_closed' | 'low_battery' | 'order_surge' | 'station_down';
  description?: string;
}

// ===== Evolution =====
export interface EvolutionRead {
  id: string;
  simulation_id: string;
  diagnosis: Array<{ type: string; message: string }>;
  baseline_metrics: Record<string, unknown>;
  optimized_metrics: Record<string, unknown>;
  applied_scenario_id?: string | null;
  created_at: string;
}

export interface EvolutionCreate {
  simulation_id: string;
}

// ============================================================
// ===== P0-1 濂戠害琛ラ綈鍏ㄩ噺 DTO锛堝榻?services/api/app/schemas.py锛?====
//
// 姝ゅ墠杩欎簺 DTO 缂哄け瀵煎嚭锛屽鑷?generationApi / projectApi / simulationApi /
// Home 绛夋ā鍧?typecheck 澶辫触銆傚瓧娈典弗鏍煎搴斿悗绔?Pydantic schema銆?
// 娉ㄦ剰锛歋imulationAgentRead 鐨勫墠绔秷璐圭 (agentReadToAgent) 璇诲彇鐨勬槸
// AI-agent 璇箟瀛楁锛岃€屽悗绔?list_simulation_agents 瀹為檯杩斿洖杩愯惀閬ユ祴
// (battery/position/completed_tasks)锛屼簩鑰呭瓨鍦ㄨ繍琛屾椂濂戠害鍋忓樊锛屽凡璁板綍寰呬慨銆?
// ============================================================

// ============================================================
// ===== P0-1 濂戠害琛ラ綈鍏ㄩ噺 DTO锛堝榻?services/api/app/schemas.py锛?====
//
// 姝ゅ墠杩欎簺 DTO 缂哄け瀵煎嚭锛屽鑷?generationApi / projectApi / simulationApi /
// Home 绛夋ā鍧?typecheck 澶辫触銆傚瓧娈典弗鏍煎搴斿悗绔?Pydantic schema銆?
// 娉ㄦ剰锛歋imulationAgentRead 鐨勫墠绔秷璐圭 (agentReadToAgent) 璇诲彇鐨勬槸
// AI-agent 璇箟瀛楁锛岃€屽悗绔?list_simulation_agents 瀹為檯杩斿洖杩愯惀閬ユ祴
// (battery/position/completed_tasks)锛屼簩鑰呭瓨鍦ㄨ繍琛屾椂濂戠害鍋忓樊锛屽凡璁板綍寰呬慨銆?
// ============================================================
export interface ProjectUpdate {
  name?: string | null;
  requirement?: string | null;
  status?: 'draft' | 'active' | 'archived' | null;
}

export interface ProjectMemberUpsert {
  identity: string;
  role?: 'operator' | 'viewer';
}

export interface ProjectMemberRead {
  user_id: string;
  login_name: string;
  name: string;
  email: string;
  role: string;
}

export interface ProjectFileRead {
  id: string;
  project_id: string;
  filename: string;
  content_type: string;
  size: number;
  kind: string;
  created_at: string;
  download_url: string;
}

export interface ProjectWorkspaceRead {
  project: ProjectRead;
  scenarios: ScenarioRead[];
  files: ProjectFileRead[];
}

// ----- Requirement analysis -----
export interface RequirementAnalyzeCreate {
  requirement: string;
  project_id?: string | null;
  sources?: Array<{ kind: 'floorplan' | 'orders' | 'robot' | 'rules' | 'other'; name: string }>;
}

export interface RequirementAnalysisRead {
  job_id: string;
  status: string;
  summary?: string;
  analysis_method?: string;
  profile: Record<string, unknown>;
  assumptions: string[];
  questions: string[];
  risks: string[];
  confidence?: number;
  source_summary?: string[];
  operational_design?: Record<string, string>;
  candidate_guidance?: Array<{
    strategy: 'balanced' | 'throughput' | 'energy_saver';
    title?: string;
    description?: string;
    reasons?: string[];
    cautions?: string[];
    deployment?: Record<string, number | string>;
  }>;
}

// ----- Generation -----
export interface GenerationCandidateRead {
  id: string;
  title: string;
  strategy: string;
  description: string;
  template_id?: string | null;
  suitability?: number;
  reasons?: string[];
  cautions?: string[];
  expected_metrics?: Record<string, number>;
  data: ScenarioData;
}

export interface GenerationCandidatesRead {
  job_id: string;
  status: string;
  candidates: GenerationCandidateRead[];
}

// ----- Simulation agents -----
// 鍓嶇娑堣垂绔?agentReadToAgent 鏈熸湜 AI-agent 璇箟瀛楁锛涘悗绔疄闄呰繑鍥炶繍钀ラ仴娴嬪瓧娈?
// 锛堣涓嬫柟鍙€夊瓧娈碉級锛岃繍琛屾椂闇€杩涗竴姝ョ粺涓€銆?
export interface SimulationAgentRead {
  id: string;
  name: string;
  status: string;
  role: string;
  load: number;
  successRate: number;
  taskCount: number;
  responseTime: string;
  // 鍚庣 list_simulation_agents 瀹為檯杩斿洖瀛楁锛堣繍钀ラ仴娴嬶級锛屼笌涓婃柟璇箟瀛楁骞跺瓨寰呯粺涓€
  battery?: number;
  position?: { x: number; y: number };
  task_id?: string | null;
  completed_tasks?: number;
  total_distance?: number;
}

// ----- Evolution -----
export interface EvolutionApplyRead {
  evolution_id: string;
  project_id: string;
  scenario: ScenarioRead;
  changes: string[];
}
