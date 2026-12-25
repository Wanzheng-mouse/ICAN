/**
 * 鏃犱汉浠撳叏鍛ㄦ湡浠跨湡 鈥?缁熶竴绫诲瀷瀹氫箟
 * 鍚屾椂瀵煎嚭 3D 鍙鍖栫被鍨?鍜?浠跨湡寮曟搸绫诲瀷
 */

import type { WarehouseConfig } from './digitalTwin';

// ============================================================
// 3D 鍙鍖栧熀纭€绫诲瀷 (SimView3DProps 娑堣垂)
// ============================================================

export interface WarehouseLayout3D {
  width: number;
  height: number;
}

export interface Zone3D {
  x: number; y: number; w: number; h: number;
  color: string; label: string;
}

export interface Congestion3D {
  x: number; y: number;
  radius: number;
  intensity: number;
  avgWaitSeconds?: number;
}

export interface Shelf3D {
  id: string;
  x: number; y: number; w: number; h: number;
  color: string;
  levels?: number;
}

export interface Station3D {
  x: number; y: number;
  label: string;
  type: 'pick' | 'pack' | 'charge' | 'inbound' | 'outbound' | 'sort' | 'recv' | 'ship' | 'qc' | 'inbound_buffer' | 'outbound_buffer' | 'maintenance';
  color: string;
}

export interface RobotArm3D {
  id: string;
  x: number; y: number;
  state?: 'idle' | 'working' | 'error';
  /** 鍔ㄧ敾鐩镐綅锛堝悗绔?RobotArm 鐘舵€佹満杈撳嚭锛夛細HOME/PRE_PICK/PICK/LIFT/TRANSFER/PLACE/RETRACT */
  phase?: string;
  /** 鐩镐綅杩涘害 0~1锛堝綋鍓嶇浉浣嶅唴锛?*/
  progress?: number;
  currentAgv?: string | null;
  currentCargo?: string | null;
  currentTaskId?: string | null;
  phaseDuration?: number;
  stationId?: string;
}

export interface BufferZone3D {
  id: string;
  name: string;
  x: number; y: number; w: number; h: number;
}

// ============================================================
// AGV 瀹屾暣鐘舵€佹満 (14 绉嶇姸鎬?
// ============================================================

export type AgvState =
  | 'idle'
  | 'to_pickup'
  | 'waiting_pickup'
  | 'loading'
  | 'to_dropoff'
  | 'waiting_dropoff'
  | 'unloading'
  | 'to_charge'
  | 'waiting_charge'
  | 'charging'
  | 'returning'
  | 'blocked'
  | 'fault'
  | 'to_buffer_in'
  | 'to_buffer_out'
  | 'rerouting'
  | 'waiting_workcell'
  | 'to_dock'
  | 'docking'
  | 'waiting_load'
  | 'locked_for_load'
  | 'waiting_unload'
  | 'locked_for_unload'
  | 'to_parking'
  | 'parked'
  | 'to_maintenance'
  | 'repairing';

/** Normalize backend scheduler states before they reach any renderer. */
export function normalizeAgvState(value: unknown): AgvState {
  const state = String(value ?? '').toLowerCase();
  if (state === 'to_pickup' || state === 'dispatching') return 'to_pickup';
  if (state === 'waiting_pickup' || state === 'waiting_pickup_resource') return 'waiting_pickup';
  if (state === 'waiting_workcell') return 'waiting_workcell';
  if (state === 'to_dock') return 'to_dock';
  if (state === 'docking') return 'docking';
  if (state === 'waiting_load') return 'waiting_load';
  if (state === 'locked_for_load') return 'locked_for_load';
  if (state === 'loading') return 'loading';
  if (state === 'to_dropoff' || state === 'to_station' || state === 'moving') return 'to_dropoff';
  if (state === 'waiting_dropoff' || state === 'waiting_dropoff_resource') return 'waiting_dropoff';
  if (state === 'waiting_unload') return 'waiting_unload';
  if (state === 'locked_for_unload') return 'locked_for_unload';
  if (state === 'unloading') return 'unloading';
  if (state === 'to_charge') return 'to_charge';
  if (state === 'waiting_charge') return 'waiting_charge';
  if (state === 'charging') return 'charging';
  if (state === 'returning') return 'returning';
  if (state === 'to_parking') return 'to_parking';
  if (state === 'parked') return 'parked';
  if (state === 'to_maintenance') return 'to_maintenance';
  if (state === 'repairing') return 'repairing';
  if (state === 'blocked' || state === 'stuck') return 'blocked';
  if (state === 'fault' || state === 'error') return 'fault';
  if (state === 'to_buffer_in') return 'to_buffer_in';
  if (state === 'to_buffer_out') return 'to_buffer_out';
  if (state === 'rerouting') return 'rerouting';
  return 'idle';
}

export function isAgvBusy(state: AgvState): boolean {
  return state !== 'idle' && state !== 'fault';
}

/** 鐘舵€佸搴旂殑瑙嗚棰滆壊 */
export const AGV_STATE_COLORS: Record<AgvState, string> = {
  idle: '#94a3b8',
  to_pickup: '#22c55e',
  waiting_pickup: '#eab308',
  loading: '#3b82f6',
  to_dropoff: '#22c55e',
  waiting_dropoff: '#eab308',
  unloading: '#3b82f6',
  to_charge: '#f97316',
  waiting_charge: '#f59e0b',
  charging: '#f59e0b',
  returning: '#06b6d4',
  blocked: '#ef4444',
  fault: '#dc2626',
  to_buffer_in: '#22c55e',
  to_buffer_out: '#22c55e',
  rerouting: '#f97316',
  waiting_workcell: '#eab308',
  to_dock: '#22c55e',
  docking: '#3b82f6',
  waiting_load: '#eab308',
  locked_for_load: '#eab308',
  waiting_unload: '#eab308',
  locked_for_unload: '#eab308',
  to_parking: '#06b6d4',
  parked: '#64748b',
  to_maintenance: '#f97316',
  repairing: '#a855f7',
};

/** 鐘舵€佺幆鍙戝厜棰滆壊 */
export const AGV_STATE_GLOW: Record<AgvState, string> = {
  idle: '#64748b',
  to_pickup: '#22c55e',
  waiting_pickup: '#eab308',
  loading: '#3b82f6',
  to_dropoff: '#22c55e',
  waiting_dropoff: '#eab308',
  unloading: '#3b82f6',
  to_charge: '#f97316',
  waiting_charge: '#f59e0b',
  charging: '#f59e0b',
  returning: '#06b6d4',
  blocked: '#ef4444',
  fault: '#dc2626',
  to_buffer_in: '#22c55e',
  to_buffer_out: '#22c55e',
  rerouting: '#f97316',
  waiting_workcell: '#eab308',
  to_dock: '#22c55e',
  docking: '#3b82f6',
  waiting_load: '#eab308',
  locked_for_load: '#eab308',
  waiting_unload: '#eab308',
  locked_for_unload: '#eab308',
  to_parking: '#06b6d4',
  parked: '#64748b',
  to_maintenance: '#f97316',
  repairing: '#a855f7',
};

// ============================================================
// 鐢甸噺妯″瀷
// ============================================================

export interface BatteryConfig {
  idleDrainPerSecond: number;
  movingDrainPerSecond: number;
  handlingDrainPerSecond: number;
  chargeRatePerSecond: number;
  chargeThreshold: number;
  chargeTarget: number;
}

export const DEFAULT_BATTERY_CONFIG: BatteryConfig = {
  idleDrainPerSecond: 0.01,
  movingDrainPerSecond: 0.08,
  handlingDrainPerSecond: 0.03,
  chargeRatePerSecond: 2.5,
  chargeThreshold: 25,
  chargeTarget: 80,
};

// ============================================================
// 浠诲姟
// ============================================================

export type TaskType = 'inbound' | 'outbound' | 'charge' | 'return';

export interface Task {
  id: string;
  type: TaskType;
  status: 'pending' | 'assigned' | 'running' | 'completed' | 'failed';
  assignedAgvId?: string;
  fromShelfId?: string;
  pickupStationId?: string;
  toStationId?: string;
  toChargerId?: string;
  priority: 'high' | 'normal' | 'low';
  progress: number;
  etaSeconds: number;
  createdAt: number;
  startedAt?: number;
  completedAt?: number;
}

// ============================================================
// AGV 瀹屾暣鏁版嵁 (浠跨湡寮曟搸 鈫?鍓嶇)
// ============================================================

export interface AgvData {
  id: string;
  name: string;
  position: { x: number; y: number };
  /** Dedicated bay; prevents idle/returning vehicles from stacking together. */
  homePosition?: { x: number; y: number };
  route: Array<[number, number]>;
  state: AgvState;
  battery: number;
  taskId?: string;
  taskType?: TaskType;
  pickupStationId?: string;
  targetStationId?: string;
  targetChargerId?: string;
  remainingSeconds: number;
  loadStatus: 'empty' | 'loaded';
  cargoId?: string;
  cargoIds?: string[];
  workcellId?: string;
  stationId?: string;
  dockState?: string;
  targetPosition?: { x: number; y: number };
  routeVersion?: number;
  speed: number;
  faultRecoverySeconds?: number;
  isBlocked: boolean;
  /** State to resume after a short traffic-yield pause. */
  resumeState?: Exclude<AgvState, 'blocked' | 'fault'>;
  completedTasks: number;
  totalDistance: number;
  /** AGV type: tote_amr or pallet_amr */
  type?: 'tote_amr' | 'pallet_amr';
  pathStrategy?: AgvPathStrategy;
  stationWaitSeconds?: number;
}

// 鍓嶇 3D 鍙鍖栫敤 AGV 鏁版嵁 (绠€鍖?
export type AgvPathStrategy =
  | 'shortest'
  | 'balanced'
  | 'congestion_aware'
  | 'priority_lane'
  | 'detour';

export const AGV_PATH_STRATEGY_COLORS: Record<AgvPathStrategy, string> = {
  shortest: '#3b82f6',
  balanced: '#22c55e',
  congestion_aware: '#a855f7',
  priority_lane: '#f59e0b',
  detour: '#ef4444',
};

export const AGV_PATH_STRATEGY_LABELS: Record<AgvPathStrategy, string> = {
  shortest: '最短路径',
  balanced: '鍧囪　璋冨害',
  congestion_aware: '鎷ュ牭瑙勯伩',
  priority_lane: '浼樺厛閫氶亾',
  detour: '缁曡绛栫暐',
};

export interface Agv3D {
  id: string;
  name?: string;
  type?: 'tote_amr' | 'pallet_amr';
  position: { x: number; y: number };
  route: Array<[number, number]>;
  progress: number;
  color?: string;
  state: AgvState;
  battery: number;
  loadStatus: 'empty' | 'loaded';
  cargoIds?: string[];
  cargoId?: string;
  taskId?: string;
  workcellId?: string;
  stationId?: string;
  dockState?: string;
  targetPosition?: { x: number; y: number };
  routeVersion?: number;
  pickupStationId?: string;
  targetStationId?: string;
  targetChargerId?: string;
  remainingSeconds: number;
  completedTasks?: number;
  totalDistance?: number;
  yieldCount?: number;
  etSeconds?: number;
  pathStrategy?: AgvPathStrategy;
  stationWaitSeconds?: number;
}

// ============================================================
// 宸ヤ綅
// ============================================================

export type StationType = 'pick' | 'pack' | 'inbound' | 'outbound';
export type StationState = 'idle' | 'working' | 'blocked';

export interface StationData {
  id: string;
  name: string;
  type: StationType;
  position: { x: number; y: number };
  state: StationState;
  queueLength: number;
  activeAgvId?: string;
  activeTaskId?: string;
  processingTime: number;
  elapsedProcessing: number;
  avgProcessingTime: number;
  totalProcessed: number;
}

// ============================================================
// 鍏呯數妗?
// ============================================================

export interface ChargerData {
  id: string;
  name: string;
  position: { x: number; y: number };
  occupiedBy?: string;
  queue: string[];
  chargingProgress: number;
  remainingSeconds: number;
}

// ============================================================
// 璐ф灦鍖?
// ============================================================

export interface ShelfZone {
  id: string;
  name: string;
  type: 'high-turnover' | 'normal';
  x: number; y: number; w: number; h: number;
  color: string;
  shelves: Array<{ id: string; occupancy: number }>;
}

// ============================================================
// 缂撳啿鍖?
// ============================================================

export interface BufferZone {
  id: string;
  name: string;
  type: 'inbound' | 'outbound';
  position: { x: number; y: number };
  w: number; h: number;
  capacity: number;
  currentCount: number;
}

// ============================================================
// 鏈烘鑷?
// ============================================================

export interface RobotArmData {
  id: string;
  name: string;
  position: { x: number; y: number };
  stationId: string;
  state: 'idle' | 'working';
  activeTaskId?: string;
  phase?: string;
  progress?: number;
  currentAgv?: string | null;
  currentCargo?: string | null;
  currentTaskId?: string | null;
  phaseDuration?: number;
}

// ============================================================
// 鎷ュ牭妫€娴?
// ============================================================

export interface CongestionZone {
  x: number; y: number;
  radius: number;
  intensity: number;
  avgWaitSeconds: number;
}

// ============================================================
// 浠跨湡蹇収
// ============================================================

export interface SimulationSnapshot {
  currentTime: number;
  agvs: AgvData[];
  stations: StationData[];
  chargers: ChargerData[];
  zones: ShelfZone[];
  buffers: BufferZone[];
  arms: RobotArmData[];
  tasks: Task[];
  congestion: CongestionZone[];
  metrics: SimulationMetrics;
  timeline: TimelineEntry[];
  /** Tracked cargo entities (last 30) */
  cargos?: Array<{
    id: string; sku: string; type: 'tote' | 'carton' | 'pallet';
    quantity: number; weight: number; status: string; locationId: string; orderId?: string;
  }>;
}

export interface SimulationMetrics {
  completedTasks: number;
  averageWaitSeconds: number;
  utilization: number;
  congestionScore: number;
  totalOrdersGenerated: number;
  activeChargers: number;
  faultCount: number;
}

export interface TimelineEntry {
  time: number;
  event: string;
  type: 'order' | 'assign' | 'arrive' | 'handle' | 'charge' | 'fault' | 'recover' | 'complete';
  agvId?: string;
  taskId?: string;
  cargoId?: string;
}

// ============================================================
// 浠跨湡閰嶇疆
// ============================================================

export interface SimulationConfig {
  orderIntervalMin: number;
  orderIntervalMax: number;
  agvCount: number;
  emptySpeed: number;
  loadedSpeed: number;
  pickDuration: number;
  packDuration: number;
  loadUnloadDuration: number;
  stationWaitThreshold: number;
  faultRecoveryDuration: number;
}

export const DEFAULT_SIMULATION_CONFIG: SimulationConfig = {
  orderIntervalMin: 8,
  orderIntervalMax: 20,
  agvCount: 8,
  emptySpeed: 1.2,
  loadedSpeed: 0.9,
  pickDuration: 6,
  packDuration: 9,
  loadUnloadDuration: 3,
  stationWaitThreshold: 15,
  faultRecoveryDuration: 15,
};

// ============================================================
// SimView3D Props (缁勫悎浠ヤ笂鎵€鏈夌被鍨?
// ============================================================

export interface SimView3DProps {
  layout: WarehouseLayout3D;
  /** Exact world config used by the running simulation engine. */
  warehouseConfig: WarehouseConfig;
  /** Only cargo IDs present in the backend tick may receive a 3D mesh. */
  cargoEntities?: Array<{ id: string; type?: string; status?: string; holder_type?: string; holder_id?: string; task_id?: string; station_id?: string; workcell_id?: string }>;
  /** RackSlot 鍩熸ā鍨嬶紙鍞竴浜嬪疄閾撅細cargoIds 鈫?璐ф灦瑙嗚澧炲噺锛?*/
  rackSlots?: Record<string, {
    slot_id?: string;
    rack_id?: string;
    quantity?: number;
    reserved_quantity?: number;
    cargo_ids?: string[];
  }>;
  agvs?: Agv3D[];
  /** 鏃х増 robots 鍏煎 */
  robots?: Array<{
    id: string; path: Array<[number, number]>; progress: number;
    color: string; state: 'idle' | 'moving' | 'charging' | 'picking'; loop?: boolean;
  }>;
  zones: Zone3D[];
  stations: Station3D[];
  congestion: Congestion3D[];
  shelves?: Shelf3D[];
  robotArms?: RobotArm3D[];
  buffers?: BufferZone3D[];
  conveyors?: Array<{ id: string; x: number; y: number; length: number; state?: string; speed?: number }>;
  beltCargos?: Array<{ id: string; conveyorId: string; position: number; inbound?: boolean; cargoType?: 'tote' | 'carton' | 'pallet'; color?: string }>;
  /** Auxiliary Zone锛圥arking/Charging/Maintenance/Buffer 瑙嗚锛?*/
  auxiliaryZone?: {
    parking: Array<{ slotId: string; x: number; y: number; occupied: boolean; agvId?: string | null }>;
    maintenance: Array<{ bayId: string; x: number; y: number; occupied: boolean; agvId?: string | null }>;
    buffers: { inbound: number; inboundCapacity: number; outbound: number; outboundCapacity: number };
  };
  running?: boolean;
  /** Optional visibility layers controlled by the compact scene toolbar. */
  layers?: Partial<Record<'equipment' | 'cargo' | 'routes' | 'roads' | 'zones' | 'labels', boolean>>;
  /** 浠跨湡閫熷害鍊嶇巼锛?.5 / 1 / 2 / 4锛夛紝鏈烘鑷傚姩鐢绘寜姝ゅ姞閫?*/
  simulationSpeed?: number;
  onSelectRobot?: (id: string) => void;
  selectedRobotId?: string | null;
  onSelectShelf?: (id: string) => void;
  selectedShelfId?: string | null;
  width?: number;
  height?: number;
  /** 棣栧抚娓叉煋瀹屾垚鍚庡洖璋冿紙鐢ㄤ簬鍏抽棴 Loading 閬僵锛?*/
  onReady?: () => void;
}
