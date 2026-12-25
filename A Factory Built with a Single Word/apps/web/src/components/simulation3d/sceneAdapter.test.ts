import { describe, expect, it } from 'vitest';
import {
  agvsTo3D,
  buffersTo3D,
  componentsToArms3D,
  componentsToShelves3D,
  componentsToStations3D,
  congestionTo3D,
  mapSceneTo3D,
  snapshotToStations3D,
  warehouseShelfZonesTo3D,
  warehouseZonesTo3D,
} from '@/components/simulation3d/sceneAdapter';
import type { SimulationSnapshot } from '@/components/SimView3D/types';
import { ZoneType } from '@/components/SimView3D/digitalTwin';
import type { WarehouseConfig } from '@/components/SimView3D/digitalTwin';
import type { SimulationTickRead } from '@/api/dtos/backend';

const warehouseConfig: WarehouseConfig = {
  width: 1200,
  height: 800,
  ceilingHeight: 6,
  wallThickness: 0.2,
  columns: [],
  beams: [],
  zones: [
    { id: 'ZONE-A', name: 'A 区', color: '#3b82f6', type: ZoneType.HIGH_BAY_STORAGE, bounds: { x: 0, y: 0, w: 400, h: 800 } },
    { id: 'ZONE-B', name: 'B 区', color: '#10b981', type: ZoneType.PICK_ZONE, bounds: { x: 400, y: 0, w: 400, h: 800 } },
  ],
  shelfZones: [
    {
      zoneId: 'ZONE-A',
      name: '高位货架 A',
      type: 'high-bay' as const,
      position: { x: 0, y: 0 },
      dimensions: { w: 400, h: 800, d: 3 },
      aisles: [{
        aisleId: 'AISLE-1',
        zoneId: 'ZONE-A',
        levels: [
          { level: 1, height: 0.5, slots: [] },
          { level: 2, height: 1.5, slots: [] },
          { level: 3, height: 2.5, slots: [] },
        ],
        length: 400,
        width: 40,
      }],
    },
  ],
  roadNetwork: { nodes: new Map(), edges: new Map(), adjacency: new Map() },
  walls: [],
  doors: [],
  safetyAreas: [],
};

const snapshot: SimulationSnapshot = {
  currentTime: 0,
  agvs: [
    {
      id: 'AGV-1', name: 'AGV-01', position: { x: 100, y: 100 }, state: 'idle', battery: 85,
      route: [], remainingSeconds: 0, loadStatus: 'empty', speed: 0, isBlocked: false,
      completedTasks: 0, totalDistance: 0, type: 'tote_amr',
    },
  ],
  stations: [
    {
      id: 'st-1', name: 'P-01', type: 'pick' as const, position: { x: 300, y: 300 }, state: 'working',
      queueLength: 0, processingTime: 0, elapsedProcessing: 0, avgProcessingTime: 0, totalProcessed: 0,
    },
  ],
  chargers: [{ id: 'ch-1', name: 'C-01', position: { x: 600, y: 600 }, queue: [], chargingProgress: 0, remainingSeconds: 0 }],
  zones: [],
  arms: [{ id: 'arm-1', name: 'Arm-1', position: { x: 300, y: 280 }, state: 'idle', stationId: 'st-1' }],
  congestion: [{ x: 400, y: 400, radius: 50, intensity: 0.6, avgWaitSeconds: 5 }],
  buffers: [
    { id: 'buf-1', name: 'B-01', position: { x: 200, y: 200 }, w: 60, h: 40, type: 'inbound' as const, capacity: 10, currentCount: 0 },
  ],
  tasks: [],
  metrics: {
    completedTasks: 3, totalOrdersGenerated: 10, congestionScore: 0.3, averageWaitSeconds: 12,
    utilization: 0.5, activeChargers: 0, faultCount: 0,
  },
  timeline: [],
};

const emptyTick = null as unknown as SimulationTickRead;

describe('sceneAdapter — 后端数据 → 3D 渲染器转换', () => {
  it('warehouseZonesTo3D: 区域坐标转换保留原值', () => {
    const zones = warehouseZonesTo3D(warehouseConfig);
    expect(zones).toHaveLength(2);
    expect(zones[0]).toMatchObject({ x: 0, y: 0, w: 400, h: 800, label: 'A 区' });
  });

  it('warehouseShelfZonesTo3D: 货架按 aisle 展开', () => {
    const shelves = warehouseShelfZonesTo3D(warehouseConfig) ?? [];
    expect(shelves).toHaveLength(1);
    expect(shelves[0]?.id).toBe('AISLE-1');
    expect(shelves[0]?.levels).toBe(3);
  });

  it('componentsToShelves3D: 编辑器组件 → 3D 货架', () => {
    const shelves = componentsToShelves3D([
      { id: 's1', type: 'shelf', name: 'Rack-1', x: 10, y: 20, width: 100, height: 40, properties: { color: '#3b82f6', levels: 4 } },
    ]);
    expect(shelves?.[0]).toMatchObject({ id: 's1', x: 10, y: 20, w: 100, h: 40, levels: 4 });
  });

  it('componentsToStations3D: station 与 charger 都转为 3D 工位', () => {
    const stations = componentsToStations3D([
      { id: 'p1', type: 'station', name: 'P-01', x: 0, y: 0, width: 40, height: 40, properties: { station_type: 'pick' } },
      { id: 'c1', type: 'charger', name: 'C-01', x: 0, y: 0, width: 40, height: 40, properties: {} },
    ]);
    expect(stations).toHaveLength(2);
    expect(stations[0]?.type).toBe('pick');
    expect(stations[1]?.type).toBe('charge');
  });

  it('snapshotToStations3D: 快照工位 + 充电站', () => {
    const stations = snapshotToStations3D(snapshot);
    expect(stations).toHaveLength(2);
    expect(stations.find((s) => s.label === 'P-01')?.color).toBe('#22c55e');
  });

  it('componentsToArms3D: 机械臂状态来自 arm_states', () => {
    const arms = componentsToArms3D(
      [{ id: 'arm-1', type: 'arm', name: 'Arm', x: 0, y: 0, width: 10, height: 10, properties: {} }],
      [{ id: 'arm-1', state: 'working' }],
    );
    expect(arms?.[0]?.state).toBe('working');
  });

  it('agvsTo3D: AGV 字段完整映射', () => {
    const agvs = agvsTo3D(
      [{
        id: 'AGV-1', name: 'AGV-01', position: { x: 100, y: 100 }, state: 'charging', battery: 42,
        route: [], remainingSeconds: 0, loadStatus: 'empty', speed: 0, type: 'tote_amr',
        isBlocked: false, completedTasks: 0, totalDistance: 0,
      }],
      emptyTick,
    );
    expect(agvs[0]).toMatchObject({ id: 'AGV-1', battery: 42, state: 'charging', type: 'tote_amr' });
    expect(agvs[0].color).toBeTruthy();
  });

  it('congestionTo3D: 持久化拥堵 + live 等待机器人', () => {
    const congestion = congestionTo3D(snapshot, emptyTick);
    expect(congestion.length).toBeGreaterThanOrEqual(1);
    expect(congestion[0].radius).toBe(50);
  });

  it('buffersTo3D: 缓冲区位转换为左上角坐标', () => {
    const buffers = buffersTo3D(snapshot);
    expect(buffers?.[0]).toMatchObject({ id: 'buf-1', x: 170, y: 180, w: 60, h: 40 });
  });

  it('mapSceneTo3D: 无快照时返回空 AGV 且布局正确', () => {
    const props = mapSceneTo3D({
      warehouseConfig,
      snapshot: null,
      backendTick: null,
      agvs: [],
      sceneComponents: [],
      usesSavedSceneLayout: false,
      running: false,
      selectedRobotId: null,
      selectedShelfId: null,
    });
    expect(props.layout).toEqual({ width: 1200, height: 800 });
    expect(props.agvs).toEqual([]);
    expect(props.zones).toHaveLength(2);
    expect(props.height).toBeGreaterThanOrEqual(400);
  });

  it('mapSceneTo3D: 有快照时完整输出 AGV/工位/机械臂', () => {
    const props = mapSceneTo3D({
      warehouseConfig,
      snapshot,
      backendTick: null,
      agvs: snapshot.agvs,
      sceneComponents: [],
      usesSavedSceneLayout: false,
      running: true,
      selectedRobotId: null,
      selectedShelfId: null,
    });
    expect(props.agvs).toHaveLength(1);
    expect(props.stations).toHaveLength(2);
    expect(props.robotArms).toHaveLength(1);
    expect(props.running).toBe(true);
  });
});
