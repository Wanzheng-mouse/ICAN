import { describe, expect, it } from 'vitest';
import { computeRackCargoCounts, mapArmStateToAnimation } from './SimScene';
import { cargosToBeltCargos, componentsToConveyors3D } from '../simulation3d/sceneAdapter';

describe('mapArmStateToAnimation（后端业务状态 → 动画三态）', () => {
  it('工作状态全部映射为 working（机械臂真正动作的前提）', () => {
    for (const state of ['AGV_DOCKED', 'PRE_PICK', 'PICKING', 'LIFTING', 'TRANSFERRING', 'PLACING', 'VERIFYING', 'COMPLETED', 'RELEASING']) {
      expect(mapArmStateToAnimation(state)).toBe('working');
    }
  });

  it('空闲/等待/错误正确映射', () => {
    expect(mapArmStateToAnimation('IDLE')).toBe('idle');
    expect(mapArmStateToAnimation('WAITING_AGV')).toBe('idle');
    expect(mapArmStateToAnimation('HOME')).toBe('idle');
    expect(mapArmStateToAnimation('ERROR')).toBe('error');
    expect(mapArmStateToAnimation(undefined)).toBe('idle');
    expect(mapArmStateToAnimation('')).toBe('idle');
  });
});

describe('computeRackCargoCounts（货架视觉增减 - 唯一事实链 RackSlot.cargoIds）', () => {
  it('出库 Pickup 后 cargoIds 移除 → 货架数量减少', () => {
    const before: Record<string, { rack_id: string; cargo_ids: string[] }> = {
      'RACK-S01': { rack_id: 'RACK-01', cargo_ids: ['C1', 'C2', 'C3'] },
      'RACK-S02': { rack_id: 'RACK-01', cargo_ids: ['C4', 'C5'] },
      'RACK-S03': { rack_id: 'RACK-02', cargo_ids: ['C6'] },
    };
    const beforeCounts = computeRackCargoCounts(before, 2);
    expect(beforeCounts.get('RACK-01')).toBe(5);
    expect(beforeCounts.get('RACK-02')).toBe(1);

    // 出库 2 件：C3/C4 从货架移除（Pickup 完成）
    const after: Record<string, { rack_id: string; cargo_ids: string[] }> = {
      'RACK-S01': { rack_id: 'RACK-01', cargo_ids: ['C1', 'C2'] },
      'RACK-S02': { rack_id: 'RACK-01', cargo_ids: [] },
      'RACK-S03': { rack_id: 'RACK-02', cargo_ids: ['C6'] },
    };
    const afterCounts = computeRackCargoCounts(after, 2);
    expect(afterCounts.get('RACK-01')).toBe(2); // 5 → 2
    expect(afterCounts.get('RACK-02')).toBe(1);
  });

  it('入库 Putaway 后 cargoIds 增加 → 货架数量增加', () => {
    const before: Record<string, { rack_id: string; cargo_ids: string[] }> = {
      'RACK-S01': { rack_id: 'RACK-01', cargo_ids: ['C1', 'C2'] },
    };
    const beforeCounts = computeRackCargoCounts(before, 1);
    expect(beforeCounts.get('RACK-01')).toBe(2);

    // 入库 3 件上架（Putaway 完成）
    const after: Record<string, { rack_id: string; cargo_ids: string[] }> = {
      'RACK-S01': { rack_id: 'RACK-01', cargo_ids: ['C1', 'C2', 'C7', 'C8', 'C9'] },
    };
    const afterCounts = computeRackCargoCounts(after, 1);
    expect(afterCounts.get('RACK-01')).toBe(5); // 2 → 5
  });

  it('RACK-0N 序号 → shelf index 对齐（含缺失 rack）', () => {
    const slots: Record<string, { rack_id: string; cargo_ids: string[] }> = {
      'RACK-S01': { rack_id: 'RACK-01', cargo_ids: ['C1'] },
      'RACK-S02': { rack_id: 'RACK-03', cargo_ids: ['C2', 'C3'] },
    };
    const counts = computeRackCargoCounts(slots, 3);
    expect(counts.get('RACK-01')).toBe(1);
    expect(counts.get('RACK-02')).toBeUndefined(); // 无货物
    expect(counts.get('RACK-03')).toBe(2);
  });

  it('无 rack_slots（未初始化）→ 空结果（不报错）', () => {
    expect(computeRackCargoCounts(undefined, 2).size).toBe(0);
    expect(computeRackCargoCounts({}, 2).size).toBe(0);
  });
});

describe('componentsToConveyors3D（传送带与收/发货台零间隙对接）', () => {
  it('自动桥接 70~80px 间隙并对齐中心线 Y', () => {
    const comps = [
      { id: 'sort', type: 'station', x: 760, y: 760, width: 210, height: 70 },
      { id: 'out-conv', type: 'conveyor', x: 1040, y: 760, width: 380, height: 36 },
      { id: 'outbound', type: 'station', x: 1500, y: 760, width: 220, height: 70 },
    ];
    const belts = componentsToConveyors3D(comps) ?? [];
    expect(belts).toHaveLength(1);
    const belt = belts[0];
    const leftEdge = belt.x - belt.length / 2;
    const rightEdge = belt.x + belt.length / 2;
    expect(leftEdge).toBeLessThanOrEqual(970); // flush into sort dock (x2=970)
    expect(rightEdge).toBeGreaterThanOrEqual(1500); // flush into shipping dock (x1=1500)
    expect(belt.y).toBe(795); // aligned to station centerline cy=795
  });
});

describe('cargosToBeltCargos（传送带货物均匀分布不堆叠）', () => {
  it('多件货物沿传送带散开而非全部堆在 0.5', () => {
    const cargos = [
      { id: 'C1', holder_type: 'CONVEYOR', holder_id: 'cv1' },
      { id: 'C2', holder_type: 'CONVEYOR', holder_id: 'cv1' },
      { id: 'C3', holder_type: 'CONVEYOR', holder_id: 'cv1' },
    ] as unknown as Parameters<typeof cargosToBeltCargos>[0];
    const tick = { conveyors: [{ id: 'cv1' }] } as unknown as Parameters<typeof cargosToBeltCargos>[1];
    const items = cargosToBeltCargos(cargos, tick) ?? [];
    expect(items).toHaveLength(3);
    const positions = items.map((i) => i.position);
    expect(new Set(positions).size).toBe(3);
    expect(Math.max(...positions) - Math.min(...positions)).toBeGreaterThan(0.4);
  });
});
