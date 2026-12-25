import type * as THREE from 'three';
import {
  ANIMATION_SEQUENCE,
  PHASE_DURATIONS,
  PHASE_TO_POSE,
  ROBOT_JOINT_CONFIG,
  ROBOT_JOINT_KEYS,
  ROBOT_POSES,
  clampJoint,
  type RobotJointPose,
} from './robotArmPoses';

/**
 * 鏈烘鑷傚叧鑺傚姩鐢绘帶鍒跺櫒锛堢浉浣嶉┍鍔紝鍙栦唬鏃х殑 GSAP 鏃犻檺寰幆鍔ㄧ敾锛夈€? *
 * 鑱岃矗鍒嗙锛? * - RobotArmModel锛坥bjects/RobotArm.ts锛夎礋璐ｅ缓妯′笌娓叉煋
 * - 鏈帶鍒跺櫒璐熻矗锛歋imulation State 鈫?Animation Phase 鈫?Joint Target 鈫?骞虫粦鎻掑€? *
 * 鍏抽敭璁捐锛? * - 鍏宠妭 ref 鍙煡鎵句竴娆★紝涓嶆瘡甯?getObjectByName
 * - 鍏宠妭瑙掑害鐩存帴鍐欏叆 THREE Object锛屼笉缁忚繃 React setState
 * - 鍙湪鐘舵€佽穬杩侊紙idle 鈫?working锛夋椂鍚姩涓€娆″簭鍒楋紱杩炵画 tick 涓嶉噸缃? * - 鏃犱换鍔℃椂淇濇寔 HOME锛堢姝㈡棤闄愬惊鐜憜鍔級
 * - 姣忎釜鏈烘鑷傚疄渚嬬嫭绔嬶紙澶氳噦浜掍笉褰卞搷锛? */
export class ArmAnimator {
  private readonly arm: THREE.Group;
  private joints: Record<string, THREE.Object3D | null> = {};
  private current: RobotJointPose = { j1: 0, j2: 0, j3: 0, j4: 0, j6: 0 };

  /** 鏈烘鑷傛ā鍨嬫牴鑺傜偣锛堜緵 cargo 瑙嗚鎸傝浇锛?*/
  getArmGroup(): THREE.Group {
    return this.arm;
  }

  /** J6 鏈鎵ц鍣紙gripper 鎸傜偣锛夛細cargo 瑙嗚 attach 鍒版澶?*/
  getGripper(): THREE.Object3D | null {
    const j6 = this.arm.getObjectByName('arm-J6');
    return j6 ?? null;
  }

  private target: RobotJointPose = { j1: 0, j2: 0, j3: 0, j4: 0, j6: 0 };
  private phaseIndex = 0;
  private phaseElapsed = 0;
  private running = false;
  private simState: 'idle' | 'working' | 'error' = 'idle';
  private currentPhase = 'HOME';
  private lastDrivenState: 'idle' | 'working' | 'error' | null = null;
  private lastPhase: string | undefined;
  private pickYawOverride: number | null = null;
  private placeYawOverride: number | null = null;

  /** 按真实 Workcell 几何夹角对齐 J1 取放货朝向（radians，自动经过关节限位）。 */
  setDockTransferAngles(pickYawRad: number, placeYawRad: number): void {
    this.pickYawOverride = Number.isFinite(pickYawRad) ? clampJoint('j1', pickYawRad) : null;
    this.placeYawOverride = Number.isFinite(placeYawRad) ? clampJoint('j1', placeYawRad) : null;
  }

  private resolvePose(poseName: string): RobotJointPose {
    const base = ROBOT_POSES[poseName] ?? ROBOT_POSES.HOME;
    if (this.pickYawOverride !== null && (poseName === 'PRE_PICK' || poseName === 'PICK' || poseName === 'LIFT')) {
      return { ...base, j1: this.pickYawOverride };
    }
    if (this.placeYawOverride !== null && (poseName === 'TRANSFER' || poseName === 'PLACE')) {
      return { ...base, j1: this.placeYawOverride };
    }
    return base;
  }

  constructor(arm: THREE.Group, private readonly armId = 'ARM') {
    this.arm = arm;
    this.initJoints();
    // 鍒濆鍥?HOME
    this.applyPose(ROBOT_POSES.HOME);
  }

  private debug(...args: unknown[]): void {
    if (import.meta.env.PROD) return;
    // eslint-disable-next-line no-console
    console.log(`[RobotAnimation] ${this.armId}`, ...args);
  }

  private initJoints(): void {
    for (const key of ROBOT_JOINT_KEYS) {
      const cfg = ROBOT_JOINT_CONFIG[key];
      this.joints[key] = this.arm.getObjectByName(cfg.node) ?? null;
      if (!import.meta.env.PROD && !this.joints[key]) {
        // eslint-disable-next-line no-console
        console.warn(`[RobotArm] joint node not found: ${cfg.node}`);
      }
    }
  }

  private applyPose(pose: RobotJointPose): void {
    for (const key of ROBOT_JOINT_KEYS) {
      const joint = this.joints[key];
      if (!joint) continue;
      const cfg = ROBOT_JOINT_CONFIG[key];
      joint.rotation[cfg.axis] = clampJoint(key, pose[key]);
    }
    this.current = { ...pose };
    this.target = { ...pose };
  }

  /**
   * 鐢卞閮紙SimScene animate 寰幆锛夋瘡甯ц皟鐢ㄣ€?   * delta 宸蹭箻浠ヤ豢鐪熼€熷害銆?   */
  update(delta: number): void {
    if (!this.running) return;

    this.phaseElapsed += delta;
    const duration = PHASE_DURATIONS[this.currentPhase] ?? 0.6;

    if (this.phaseElapsed >= duration) {
      // 鐩镐綅瀹屾垚 鈫?杩涘叆涓嬩竴鐩镐綅
      this.phaseElapsed = 0;
      this.phaseIndex += 1;
      if (this.phaseIndex >= ANIMATION_SEQUENCE.length) {
        // Sequence completed: return to a safe home pose and stop.
        this.running = false;
        this.applyPose(ROBOT_POSES.HOME);
        this.currentPhase = 'HOME';
        this.debug('sequence complete 鈫?HOME');
        return;
      }
      this.currentPhase = ANIMATION_SEQUENCE[this.phaseIndex];
      this.target = { ...this.resolvePose(this.currentPhase) };
      this.debug(`${ANIMATION_SEQUENCE[this.phaseIndex - 1]} completed 鈫?${this.currentPhase} started`);
    }

    // 骞虫粦鎻掑€硷紙damp 淇濊瘉閫熷害鐙珛浜庡抚鐜囷級
    const alpha = 1 - Math.exp(-8 * delta);
    for (const key of ROBOT_JOINT_KEYS) {
      const joint = this.joints[key];
      if (!joint) continue;
      const cfg = ROBOT_JOINT_CONFIG[key];
      const next = this.current[key] + (this.target[key] - this.current[key]) * alpha;
      this.current[key] = next;
      joint.rotation[cfg.axis] = next;
    }
  }

  /**
   * 鍚屾浠跨湡鐘舵€併€備粎鍦ㄧ姸鎬佽穬杩佹椂鍚姩涓€娆″簭鍒楋紱
   * 杩炵画鏀跺埌鐩稿悓鐘舵€侊紙濡傛瘡 tick 閮藉彂 UNLOADING锛変笉浼氶噸缃姩鐢汇€?   * working 鏈熼棿鐩镐綅鍙樺寲锛圥ICKING鈫扡IFTING锛変細鎺ㄨ繘鍒板搴斾綅濮裤€?   */
  syncState(state: 'idle' | 'working' | 'error', phase?: string, progress?: number): void {
    const normalized = state;
    const sameState = normalized === this.lastDrivenState;
    const phaseChanged = this.lastPhase !== phase;
    this.lastPhase = phase;

    if (sameState && normalized === 'working' && !phaseChanged) {
      if (typeof progress === 'number') this.seekPhase(phase, progress);
      return;
    }
    if (sameState && normalized !== 'working') return;

    this.lastDrivenState = normalized;
    this.simState = normalized;
    if (normalized === 'working') {
      this.seekPhase(phase, progress);
      this.running = true;
    } else if (normalized === 'error') {
      this.running = false;
      this.applyPose(ROBOT_POSES.HOME);
      this.currentPhase = 'HOME';
    } else {
      this.running = false;
      this.applyPose(ROBOT_POSES.HOME);
      this.currentPhase = 'HOME';
    }
  }

  /** Position joints at the authoritative backend phase/progress. */
  private seekPhase(phase?: string, progress?: number): void {
    const poseName = PHASE_TO_POSE[phase ?? ''] ?? ANIMATION_SEQUENCE[0];
    const startIdx = ANIMATION_SEQUENCE.indexOf(poseName as typeof ANIMATION_SEQUENCE[number]);
    this.phaseIndex = startIdx >= 0 ? startIdx : 0;
    this.currentPhase = ANIMATION_SEQUENCE[this.phaseIndex];
    const hasProgress = typeof progress === 'number' && Number.isFinite(progress);
    const ratio = hasProgress ? Math.max(0, Math.min(1, Number(progress))) : 0;
    const from = hasProgress && this.phaseIndex > 0
      ? this.resolvePose(ANIMATION_SEQUENCE[this.phaseIndex - 1])
      : ROBOT_POSES.HOME;
    const to = this.resolvePose(this.currentPhase);
    this.phaseElapsed = (PHASE_DURATIONS[this.currentPhase] ?? 0.6) * ratio;
    for (const key of ROBOT_JOINT_KEYS) {
      const joint = this.joints[key];
      const value = from[key] + (to[key] - from[key]) * ratio;
      this.current[key] = value;
      this.target[key] = to[key];
      if (joint) {
        const cfg = ROBOT_JOINT_CONFIG[key];
        joint.rotation[cfg.axis] = clampJoint(key, value);
      }
    }
  }
  reset(): void {
    this.running = false;
    this.phaseIndex = 0;
    this.phaseElapsed = 0;
    this.currentPhase = 'HOME';
    this.lastDrivenState = null;
    this.lastPhase = undefined;
    this.simState = 'idle';
    this.applyPose(ROBOT_POSES.HOME);
  }

  /** 褰撳墠鍔ㄧ敾鐩镐綅锛堣皟璇曠敤锛?*/
  getPhase(): string {
    return this.currentPhase;
  }

  getRunning(): boolean {
    return this.running;
  }

  /** 鍏宠妭褰撳墠瑙掑害锛堣皟璇曠敤锛屽崟浣?radians锛?*/
  getJointAngles(): Record<string, number> {
    return { ...this.current };
  }

  dispose(): void {
    this.running = false;
    this.joints = {};
  }
}
