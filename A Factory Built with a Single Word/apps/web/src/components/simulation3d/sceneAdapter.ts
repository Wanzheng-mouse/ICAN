/**
 * sceneAdapter.ts 闂?闂備線娼绘俊鍥磿閵堝應鏋嶆繛鍡樺姈婵粍銇勯幒宥囶槮閹兼潙锕幃? *
 * 闂傚倸鍊搁幊蹇擃潖婵犳埃鈧牠宕堕鈧憴锕傚箹鏉堝墽绉靛ù?DTO / 闂傚鍋勫ù鍌炲磻閸℃稑鐭楅幖娣妼閺嬩線鏌ｅΔ鈧悧鍡欑矈?濠?3D 婵犵數鍋為幐绋款嚕閸洘鍋傞悗锝庡枛闂傤垱銇勯鐔风缂佲偓閸戠mView3D闂備焦瀵х粙鎴λ囬銏犵劦? * 濠碉紕鍋戦崐妤呭极鐠囧樊鐒藉ù鍏兼綑閻銇勮箛鎾村櫣缂佽尙鎳撻妴鎺戭潩椤撶姭妲堥柣銏╁灱閸嬪懘骞堥妸褉鍋撻敐搴′簼婵炲牆鐖奸弻鐔烘嫚閳ヨ櫕鐝紓浣介哺缁诲倿锝為姀銈呂ч柛婊€鐒﹁ⅸ闂佽崵濮甸崝妤呭窗閺囥垺鍎楁俊銈呮噺閺? *   - WarehouseConfig 闂?3D zones / shelves
 *   - SimulationSnapshot + live tick 闂?AGV / stations / arms / congestion / buffers
 *   - 闂佸搫顦悧濠囧箰閹间礁鍚?SimView3DProps闂備焦瀵х粙鎴︽偋婵犲嫭鍟洪柛鈩冪☉閽冪喖鏌熼幑鎰彧闁绘縿鍊濋弻娑㈡倻閸℃浠х紓浣规煥閻°劌顭囪箛娑樼闁告劖褰冨Ч鏌ユ⒑? */
import type { SimView3DProps, Agv3D } from '@/components/SimView3D';
import type { AgvData } from '@/components/SimView3D/types';
import { AGV_STATE_COLORS } from '@/components/SimView3D/types';
import type { WarehouseConfig } from '@/components/SimView3D/digitalTwin';
import type { ScenarioSnapshotData } from '@/components/SimView3D/scenarioMapper';
import type { SimulationSnapshot } from '@/components/SimView3D/types';
import type { SimulationTickRead } from '@/api/dtos/backend';

/** 缂傚倸鍊搁崐褰掓偋閻愬灚顐芥い鎰剁畱闂傤垶鏌曟繛鍨偓妤冪不娴犲鍊垫繛鎴炵懐閻掕姤绻涢崼鐔风伌鐎规洜鍏橀幃婊兾熼懡銈呰缂傚倸鍊风粈浣衡偓姘间簻閳诲酣濮€閵堝棙娅栭梺绉嗗懏鐝積lf / station / arm / charger闂?*/
export interface SceneComponent3D {
  id: string;
  type: string;
  name: string;
  x: number;
  y: number;
  width: number;
  height: number;
  properties: Record<string, unknown>;
}

export interface Scene3DInput {
  warehouseConfig: WarehouseConfig;
  snapshot: SimulationSnapshot | null;
  backendTick: SimulationTickRead | null;
  agvs: AgvData[];
  sceneComponents: SceneComponent3D[];
  usesSavedSceneLayout: boolean;
  running: boolean;
  selectedRobotId: string | null;
  selectedShelfId: string | null;
  onSelectRobot?: (id: string) => void;
  onSelectShelf?: (id: string) => void;
}

const AGV_STATE_COLOR_MAP = AGV_STATE_COLORS as Record<string, string>;

/** 闂佸搫顦遍崕鎰板礈濮橆剛鏆?warehouse zones 闂?3D zones */
export function warehouseZonesTo3D(wc: WarehouseConfig): SimView3DProps['zones'] {
  return wc.zones.map((z) => ({
    x: z.bounds.x,
    y: z.bounds.y,
    w: z.bounds.w,
    h: z.bounds.h,
    color: z.color,
    label: z.name,
  }));
}

/** 闂佸搫顦遍崕鎰板礈濮橆剛鏆?shelf zones 闂?3D shelves */
export function warehouseShelfZonesTo3D(wc: WarehouseConfig): SimView3DProps['shelves'] {
  const shelves: SimView3DProps['shelves'] = [];
  for (const sz of wc.shelfZones) {
    const zone = wc.zones.find((item) => item.id === sz.zoneId);
    if (!zone) continue;
    const sidePadding = 18;
    const aisleGap = 14;
    const availableWidth = zone.bounds.w - sidePadding * 2 - aisleGap * (sz.aisles.length - 1);
    const aisleWidth = availableWidth / sz.aisles.length;
    sz.aisles.forEach((aisle, aisleIndex) => {
      shelves.push({
        id: aisle.aisleId,
        x: zone.bounds.x + sidePadding + aisleIndex * (aisleWidth + aisleGap),
        y: zone.bounds.y + 42,
        w: aisleWidth,
        h: zone.bounds.h - 84,
        color: sz.zoneId === 'ZONE-HBA' ? '#3b82f6' : '#10b981',
        levels: aisle.levels.length,
      });
    });
  }
  return shelves;
}

/** 缂傚倸鍊搁崐褰掓偋閻愬灚顐芥い鎰剁畱闂傤垶鏌曟繛褍鎳愰悡浣圭箾?闂?3D shelves */
export function componentsToShelves3D(components: SceneComponent3D[]): SimView3DProps['shelves'] {
  return components
    .filter((component) => component.type === 'shelf')
    .map((component) => ({
      id: component.id,
      x: component.x,
      y: component.y,
      w: component.width,
      h: component.height,
      color: String(component.properties.color ?? '#3b82f6'),
      levels: Number(component.properties.levels ?? 3),
    }));
}

/** 缂傚倸鍊搁崐褰掓偋閻愬灚顐芥い鎰剁畱闂傤垶鏌曟繛褍鎳愰悡浣圭箾?闂?3D stations闂備焦瀵х粙鎴︽偋閸℃稑绠氶柛顐犲劚缁€鍌炴煕濞戝崬鐏￠柡鍡忔櫇缁辨帡寮埀顒勬偡鏉堚晜顫?*/
export function componentsToStations3D(
  components: SceneComponent3D[],
): SimView3DProps['stations'] {
  const stations: SimView3DProps['stations'] = [];
  for (const component of components) {
    if (component.type === 'station') {
      const type = String(component.properties.station_type ?? 'pick');
      stations.push({
        x: component.x + component.width / 2,
        y: component.y + component.height / 2,
        label: component.name,
        type: (['pick', 'pack', 'sort', 'inbound', 'outbound', 'qc', 'inbound_buffer', 'outbound_buffer', 'maintenance'].includes(type) ? type : 'pick') as SimView3DProps['stations'][0]['type'],
        color: String(component.properties.color ?? '#22c55e'),
      });
    } else if (component.type === 'charger') {
      stations.push({
        x: component.x + component.width / 2,
        y: component.y + component.height / 2,
        label: component.name,
        type: 'charge' as const,
        color: String(component.properties.color ?? '#10b981'),
      });
    }
  }
  return stations;
}

/** 闂傚鍋勫ù鍌炲磻閸℃稑鐭?stations / chargers 闂?3D stations */
export function snapshotToStations3D(snapshot: SimulationSnapshot): SimView3DProps['stations'] {
  const stations: SimView3DProps['stations'] = snapshot.stations.map((s) => ({
    x: s.position.x,
    y: s.position.y,
    label: s.name,
    type: s.type as SimView3DProps['stations'][0]['type'],
    color: s.state === 'working' ? '#22c55e' : s.state === 'blocked' ? '#ef4444' : '#64748b',
  }));
  for (const c of snapshot.chargers) {
    stations.push({
      x: c.position.x,
      y: c.position.y,
      label: c.name,
      type: 'charge' as const,
      color: c.occupiedBy ? '#f59e0b' : '#10b981',
    });
  }
  return stations;
}

/** 缂傚倸鍊搁崐褰掓偋閻愬灚顐芥い鎰剁畱闂傤垶鏌曟繛褍鎳愰悡浣圭箾?闂?3D arms闂備焦瀵х粙鎴︽偋婵犲洤绠氶柨娑樺閺嗘粓鏌ㄩ弴妤€浜鹃梺璇″枟椤ㄥ牏鍒掗埡鍜佹晬婵椴稿▓顕€姊烘潪鎵槮妞ゆ洦鍘介幈銊╁箹娴ｅ摜鐣辨繛鎾磋壘閿曪妇绮ｅ顧篴te/phase/progress/currentAgv/currentCargo闂?*/
export function componentsToArms3D(
  components: SceneComponent3D[],
  armStates?: Array<{
    id: string;
    state: 'idle' | 'working' | 'error';
    phase?: string;
    progress?: number;
    station_id?: string;
    current_agv?: string | null;
    current_cargo?: string | null;
    current_task_id?: string | null;
    phase_duration?: number;
  }>,
): SimView3DProps['robotArms'] {
  const stateById = new Map<string, NonNullable<typeof armStates>[number]>();
  (armStates ?? []).forEach((arm) => stateById.set(arm.id, arm));
  return components
    .filter((component) => component.type === 'arm')
    .map((component) => {
      const live = stateById.get(component.id);
      return {
        id: component.id,
        x: component.x + component.width / 2,
        y: component.y + component.height / 2,
        state: live?.state ?? 'idle' as 'idle' | 'working' | 'error',
        phase: live?.phase ?? 'HOME',
        progress: live?.progress ?? 0,
        currentAgv: live?.current_agv ?? null,
        currentCargo: live?.current_cargo ?? null,
        currentTaskId: live?.current_task_id ?? null,
        phaseDuration: live?.phase_duration ?? 0,
        stationId: live?.station_id ?? String(component.properties.station_id ?? ''),
      };
    });
}

/** 闂傚鍋勫ù鍌炲磻閸℃稑鐭?arms 闂?3D arms */
export function snapshotToArms3D(snapshot: SimulationSnapshot): SimView3DProps["robotArms"] {
  return snapshot.arms.map((a) => ({
    id: a.id,
    x: a.position.x,
    y: a.position.y,
    state: a.state,
    stationId: a.stationId,
    phase: a.phase ?? "HOME",
    progress: a.progress ?? 0,
    currentAgv: a.currentAgv ?? null,
    currentCargo: a.currentCargo ?? null,
    currentTaskId: a.currentTaskId ?? a.activeTaskId ?? null,
    phaseDuration: a.phaseDuration ?? 0,
  }));
}

/** 闂備線娼绘俊鍥磿閵堝應鏋?conveyor 缂傚倸鍊风粈浣衡偓姘间簻閳?闂?3D conveyor闂備焦瀵х粙鎴濐焽閻?濠电偠鎻徊鐣岀矓閸洘鍋?闂傚倸鍊甸崑鎾绘煕椤垵鏋涙い鏂匡躬閺?*/
export function componentsToConveyors3D(
  components: Array<{ id: string; type: string; x: number; y: number; width: number; height: number }>,
): SimView3DProps['conveyors'] {
  const inlineStations = components.filter((c) => c.type === 'station');
  const SNAP_MAX_GAP = 140;
  const SNAP_MAX_DY = 45;
  const OVERLAP = 8;

  return components
    .filter((c) => c.type === 'conveyor')
    .map((c) => {
      let left = c.x;
      let right = c.x + c.width;
      const origCy = c.y + c.height / 2;
      let cy = origCy;

      const leftNeighbor = inlineStations
        .filter((st) => {
          const stRight = st.x + st.width;
          const stCy = st.y + st.height / 2;
          const gap = c.x - stRight;
          return gap >= -16 && gap <= SNAP_MAX_GAP && Math.abs(stCy - origCy) <= SNAP_MAX_DY;
        })
        .sort((a, b) => (c.x - (a.x + a.width)) - (c.x - (b.x + b.width)))[0];

      const rightNeighbor = inlineStations
        .filter((st) => {
          const stCy = st.y + st.height / 2;
          const gap = st.x - (c.x + c.width);
          return gap >= -16 && gap <= SNAP_MAX_GAP && Math.abs(stCy - origCy) <= SNAP_MAX_DY;
        })
        .sort((a, b) => (a.x - (c.x + c.width)) - (b.x - (c.x + c.width)))[0];

      if (leftNeighbor) {
        left = leftNeighbor.x + leftNeighbor.width - OVERLAP;
      }
      if (rightNeighbor) {
        right = rightNeighbor.x + OVERLAP;
      }
      const alignRef = leftNeighbor ?? rightNeighbor;
      if (alignRef) {
        const refCy = alignRef.y + alignRef.height / 2;
        if (Math.abs(refCy - origCy) <= 30) {
          cy = refCy;
        }
      }

      return {
        id: c.id,
        x: (left + right) / 2,
        y: cy,
        length: Math.max(c.width, right - left),
      };
    });
}

const INBOUND_CARGO_COLOR = '#d99b66';   // warm amber — matches 收货月台 / 入库缓存
const OUTBOUND_CARGO_COLOR = '#4e8c6e';  // sage green — matches 发货月台 / 出库缓存

export function cargosToBeltCargos(
  cargos: SimulationTickRead['cargos'],
  backendTick: SimulationTickRead,
): SimView3DProps['beltCargos'] {
  const cargoById = new Map((cargos ?? []).map((c) => [c.id, c as { id: string; sku?: string; type?: string; status?: string; holder_type?: string; holder_id?: string }]));
  const liveConveyors = backendTick.conveyors ?? [];
  const result: SimView3DProps['beltCargos'] = [];

  if (liveConveyors.some((cv) => Array.isArray(cv.cargo_on_belt))) {
    for (const cv of liveConveyors) {
      const beltItems = cv.cargo_on_belt ?? [];
      const beltLen = Math.max(1, Number(cv.length ?? 200));
      const convIsInbound = cv.id.toLowerCase().includes('inbound');
      const total = beltItems.length;
      beltItems.forEach((item, idx) => {
        const meta = cargoById.get(item.id);
        const isInbound = Boolean(item.inbound ?? convIsInbound);
        const rawPos = Number(item.position ?? 0);
        // Inbound cargo waits at pickup point near the dock arm (spread cleanly along belt
        // so queued totes don't Z-fight on the exact same pixel); outbound cargo tracks live
        // discrete-event progression from 0 → length!
        const normPos = isInbound
          ? (total === 1 ? 0.25 : 0.08 + (idx / Math.max(1, total - 1)) * 0.72)
          : Math.max(0.06, Math.min(0.94, rawPos / beltLen));
        result.push({
          id: item.id,
          conveyorId: cv.id,
          position: normPos,
          inbound: isInbound,
          cargoType: meta?.type === 'pallet' ? 'pallet' : (isInbound ? 'tote' : 'carton'),
          color: isInbound ? INBOUND_CARGO_COLOR : OUTBOUND_CARGO_COLOR,
        });
      });
    }
    return result;
  }

  // Fallback for legacy ticks lacking live `cargo_on_belt` positions
  const byConveyor = new Map<string, Array<{ id: string; inbound: boolean; type?: string }>>();
  for (const c of cargos ?? []) {
    const holder = c as { id: string; holder_type?: string; holder_id?: string; type?: string; status?: string };
    if (holder.holder_type === 'CONVEYOR' && holder.holder_id) {
      const isInbound = holder.holder_id.toLowerCase().includes('inbound') || holder.status === 'receiving';
      const list = byConveyor.get(holder.holder_id) ?? [];
      list.push({ id: c.id, inbound: isInbound, type: holder.type });
      byConveyor.set(holder.holder_id, list);
    }
  }
  for (const [conveyorId, items] of byConveyor.entries()) {
    const total = items.length;
    items.forEach((item, idx) => {
      result.push({
        id: item.id,
        conveyorId,
        position: total === 1 ? 0.5 : 0.1 + ((idx + 0.5) / total) * 0.8,
        inbound: item.inbound,
        cargoType: item.type === 'pallet' ? 'pallet' : (item.inbound ? 'tote' : 'carton'),
        color: item.inbound ? INBOUND_CARGO_COLOR : OUTBOUND_CARGO_COLOR,
      });
    });
  }
  return result;
}

/** AGV 闂備浇妗ㄩ懗鑸垫櫠濡も偓閻ｅ灚绗熼埀顒勫极瀹ュ閱囬柕澶涚岛閸嬫挻寰勯幇顓ф?displayAgvs 婵犵數鍋炶ぐ鍐╂櫠娴犲鏋侀柟鍓х帛閺?闂?3D AGV */
export function agvsTo3D(
  agvs: AgvData[],
  backendTick: SimulationTickRead | null,
): Agv3D[] {
  return agvs.map((a) => {
    const tickRobot = backendTick?.robots?.find((r) => r.id === a.id);
    const strategy = (tickRobot?.path_strategy as Agv3D['pathStrategy']) ?? 'balanced';
    return {
      id: a.id,
      name: a.name,
      position: a.position,
      route: a.route,
      progress: 0,
      color: AGV_STATE_COLOR_MAP[a.state] || '#06b6d4',
      state: a.state,
      battery: Math.round(a.battery * 10) / 10,
      taskId: tickRobot?.task_id ?? a.taskId,
      loadStatus: a.loadStatus,
      cargoId: tickRobot?.cargo_id ?? a.cargoId,
      cargoIds: tickRobot?.cargo_ids ?? (tickRobot?.cargo_id ? [tickRobot.cargo_id] : a.cargoIds ?? []),
      workcellId: tickRobot?.workcell_id ?? a.workcellId,
      stationId: tickRobot?.station_id ?? a.stationId,
      dockState: tickRobot?.dock_state ?? a.dockState,
      targetPosition: typeof tickRobot?.target_x === "number" && typeof tickRobot?.target_y === "number"
        ? { x: tickRobot.target_x, y: tickRobot.target_y }
        : a.targetPosition,
      routeVersion: Number(tickRobot?.route_version ?? a.routeVersion ?? 1),
      pickupStationId: a.pickupStationId,
      targetStationId: a.targetStationId,
      targetChargerId: a.targetChargerId,
      remainingSeconds: a.remainingSeconds,
      completedTasks: a.completedTasks,
      totalDistance: a.totalDistance,
      type: a.type ?? "tote_amr",
      pathStrategy: strategy,
      stationWaitSeconds: Number(tickRobot?.station_wait_seconds ?? tickRobot?.station_queue_wait_seconds ?? a.stationWaitSeconds ?? 0),
    };
  });
}
/** Build congestion overlays from persisted and live backend wait data. */
export function congestionTo3D(
  snapshot: SimulationSnapshot,
  backendTick: SimulationTickRead | null,
): SimView3DProps["congestion"] {
  const persisted = (snapshot.congestion ?? []).map((c) => ({
    x: c.x,
    y: c.y,
    radius: c.radius,
    intensity: c.intensity,
    avgWaitSeconds: c.avgWaitSeconds,
  }));
  const live = (backendTick?.robots ?? [])
    .map((robot) => {
      // Use live continuous wait (`blocked_streak`) instead of cumulative lifetime
      // `waiting_seconds`, so moving AGVs never keep stale giant red halos.
      const liveWait = Number(robot.blocked_streak ?? 0);
      return { robot, liveWait };
    })
    .filter(
      ({ robot, liveWait }) =>
        liveWait >= 3.0 && typeof robot.x === "number" && typeof robot.y === "number",
    )
    .map(({ robot, liveWait }) => ({
      x: robot.x as number,
      y: robot.y as number,
      radius: Math.min(72, 28 + liveWait * 1.6),
      intensity: Math.min(1, liveWait / 15),
      avgWaitSeconds: Math.round(liveWait),
    }));
  return [...persisted, ...live];
}

/** 闂傚鍋勫ù鍌炲磻閸℃稑鐭?buffers 闂?3D buffers */
export function buffersTo3D(snapshot: SimulationSnapshot): SimView3DProps['buffers'] {
  return snapshot.buffers.map((b) => ({
    id: b.id,
    name: b.name,
    x: b.position.x - b.w / 2,
    y: b.position.y - b.h / 2,
    w: b.w,
    h: b.h,
  }));
}

/**
 * 闂備線娼绘俊鍥磿閵堝應鏋嶆繛鍡樻尰閻掑鏌涘畝鈧崑娑氭暜閸愭祴妲堥柟鎹愵嚃閸ゆ瑩鏌涘▎蹇旑棦鐎规洩缍侀弫鎰疀閺囩姷宕堕梻浣告贡椤ｄ粙宕戦幘缁樼厸闁割偅绻嶅Σ鑲╃磼妫版繂寮€?闂?SimView3DProps
 * 濠碉紕鍋戦崐妤呭极鐠囧樊鐒藉ù鍏兼綑閻銇勮箛鎾村窛婵炲牆鐖奸弻锝夛綖椤掆偓婵偓缂備胶绮悧妤冪矙婢舵劕鐒垫い鎺嶈兌閳绘梹銇勮箛鎾愁仼婵絾鍔欓弻鈩冩媴缁嬭法鐩庣紓浣介哺缁诲啰绮欐径濠庡悑闁告侗鍠涢崥?React 缂傚倸鍊风粈浣衡偓姘间簻閳诲酣濮€閵堝懐顦ㄩ梺鍛婄洴濠㈠繘骞掑Δ鈧崙鐘绘煙闁箑澧柛濠勬暩缁?JSON闂? */
export function mapSceneTo3D(input: Scene3DInput): SimView3DProps {
  const {
    warehouseConfig, snapshot, backendTick, agvs, sceneComponents,
    usesSavedSceneLayout, running, selectedRobotId, selectedShelfId,
    onSelectRobot, onSelectShelf,
  } = input;

  // Scale the view height to the saved scene area while keeping a usable viewport.
  const viewArea = warehouseConfig.width * warehouseConfig.height;
  const refArea = 1200 * 800;
  const viewHeight = Math.round(Math.min(800, Math.max(400, 520 * Math.sqrt(viewArea / refArea))));

  const zones3D = warehouseZonesTo3D(warehouseConfig);
  const shelves3D = usesSavedSceneLayout
    ? componentsToShelves3D(sceneComponents)
    : warehouseShelfZonesTo3D(warehouseConfig);

  // Convert saved conveyor components to 3D belts and attach live backend state.
  const liveConvById = new Map((backendTick?.conveyors ?? []).map((cv) => [cv.id, cv]));
  const conveyors3D = usesSavedSceneLayout
    ? (componentsToConveyors3D(sceneComponents) ?? []).map((cv) => {
        const live = liveConvById.get(cv.id);
        return { ...cv, state: live?.state ?? (running ? 'IDLE' : 'IDLE'), speed: live?.speed ?? 0 };
      })
    : [];
  const beltCargos = backendTick
    ? cargosToBeltCargos(backendTick.cargos ?? [], backendTick)
    : [];

  const base: SimView3DProps = {
    layout: { width: warehouseConfig.width, height: warehouseConfig.height },
    warehouseConfig,
    height: viewHeight,
    agvs: [],
    zones: zones3D,
    stations: [],
    congestion: [],
    shelves: shelves3D,
    robotArms: [],
    buffers: [],
    conveyors: conveyors3D,
    beltCargos,
    running,
    selectedRobotId,
    onSelectRobot,
    selectedShelfId,
    onSelectShelf,
  };

  if (!snapshot) return base;

  const armStates = backendTick?.arm_states ?? [];
  return {
    ...base,
    agvs: agvsTo3D(agvs, backendTick),
    stations: usesSavedSceneLayout
      ? componentsToStations3D(sceneComponents)
      : snapshotToStations3D(snapshot),
    robotArms: usesSavedSceneLayout
      ? componentsToArms3D(sceneComponents, armStates)
      : snapshotToArms3D(snapshot),
    congestion: congestionTo3D(snapshot, backendTick),
    buffers: buffersTo3D(snapshot),
  };
}

/** 闂佽崵鍠愰悷杈╁緤妤ｅ啯鍊靛ù鐘差儏閹瑰爼鏌ｉ幋鐐嗘垿鎮甸鐐靛彄闁搞儴娉涙禍鐐烘煕濞嗗繘鍙勯柡浣哥Ч瀹曟悂鎯傜粚鏉ation run config 闂備礁鎲￠崝鏇㈠箠鎼达絿鐭堥柣銏犳啞閺?*/
export function extractScenarioSnapshot(
  config: Record<string, unknown> | undefined,
): ScenarioSnapshotData | undefined {
  return config?.scenario_snapshot as ScenarioSnapshotData | undefined;
}




