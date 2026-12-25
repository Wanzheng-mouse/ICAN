/**
 * robotArmPoses.ts — 机械臂关节位姿定义
 *
 * 所有角度使用 radians（Three.js 旋转必须用弧度）。
 * 关节轴：
 *   J1 — Y（底座旋转）
 *   J2 — Z（肩部俯仰）
 *   J3 — Z（肘部俯仰）
 *   J4 — Z（前臂）
 *   J6 — Z（腕部）
 *
 * 位姿由后端相位（HOME/PRE_PICK/PICK/LIFT/TRANSFER/PLACE/RETRACT）映射，
 * 每个相位对应一组关节目标角。动画控制器在相邻位姿间平滑插值。
 */

export interface RobotJointPose {
  j1: number;
  j2: number;
  j3: number;
  j4: number;
  j6: number;
}

export interface JointConfig {
  node: string;
  axis: 'x' | 'y' | 'z';
  min: number;
  max: number;
}

/** 关节配置：节点名 + 旋转轴 + 运动范围（radians） */
export const ROBOT_JOINT_CONFIG: Record<string, JointConfig> = {
  j1: { node: 'arm-J1', axis: 'y', min: -Math.PI, max: Math.PI },
  j2: { node: 'arm-J2', axis: 'z', min: -1.2, max: 1.2 },
  j3: { node: 'arm-J3', axis: 'z', min: -1.2, max: 1.2 },
  j4: { node: 'arm-J4', axis: 'z', min: -1.0, max: 1.0 },
  j6: { node: 'arm-J6', axis: 'z', min: -1.0, max: 1.0 },
};

export const ROBOT_JOINT_KEYS = ['j1', 'j2', 'j3', 'j4', 'j6'] as const;

/** 关键位姿（radians）。数值经人工调整，保证动作幅度肉眼可见。 */
export const ROBOT_POSES: Record<string, RobotJointPose> = {
  HOME:          { j1: 0.0,  j2: 0.0,  j3: 0.0,  j4: 0.0,  j6: 0.0 },
  APPROACH_AGV:  { j1: 0.6,  j2: 0.28, j3: -0.42, j4: 0.18, j6: 0.0 },
  PRE_PICK:      { j1: 0.6,  j2: -0.42, j3: -0.78, j4: 0.52, j6: 0.0 },
  PICK:          { j1: 0.6,  j2: -0.62, j3: -0.95, j4: 0.78, j6: 0.0 },
  LIFT:          { j1: 0.6,  j2: -0.2, j3: -0.55, j4: 0.42, j6: 0.0 },
  TRANSFER:      { j1: -0.85, j2: -0.18, j3: -0.5, j4: 0.38, j6: 0.0 },
  PLACE:         { j1: -0.85, j2: -0.55, j3: -0.88, j4: 0.68, j6: 0.0 },
  RETRACT:       { j1: -0.85, j2: -0.2, j3: -0.42, j4: 0.25, j6: 0.0 },
};

/** 后端 phase → 动画位姿名 */
export const PHASE_TO_POSE: Record<string, string> = {
  HOME: 'HOME',
  IDLE: 'HOME',
  WAITING_AGV: 'HOME',
  AGV_DOCKED: 'APPROACH_AGV',
  PRE_PICK: 'PRE_PICK',
  PICKING: 'PICK',
  LIFTING: 'LIFT',
  TRANSFERRING: 'TRANSFER',
  PLACING: 'PLACE',
  VERIFYING: 'PLACE',
  COMPLETED: 'PLACE',
  RELEASING: 'RETRACT',
  ERROR: 'HOME',
};

/** 动画相位序列（一次下料完整动作） */
export const ANIMATION_SEQUENCE = [
  'APPROACH_AGV',
  'PRE_PICK',
  'PICK',
  'LIFT',
  'TRANSFER',
  'PLACE',
  'RETRACT',
  'HOME',
] as const;

/** 每相位持续时间（秒） */
export const PHASE_DURATIONS: Record<string, number> = {
  APPROACH_AGV: 0.8,
  PRE_PICK: 0.6,
  PICK: 0.5,
  LIFT: 0.6,
  TRANSFER: 1.2,
  PLACE: 0.6,
  RETRACT: 0.7,
  HOME: 0.4,
};

export function degToRad(deg: number): number {
  return (deg * Math.PI) / 180;
}

export function clampJoint(key: keyof RobotJointPose, value: number): number {
  const cfg = ROBOT_JOINT_CONFIG[key];
  return Math.max(cfg.min, Math.min(cfg.max, value));
}
