import { describe, expect, it } from 'vitest';
import type * as THREE from 'three';
import { createRobotArm } from '@/components/SimView3D/objects/RobotArm';
import { ArmAnimator } from '@/components/SimView3D/animation/ArmAnimator';
import {
  PHASE_TO_POSE,
  ROBOT_POSES,
  clampJoint,
} from '@/components/SimView3D/animation/robotArmPoses';

function makeArm() {
  const arm = createRobotArm();
  return { arm, animator: new ArmAnimator(arm) };
}

function jointAngle(arm: THREE.Object3D, name: string, axis: 'x' | 'y' | 'z') {
  const joint = arm.getObjectByName(name);
  if (!joint) throw new Error(`joint ${name} not found`);
  return joint.rotation[axis];
}

describe('机械臂关节动画控制器', () => {
  it('CASE 1: IDLE 时机械臂保持 HOME（所有关节 0）', () => {
    const { arm, animator } = makeArm();
    animator.syncState('idle');
    expect(jointAngle(arm, 'arm-J1', 'y')).toBeCloseTo(0, 5);
    expect(jointAngle(arm, 'arm-J2', 'z')).toBeCloseTo(0, 5);
    expect(jointAngle(arm, 'arm-J3', 'z')).toBeCloseTo(0, 5);
    expect(animator.getRunning()).toBe(false);
  });

  it('CASE 2: UNLOADING 时机械臂离开 HOME', () => {
    const { arm, animator } = makeArm();
    animator.syncState('working', 'PRE_PICK');
    expect(animator.getRunning()).toBe(true);
    // 推进若干帧后 J1 应偏离 0
    for (let i = 0; i < 10; i++) animator.update(0.1);
    expect(jointAngle(arm, 'arm-J1', 'y')).not.toBeCloseTo(0, 1);
  });

  it('CASE 3: 相位 → 位姿映射正确', () => {
    expect(PHASE_TO_POSE['PICKING']).toBe('PICK');
    expect(PHASE_TO_POSE['TRANSFERRING']).toBe('TRANSFER');
    expect(PHASE_TO_POSE['PLACING']).toBe('PLACE');
    expect(PHASE_TO_POSE['IDLE']).toBe('HOME');
    expect(PHASE_TO_POSE['ERROR']).toBe('HOME');
  });

  it('CASE 4: PICK 位姿中 J2/J3 明显变化（末端靠近取货点）', () => {
    const pick = ROBOT_POSES['PICK'];
    expect(pick.j2).toBeLessThan(-0.5);
    expect(pick.j3).toBeLessThan(-0.8);
    expect(pick.j4).toBeGreaterThan(0.6);
  });

  it('CASE 5-6: 序列推进后关节持续变化（平滑插值）', () => {
    const { arm, animator } = makeArm();
    animator.syncState('working', 'PRE_PICK');
    const snapshots: number[] = [];
    for (let i = 0; i < 40; i++) {
      animator.update(0.1);
      snapshots.push(jointAngle(arm, 'arm-J1', 'y'));
    }
    // J1 应该多次改变（接近/离开），且变化是渐进的
    const unique = new Set(snapshots.map((v) => v.toFixed(3)));
    expect(unique.size).toBeGreaterThan(5);
  });

  it('CASE 7: TRANSFER 时 J1 明显旋转', () => {
    const transfer = ROBOT_POSES['TRANSFER'];
    expect(Math.abs(transfer.j1)).toBeGreaterThan(0.6);
  });

  it('CASE 8-9: 序列最终回到 HOME', () => {
    const { arm, animator } = makeArm();
    animator.syncState('working', 'PRE_PICK');
    // 跑完全部相位（总时长约 5.5s）
    for (let i = 0; i < 120; i++) animator.update(0.1);
    expect(animator.getRunning()).toBe(false);
    expect(animator.getPhase()).toBe('HOME');
    expect(jointAngle(arm, 'arm-J1', 'y')).toBeCloseTo(0, 2);
  });

  it('CASE 10-11: 多机械臂独立 — ARM01 动，ARM02 保持 HOME', () => {
    const arm1 = makeArm();
    const arm2 = makeArm();
    arm1.animator.syncState('working', 'PRE_PICK');
    arm2.animator.syncState('idle');
    for (let i = 0; i < 20; i++) {
      arm1.animator.update(0.1);
      arm2.animator.update(0.1);
    }
    expect(jointAngle(arm1.arm, 'arm-J1', 'y')).not.toBeCloseTo(0, 1);
    expect(jointAngle(arm2.arm, 'arm-J1', 'y')).toBeCloseTo(0, 5);
  });

  it('CASE 12: 连续 syncState 相同状态不重置动画（防每 tick 重启）', () => {
    const { arm, animator } = makeArm();
    animator.syncState('working', 'PRE_PICK');
    for (let i = 0; i < 5; i++) animator.update(0.1);
    const angleBefore = jointAngle(arm, 'arm-J1', 'y');
    // 模拟连续 WebSocket tick 重复发送相同状态
    for (let i = 0; i < 5; i++) {
      animator.syncState('working', 'PRE_PICK');
      animator.update(0.1);
    }
    const angleAfter = jointAngle(arm, 'arm-J1', 'y');
    // 动画持续推进（未回到起始点）
    expect(Math.abs(angleAfter - angleBefore)).toBeGreaterThan(0.001);
    expect(animator.getRunning()).toBe(true);
  });

  it('CASE 13: ERROR → 回到安全 HOME', () => {
    const { arm, animator } = makeArm();
    animator.syncState('working', 'PICK');
    for (let i = 0; i < 10; i++) animator.update(0.1);
    animator.syncState('error');
    expect(animator.getRunning()).toBe(false);
    expect(jointAngle(arm, 'arm-J1', 'y')).toBeCloseTo(0, 2);
  });

  it('CASE 14: reset 后回 HOME', () => {
    const { arm, animator } = makeArm();
    animator.syncState('working', 'TRANSFER');
    for (let i = 0; i < 10; i++) animator.update(0.1);
    animator.reset();
    expect(jointAngle(arm, 'arm-J1', 'y')).toBeCloseTo(0, 2);
    expect(animator.getRunning()).toBe(false);
  });

  it('CASE 15: 关节角度 clamp 到限制内', () => {
    expect(clampJoint('j2', 10)).toBe(1.2);
    expect(clampJoint('j2', -10)).toBe(-1.2);
    expect(clampJoint('j2', 0.5)).toBe(0.5);
  });

  it('CASE 16: 关节节点存在（模型已关节化）', () => {
    const { arm } = makeArm();
    for (const name of ['arm-J1', 'arm-J2', 'arm-J3', 'arm-J4', 'arm-J6']) {
      expect(arm.getObjectByName(name)).toBeTruthy();
    }
  });

  it('CASE 17: 仿真速度 2x 时动画推进更快', () => {
    const a1 = makeArm();
    const a2 = makeArm();
    a1.animator.syncState('working', 'PRE_PICK');
    a2.animator.syncState('working', 'PRE_PICK');
    for (let i = 0; i < 10; i++) {
      a1.animator.update(0.1 * 2); // 2x
      a2.animator.update(0.1);     // 1x
    }
    const j1a = jointAngle(a1.arm, 'arm-J1', 'y');
    const j1b = jointAngle(a2.arm, 'arm-J1', 'y');
    expect(Math.abs(j1a)).toBeGreaterThan(Math.abs(j1b));
  });

  it('CASE 18: working 期间相位变化（PICKING→TRANSFERRING）推进到位姿', () => {
    const { arm, animator } = makeArm();
    animator.syncState('working', 'PICKING');
    for (let i = 0; i < 10; i++) animator.update(0.1);
    // 后端相位推进 → TRANSFERRING
    animator.syncState('working', 'TRANSFERRING');
    for (let i = 0; i < 10; i++) animator.update(0.1);
    // J1 应旋转到 TRANSFER 位姿（负向大角度）
    expect(jointAngle(arm, 'arm-J1', 'y')).toBeLessThan(-0.3);
  });
});
