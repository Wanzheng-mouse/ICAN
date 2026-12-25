import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { CSS2DObject, CSS2DRenderer } from 'three/examples/jsm/renderers/CSS2DRenderer.js';
import gsap from 'gsap';
import { createFloor, createZone } from './objects/Floor';
import { createPathLine } from './objects/PathLine';
import { createShelf } from './objects/Shelf';
import { createAGVByType, setAGVState, updateFaultFlash } from './objects/AGV';
import { createStation, createCongestion, createBufferZone } from './objects/Station';
import { createRobotArm } from './objects/RobotArm';
import { createConveyor, createStackerCrane } from './objects/Shelf';
import { createCargo } from './objects/Cargo';
import { ArmAnimator } from './animation/ArmAnimator';
import { WarehouseTransform } from './WarehouseTransform';
import {
  cloneWarehouseModel,
  onModelsReady,
  preloadWarehouseModels,
  type ModelKey,
} from './modelLoader';
import type { SimView3DProps } from './types';
import type { AgvState } from './types';
import { AGV_STATE_COLORS, AGV_STATE_GLOW, AGV_PATH_STRATEGY_COLORS } from './types';
import type { WallSegment, Door } from './digitalTwin';
import { WallType, DoorType } from './digitalTwin';

const VIEW_PADDING = 1.1;

/**
 * 缁绢垰鍤遍弫甯窗閸氬海顏?RobotArm 娑撴艾濮熼悩鑸碘偓浣告倳 閳?閸斻劎鏁炬稉澶嬧偓渚婄礄idle/working/error閿涘鈧?
 * 閸氬海顏潏鎾冲毉 AGV_DOCKED/PRE_PICK/PICKING/LIFTING/TRANSFERRING/PLACING/VERIFYING/
 * COMPLETED/RELEASING 缁涘绗熼崝锛勫Ц閹緤绱盇rmAnimator 閸欘亝绉风拹?idle/working/error閵?
 * 閻樿埖鈧礁鎮曟稉宥呭爱闁板秳绱扮拋?syncState 鐠?idle 閸掑棙鏁?閳?閺堢儤顫懛鍌涙娑撳秴濮╂担婧库偓?
 */
export function mapArmStateToAnimation(raw: string | undefined): 'idle' | 'working' | 'error' {
  if (!raw) return 'idle';
  const s = raw.toUpperCase();
  if (s === 'ERROR') return 'error';
  if (s === 'IDLE' || s === 'WAITING_AGV' || s === 'HOME') return 'idle';
  return 'working';
}


/**
 * 缁绢垰鍤遍弫甯窗RackSlot.cargoIds 閳?濮ｅ繐褰寸拹褎鐏﹂惃?cargo 閺佷即鍣洪敍鍦CK-01 閳?shelf index 0閿涘鈧?
 * 閸戝搫绨?Pickup 缁夊娅?cargoIds 閳?閺佷即鍣洪崙蹇撶毌閿涙稑鍙嗘惔?Putaway 婢х偛濮?閳?閺佷即鍣烘晶鐐插閵?
 * 娓?syncRackCargos 娴ｈ法鏁ら敍灞借嫙閻欘剛鐝涢崡鏇炲帗濞村鐦敍鍫ｆ彛閺嬫儼顫嬬憴澶婎杻閸戝繘鐛欑拠渚婄礆閵?
 */
export function computeRackCargoCounts(
  slots: Record<string, { rack_id?: string; cargo_ids?: string[] }> | undefined,
  shelfCount: number,
): Map<string, number> {
  const perRack = new Map<string, number>();
  if (!slots) return perRack;
  Object.values(slots).forEach((slot) => {
    const rackId = slot.rack_id || 'RACK-01';
    perRack.set(rackId, (perRack.get(rackId) ?? 0) + (slot.cargo_ids?.length ?? 0));
  });
  // 閸欘亙绻氶悾娆愭箒鐎电懓绨茬拹褎鐏﹂惃?rack閿涘牏宸辨径杈╂畱 rack 閻㈠彉绗呮稉鈧崣鎷屾彛閺嬭埖澹欓幒銉礆
  const result = new Map<string, number>();
  for (let i = 0; i < shelfCount; i += 1) {
    const rackId = `RACK-${String(i + 1).padStart(2, '0')}`;
    if (perRack.has(rackId)) {
      result.set(rackId, perRack.get(rackId) ?? 0);
    }
  }
  return result;
}

interface RouteEntry {
  line: THREE.Line;
  signature: string;
}

interface ArmEntry {
  animator: ArmAnimator;
  state: 'idle' | 'working' | 'error';
  phase?: string;
  progress?: number;
}

/**
 * Enhanced Three.js rendering scene for the Digital Twin warehouse.
 * Renders walls, doors, zones, safety areas, road network, shelves, stations, arms, and AGVs.
 */
export class SimScene {
  private readonly renderer: THREE.WebGLRenderer;
  private readonly labelRenderer: CSS2DRenderer;
  private readonly scene = new THREE.Scene();
  private readonly camera: THREE.OrthographicCamera;
  private readonly controls: OrbitControls;
  private readonly staticRoot = new THREE.Group();
  private readonly routeRoot = new THREE.Group();
  private readonly robotRoot = new THREE.Group();
  private readonly congestionRoot = new THREE.Group();
  private readonly stationBadgeRoot = new THREE.Group();
  private readonly bufferRoot = new THREE.Group();
  private readonly labelRoot = new THREE.Group();
  private readonly wallRoot = new THREE.Group();
  private readonly doorRoot = new THREE.Group();
  private readonly safetyRoot = new THREE.Group();
  private readonly roadRoot = new THREE.Group();
  private readonly raycaster = new THREE.Raycaster();
  private readonly mouse = new THREE.Vector2();
  private readonly clock = new THREE.Clock();
  private readonly agvMap = new Map<string, THREE.Group>();
  private readonly routeMap = new Map<string, RouteEntry>();
  private readonly armMap = new Map<string, ArmEntry>();
  private readonly congestionMeshes: THREE.Mesh[] = [];
  private readonly agvLabelMap = new Map<string, CSS2DObject>();
  private readonly batteryLabelMap = new Map<string, CSS2DObject>();
  private readonly shelfList: THREE.Group[] = [];
  private rackCargoSignature = '';
  private beltCargoRoot = new THREE.Group();
  private beltCargoSignature = '';
  private readonly bufferStackRoot = new THREE.Group();
  private bufferStackSignature = '';
  private readonly conveyorObjects = new Map<string, THREE.Group>();
  private inboundBufferLabel: CSS2DObject | null = null;
  private outboundBufferLabel: CSS2DObject | null = null;
  /** armId 閳?瑜版挸澧犵憴鍡氼潕閹舵挸褰囬惃?cargo mesh閿涘湧ICK閳墾LACE 閺堢喖妫?attach 閸?gripper閿?*/
  private readonly armGrippedCargo = new Map<string, THREE.Object3D>();

  private transform: WarehouseTransform;
  private props: SimView3DProps;
  /** 娴犺法婀￠柅鐔峰閸婂秶宸奸敍鍫濆З閻㈢粯瀵滃銈呭闁噦绱?*/
  private simulationSpeed = 1;
  private worldW = 14;
  private worldH = 10;
  private camTarget = new THREE.Vector3(7, 0, 5);
  private animId = 0;
  private staticSignature = '';
  private congestionSignature = '';
  private stationBadgeSignature = '';
  private bufferSignature = '';
  private wallSignature = '';
  private safetySignature = '';
  private roadSignature = '';
  private hoveredRobotId: string | null = null;
  private lastFocusedRobotId: string | null = null;
  private entranceTL: gsap.core.Timeline | null = null;
  private lastSnapshotTime = 0;
  private statsFrameCount = 0;
  private statsFrameTime = 0;
  private statsEmitElapsed = 0;
  private envRT: THREE.WebGLRenderTarget | null = null;
  private pmremGenerator: THREE.PMREMGenerator | null = null;
  private unsubModelsReady: (() => void) | null = null;

  constructor(
    private readonly container: HTMLElement,
    props: SimView3DProps,
  ) {
    this.props = props;
    const layoutAspect = Math.max(0.75, Math.min(2.5, props.layout.width / Math.max(props.layout.height, 1)));
    // 世界尺寸随场景面积缩放（大仓库 → 更大世界，通道/设备比例不被过度压缩）：
    // 基准 1200×1000 画布 → ~11；6000㎡ 大场景 → 上限 20
    const sceneArea = Math.max(1, props.layout.width * props.layout.height);
    this.worldW = Math.max(10, Math.min(20, Math.sqrt(sceneArea) / 100));
    this.worldH = Math.max(8, Math.min(16, this.worldW / layoutAspect));
    this.transform = new WarehouseTransform(props.layout, this.worldW, this.worldH);

    this.scene.background = new THREE.Color('#1e1915');
    this.scene.fog = new THREE.Fog('#1e1915', 16, 36);
    this.scene.add(
      this.staticRoot,
      this.routeRoot,
      this.robotRoot,
      this.congestionRoot,
      this.stationBadgeRoot,
      this.bufferRoot,
      this.bufferStackRoot,
      this.beltCargoRoot,
      this.labelRoot,
      this.wallRoot,
      this.doorRoot,
      this.safetyRoot,
      this.roadRoot,
    );

    const aspect = (props.width ?? 800) / (props.height ?? 520);
    const viewSize = Math.max(this.worldH + VIEW_PADDING * 2, (this.worldW + VIEW_PADDING * 2) / aspect);
    this.camera = new THREE.OrthographicCamera(
      (-viewSize * aspect) / 2,
      (viewSize * aspect) / 2,
      viewSize / 2,
      -viewSize / 2,
      0.1,
      100,
    );
    this.camera.position.set(this.worldW / 2, 14, this.worldH / 2 + 4.8);
    this.camera.lookAt(this.worldW / 2, 0, this.worldH / 2);

    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.setSize(props.width ?? 800, props.height ?? 520);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.08;
    // Studio PMREM environment map so brushed metals, chrome pistons & glossy visors reflect real light
    try {
      this.pmremGenerator = new THREE.PMREMGenerator(this.renderer);
      this.pmremGenerator.compileEquirectangularShader();
      const envScene = new RoomEnvironment();
      this.envRT = this.pmremGenerator.fromScene(envScene, 0.04);
      this.scene.environment = this.envRT.texture;
      envScene.dispose();
    } catch {
      // Fallback to direct lighting only if WebGL environment compilation fails
    }
    this.container.appendChild(this.renderer.domElement);

    this.labelRenderer = new CSS2DRenderer();
    this.labelRenderer.setSize(props.width ?? 800, props.height ?? 520);
    Object.assign(this.labelRenderer.domElement.style, {
      position: 'absolute',
      top: '0',
      left: '0',
      pointerEvents: 'none',
      // Never clip labels at the renderer edge 閳?the parent canvas already
      // masks the WebGL surface; letting labels overflow keeps text whole.
      overflow: 'visible',
    });
    this.container.appendChild(this.labelRenderer.domElement);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.08;
    this.controls.enablePan = false;
    this.controls.minZoom = 0.8;
    this.controls.maxZoom = 2.2;
    this.controls.minPolarAngle = Math.PI / 10;
    this.controls.maxPolarAngle = Math.PI / 2.05;
    this.controls.minAzimuthAngle = -0.9;
    this.controls.maxAzimuthAngle = 0.9;
    this.controls.target.set(this.worldW / 2, 0, this.worldH / 2);
    this.controls.update();

    this.addLights();
    void preloadWarehouseModels();
    this.unsubModelsReady = onModelsReady(() => {
      // Upgrade static equipment & existing AGVs to the loaded Blender GLB models seamlessly
      this.syncStatic(this.props, true);
      for (const [id, agv] of [...this.agvMap.entries()]) {
        this.robotRoot.remove(agv);
        this.disposeObject(agv);
        this.agvMap.delete(id);
        this.agvLabelMap.delete(id);
        this.batteryLabelMap.delete(id);
      }
      this.syncDynamic(this.props, true);
      this.refreshRobotPresentation();
    });
    this.syncStatic(props, true);
    this.syncBuffers(props, true);
    this.syncDynamic(props, true);
    this.syncWallsAndDoors(true);
    this.syncRoadNetwork(true);
    this.syncSafetyAreas(true);
    this.playEntrance();
    this.renderer.domElement.addEventListener('pointerdown', this.onPointerDown);
    this.renderer.domElement.addEventListener('pointermove', this.onPointerMove);
    document.addEventListener('visibilitychange', this.onVisibilityChange);
    this.animate();
  }

  private addLights(): void {
    this.scene.add(new THREE.HemisphereLight('#fff2e0', '#3a2f26', 1.45));
    const sun = new THREE.DirectionalLight('#fff8ec', 2.4);
    sun.position.set(this.worldW / 2 - 4, 15, this.worldH / 2 + 6);
    sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048);
    sun.shadow.bias = -0.0004;
    sun.shadow.camera.near = 0.5;
    sun.shadow.camera.far = 42;
    sun.shadow.camera.left = -12;
    sun.shadow.camera.right = 14;
    sun.shadow.camera.top = 13;
    sun.shadow.camera.bottom = -10;
    this.scene.add(sun);

    const rim = new THREE.DirectionalLight('#d8e4f2', 0.9);
    rim.position.set(this.worldW + 4, 9, -4);
    this.scene.add(rim);
  }

  update(props: SimView3DProps): void {
    this.props = props;
    this.simulationSpeed = props.simulationSpeed ?? 1;
    const nextTransform = new WarehouseTransform(props.layout, this.worldW, this.worldH);
    if (nextTransform.signature() !== this.transform.signature()) this.transform = nextTransform;
    this.syncStatic(props);
    this.syncBuffers(props);
    this.syncBufferLabelsAndStacks(props);
    this.syncBeltCargos(props);
    this.syncRackCargos(props);
    this.syncDynamic(props);
    // AGV cargo mesh 閸掓稑缂撻崥搴㈠⒔鐞涘矉绱檃ttach 閸掓壆婀＄€?cargo-on-agv閿涘矁鈧矂娼稉瀛樻 mesh閿?
    this.syncArmCargoTransfers(props);
    this.syncWallsAndDoors();
    this.syncRoadNetwork();
    this.syncSafetyAreas();
    this.refreshRobotPresentation();
    this.applyScenePresentation(props);
  }


  private applyScenePresentation(props: SimView3DProps): void {
    const layers = props.layers ?? {};
    const equipmentVisible = layers.equipment !== false;
    this.staticRoot.visible = equipmentVisible;
    this.robotRoot.visible = equipmentVisible;
    this.routeRoot.visible = layers.routes !== false;
    this.congestionRoot.visible = layers.routes !== false;
    this.roadRoot.visible = layers.roads !== false;
    this.bufferRoot.visible = layers.zones !== false;
    this.bufferStackRoot.visible = layers.cargo !== false;
    this.wallRoot.visible = layers.zones !== false;
    this.doorRoot.visible = layers.zones !== false;
    this.safetyRoot.visible = layers.zones !== false;
    this.labelRoot.visible = layers.labels !== false;
    for (const agv of this.agvMap.values()) {
      agv.traverse((child) => {
        if (child.userData?.isCargo) child.visible = layers.cargo !== false;
      });
    }
    const focusId = props.selectedRobotId ?? null;
    if (focusId) {
      const robot = this.agvMap.get(focusId);
      if (robot) {
        this.lastFocusedRobotId = focusId;
        gsap.to(this.controls.target, {
          x: robot.position.x, y: 0, z: robot.position.z,
          duration: 0.55, ease: 'power3.out', overwrite: true,
        });
      }
    }
    if (!focusId) this.lastFocusedRobotId = null;
  }
  // ============================================================
  // Static elements: floor, zones, shelves, stations, arms
  // ============================================================

  private syncStatic(props: SimView3DProps, force = false): void {
    const signature = JSON.stringify({
      transform: this.transform.signature(),
      zones: props.zones,
      shelves: props.shelves ?? [],
      stations: props.stations,
      robotArms: props.robotArms ?? [],
    });
    if (!force && signature === this.staticSignature) return;

    for (const entry of this.armMap.values()) entry.animator.dispose();
    this.armMap.clear();
    this.conveyorObjects.clear();
    this.inboundBufferLabel = null;
    this.outboundBufferLabel = null;
    this.shelfList.length = 0;
    this.rackCargoSignature = '';
    this.disposeGroup(this.staticRoot);
    this.staticSignature = signature;

    this.staticRoot.add(createFloor(this.worldW, this.worldH));
    const anchorZoneLabels = new Set([
      '\u6536\u8d27\u6708\u53f0',
      '\u53d1\u8d27\u6708\u53f0',
      '\u9ad8\u4f4d\u5b58\u50a8 A',
      '\u9ad8\u4f4d\u5b58\u50a8 B',
      '\u5145\u7535\u533a',
      '\u7ef4\u4fee\u533a',
    ]);
    props.zones.forEach((zone) => {
      this.staticRoot.add(createZone(zone, this.transform));
      // Keep the default twin view quiet: only large navigation anchors stay visible.
      // Operational detail is available through equipment selection and the side panels.
      if (!anchorZoneLabels.has(zone.label)) return;
        const label = this.createLabel(zone.label, zone.color, 'zone');
        // Centre the label on the zone (lifted off the floor) and anchor it
        // above its point so it never clips at the canvas edge.
        const position = this.transform.point(zone.x + zone.w / 2, zone.y + zone.h / 2, 0.5);
        label.position.copy(position);
        this.staticRoot.add(label);
    });

    (props.shelves ?? []).forEach((shelf) => {
      const object = createShelf(shelf.x, shelf.y, shelf.w, shelf.h, shelf.color, this.transform, shelf.levels);
      object.userData = { ...object.userData, isShelf: true, id: shelf.id, rackIndex: this.shelfList.length };
      this.shelfList.push(object);
      this.staticRoot.add(object);
    });

    // High-bay storage uses stacker cranes; workcell arms serve pick/pack only.
    const rackRows = new Map<number, NonNullable<SimView3DProps['shelves']>>();
    for (const shelf of props.shelves ?? []) {
      const rowKey = Math.round(shelf.y / Math.max(1, shelf.h + 20));
      rackRows.set(rowKey, [...(rackRows.get(rowKey) ?? []), shelf]);
    }
    [...rackRows.values()].slice(0, 4).forEach((row, index) => {
      const first = [...row].sort((left, right) => left.x - right.x)[0];
      if (!first || row.length < 2) return;
      const crane = createStackerCrane(first.x - 12, first.y + first.h + 12, this.transform, index % 2 ? '#38bdf8' : '#f59e0b');
      crane.userData = { isStackerCrane: true, aisle: index + 1 };
      this.staticRoot.add(crane);
    });

    props.stations.forEach((station) => {
      const isCharger = station.type === 'charge';
      const stationGlbKey: ModelKey | null = isCharger
        ? 'charger'
        : station.type === 'pick' || station.type === 'pack'
          ? 'station'
          : null;
      const glbStation = stationGlbKey ? cloneWarehouseModel(stationGlbKey) : null;
      if (glbStation) {
        const pos = this.transform.point(station.x, station.y);
        glbStation.position.copy(pos);
        glbStation.userData = { label: station.label, stationType: station.type, isStation: true };
        this.staticRoot.add(glbStation);
      } else {
        this.staticRoot.add(
          createStation(
            station.x,
            station.y,
            station.label,
            station.type,
            station.color,
            this.transform,
            isCharger,
          ),
        );
      }
    });

    const hasHandlingTask = (props.agvs ?? []).some((agv) => agv.state === 'loading' || agv.state === 'unloading');
    const armVariantCycle: ModelKey[] = ['robot_arm', 'robot_arm_cobot', 'robot_arm_palletizer'];
    (props.robotArms ?? []).forEach((armData, armIndex) => {
      const hint = `${armData.id ?? ''} ${armData.stationId ?? ''}`.toLowerCase();
      const variant: ModelKey = hint.includes('pal') || hint.includes('pack')
        ? 'robot_arm_palletizer'
        : hint.includes('cobot') || hint.includes('qc')
          ? 'robot_arm_cobot'
          : armVariantCycle[armIndex % armVariantCycle.length];
      const arm = cloneWarehouseModel(variant) ?? createRobotArm();
      arm.userData = { ...arm.userData, isRobotArm: true, equipmentRole: variant };
      // Scale Blender workcell arms so resting/extended gripper reaches both dock and conveyor
      arm.scale.setScalar(1.45);
      const armPos = this.transform.point(armData.x, armData.y);
      // Visually offset arm cleanly beside any dock/station footprint so it doesn't clip through the station mesh
      const overlapStation = props.stations.find((st) => {
        const sp = this.transform.point(st.x, st.y);
        return Math.hypot(sp.x - armPos.x, sp.z - armPos.z) < 0.72;
      });
      if (overlapStation) {
        const sp = this.transform.point(overlapStation.x, overlapStation.y);
        const shiftDir = sp.x > this.worldW * 0.5 ? -1 : 1;
        armPos.set(sp.x + shiftDir * 0.88, armPos.y, sp.z);
      }
      arm.position.copy(armPos);
      this.staticRoot.add(arm);
      const state = mapArmStateToAnimation(armData.state) ?? (hasHandlingTask ? 'working' : 'idle');
      const animator = new ArmAnimator(arm, armData.id);
      // Blender arm local forward axis at J1=0 is +X (J2/J3/J4 pitch about Z).
      // In Three.js Y-up right-handed coordinates: rotation.y = atan2(-dz, dx).
      const yawTo = (tx: number, tz: number) => Math.atan2(-(tz - armPos.z), tx - armPos.x);
      if (overlapStation || (props.stations && props.stations.length > 0)) {
        const targetStation = overlapStation ?? props.stations.reduce((best, st) => {
          const sp = this.transform.point(st.x, st.y);
          const bp = this.transform.point(best.x, best.y);
          const d1 = Math.hypot(sp.x - armPos.x, sp.z - armPos.z);
          const d2 = Math.hypot(bp.x - armPos.x, bp.z - armPos.z);
          return d1 < d2 ? st : best;
        });
        const sp = this.transform.point(targetStation.x, targetStation.y);
        const pickYaw = yawTo(sp.x, sp.z);
        const nearestConvPoint = (props.conveyors ?? []).length > 0
          ? props.conveyors!
            .map((cv) => {
              const clampedX = Math.max(cv.x - cv.length / 2, Math.min(cv.x + cv.length / 2, armData.x));
              const pt = this.transform.point(clampedX, cv.y);
              return { pt, dist: Math.hypot(pt.x - armPos.x, pt.z - armPos.z) };
            })
            .reduce((best, cur) => (cur.dist < best.dist ? cur : best)).pt
          : null;
        const placeYaw = nearestConvPoint
          ? yawTo(nearestConvPoint.x, nearestConvPoint.z)
          : pickYaw + Math.PI * 0.5;
        animator.setDockTransferAngles(pickYaw, placeYaw);
      }
      animator.syncState(state, armData.phase, armData.progress);
      this.armMap.set(armData.id, { animator, state, phase: armData.phase, progress: armData.progress });
    });

    // 閸︾儤娅?conveyor 缂佸嫪娆㈠〒鍙夌厠閿涘潌elt cargo 閹稿倽娴囬悙鐧哥礆
    (props.conveyors ?? []).forEach((conveyor) => {
      const object = createConveyor(conveyor.x, conveyor.y, conveyor.length, this.transform, '#64748b', conveyor.id);
      object.userData = { ...object.userData, isConveyor: true, id: conveyor.id };
      this.conveyorObjects.set(conveyor.id, object);
      this.staticRoot.add(object);
    });

    // Auxiliary Zone: Parking slots + Maintenance bays (strictly clamped inside floor walls)
    const zone = props.auxiliaryZone;
    if (zone) {
      const slotMat = new THREE.MeshStandardMaterial({ color: '#3b332b', roughness: 0.72, metalness: 0.2, transparent: true, opacity: 0.55 });
      const busyMat = new THREE.MeshStandardMaterial({ color: '#4e8c6e', emissive: '#4e8c6e', emissiveIntensity: 0.35 });
      const freeMat = new THREE.MeshStandardMaterial({ color: '#7c7166', emissive: '#5a5047', emissiveIntensity: 0.12 });
      const inBounds = (x: number, y: number) =>
        x >= 36 && x <= this.props.layout.width - 36 && y >= 36 && y <= this.props.layout.height - 36;
      zone.parking.filter((s) => inBounds(s.x, s.y)).forEach((slot) => {
        const p = this.transform.point(slot.x, slot.y);
        const pad = new THREE.Mesh(new THREE.PlaneGeometry(0.92, 0.76), slotMat);
        pad.rotation.x = -Math.PI / 2;
        pad.position.set(p.x, 0.005, p.z);
        this.staticRoot.add(pad);
        const marker = new THREE.Mesh(
          new THREE.BoxGeometry(0.48, 0.018, 0.34),
          slot.occupied ? busyMat : freeMat,
        );
        marker.position.set(p.x, 0.014, p.z);
        marker.userData = { isAuxiliarySlot: true, kind: 'parking', slotId: slot.slotId, agvId: slot.agvId };
        this.staticRoot.add(marker);
      });
      zone.maintenance.filter((b) => inBounds(b.x, b.y)).forEach((bay) => {
        const p = this.transform.point(bay.x, bay.y);
        const pad = new THREE.Mesh(new THREE.PlaneGeometry(1.1, 0.85), slotMat);
        pad.rotation.x = -Math.PI / 2;
        pad.position.set(p.x, 0.005, p.z);
        this.staticRoot.add(pad);
        const marker = new THREE.Mesh(
          new THREE.BoxGeometry(0.56, 0.018, 0.4),
          bay.occupied ? busyMat : freeMat,
        );
        marker.position.set(p.x, 0.014, p.z);
        marker.userData = { isAuxiliarySlot: true, kind: 'maintenance', slotId: bay.bayId, agvId: bay.agvId };
        this.staticRoot.add(marker);
      });
      // Split inbound & outbound buffer labels cleanly beside their respective docks
      const inboundStation = props.stations.find((st) => st.type === 'inbound');
      const outboundStation = props.stations.find((st) => st.type === 'outbound');
      const inPos = inboundStation
        ? this.transform.point(Math.max(130, inboundStation.x), inboundStation.y + 72)
        : this.transform.point(190, 865);
      const outPos = outboundStation
        ? this.transform.point(Math.min(this.props.layout.width - 130, outboundStation.x), outboundStation.y + 72)
        : this.transform.point(this.props.layout.width - 190, 865);
      const inboundLabel = this.createLabel(
        `入库缓存 ${zone.buffers.inbound}/${zone.buffers.inboundCapacity}`,
        '#d99b66',
        'buffer',
      );
      inboundLabel.position.copy(inPos);
      this.inboundBufferLabel = inboundLabel;
      this.staticRoot.add(inboundLabel);
      const outboundLabel = this.createLabel(
        `出库缓存 ${zone.buffers.outbound}/${zone.buffers.outboundCapacity}`,
        '#5ea882',
        'buffer',
      );
      outboundLabel.position.copy(outPos);
      this.outboundBufferLabel = outboundLabel;
      this.staticRoot.add(outboundLabel);
      this.syncBufferLabelsAndStacks(props, true);
    }
  }

  // ============================================================
  // Belt cargo閿涘牆鏁稉鈧禍瀣杽闁炬拝绱癱argo holder_type=CONVEYOR 閳?娴肩娀鈧礁鐢憴鍡氼潕閿?
  // 閸忋儱绨辩拹褏澧块崷銊ュ絿鐠愌呭仯缁涘绶?LOAD_AGV閿涙稑鍤惔鎾规彛閻椻晠娈㈡导鐘烩偓浣哥敨缁夎濮╅妴?
  // ============================================================

  private syncBufferLabelsAndStacks(props: SimView3DProps, force = false): void {
    const buffers = props.auxiliaryZone?.buffers;
    if (!buffers) return;
    const inText = `入库缓存 ${buffers.inbound}/${buffers.inboundCapacity}`;
    const outText = `出库缓存 ${buffers.outbound}/${buffers.outboundCapacity}`;
    if (this.inboundBufferLabel && this.inboundBufferLabel.element.textContent !== inText) {
      this.inboundBufferLabel.element.textContent = inText;
    }
    if (this.outboundBufferLabel && this.outboundBufferLabel.element.textContent !== outText) {
      this.outboundBufferLabel.element.textContent = outText;
    }

    const sig = `${buffers.inbound}/${buffers.inboundCapacity}|${buffers.outbound}/${buffers.outboundCapacity}`;
    if (!force && sig === this.bufferStackSignature) return;
    this.bufferStackSignature = sig;
    this.disposeGroup(this.bufferStackRoot);

    const drawStack = (count: number, cx: number, cy: number, colorHex: string) => {
      if (count <= 0) return;
      const mat = new THREE.MeshStandardMaterial({ color: colorHex, roughness: 0.62, metalness: 0.14 });
      const rimMat = new THREE.MeshStandardMaterial({
        color: new THREE.Color(colorHex).offsetHSL(0, -0.02, 0.14).getStyle(),
        roughness: 0.5,
      });
      const shown = Math.min(12, count);
      for (let i = 0; i < shown; i += 1) {
        const col = i % 3;
        const row = Math.floor(i / 3) % 2;
        const layer = Math.floor(i / 6);
        const crate = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.12, 0.16), mat);
        const p = this.transform.point(cx + (col - 1) * 32, cy + (row - 0.5) * 28, 0.08 + layer * 0.135);
        crate.position.set(p.x, 0.08 + layer * 0.135, p.z);
        crate.castShadow = true;
        this.bufferStackRoot.add(crate);
        const rim = new THREE.Mesh(new THREE.BoxGeometry(0.19, 0.015, 0.17), rimMat);
        rim.position.set(p.x, 0.145 + layer * 0.135, p.z);
        this.bufferStackRoot.add(rim);
      }
    };

    const inboundStation = props.stations.find((st) => st.type === 'inbound');
    const outboundStation = props.stations.find((st) => st.type === 'outbound');
    drawStack(buffers.inbound, inboundStation ? inboundStation.x : 170, inboundStation ? inboundStation.y + 42 : 837, '#d99b66');
    drawStack(buffers.outbound, outboundStation ? outboundStation.x : this.props.layout.width - 170, outboundStation ? outboundStation.y + 42 : 837, '#4e8c6e');
  }

  private syncBeltCargos(props: SimView3DProps, force = false): void {
    const beltCargos = props.beltCargos ?? [];
    const sig = JSON.stringify(beltCargos);
    if (!force && sig === this.beltCargoSignature) return;
    this.beltCargoSignature = sig;

    this.disposeGroup(this.beltCargoRoot);
    const conveyors = props.conveyors ?? [];
    beltCargos.forEach((beltCargo) => {
      const conveyor = conveyors.find((c) => c.id === beltCargo.conveyorId);
      if (!conveyor) return;
      const isInbound = beltCargo.inbound ?? conveyor.id.toLowerCase().includes('inbound');
      const cargoType = beltCargo.cargoType ?? (isInbound ? 'tote' : 'carton');
      const cargoColor = beltCargo.color ?? (isInbound ? '#d99b66' : '#4e8c6e');
      const mesh = createCargo(cargoType, true, cargoColor);
      mesh.name = `belt-cargo-${beltCargo.id}`;
      const norm = Math.max(0.06, Math.min(0.94, Number(beltCargo.position ?? 0.5)));
      const pos = this.transform.point(
        conveyor.x - conveyor.length / 2 + norm * conveyor.length,
        conveyor.y,
        0.14,
      );
      mesh.position.set(pos.x, 0.14, pos.z);
      this.beltCargoRoot.add(mesh);
    });
  }

  // ============================================================
  // Buffer zones
  // ============================================================

  private syncBuffers(props: SimView3DProps, force = false): void {
    if (!props.buffers || props.buffers.length === 0) return;
    const sig = JSON.stringify(props.buffers);
    if (!force && sig === this.bufferSignature) return;
    this.bufferSignature = sig;
    this.disposeGroup(this.bufferRoot);
    this.disposeGroup(this.bufferStackRoot);
    this.conveyorObjects.clear();

    for (const buf of props.buffers) {
      this.bufferRoot.add(createBufferZone(buf.x, buf.y, buf.w, buf.h, '#64748b', this.transform));
    }
  }

  // ============================================================
  // Rack cargo閿涘牆鏁稉鈧禍瀣杽闁炬拝绱癛ackSlot.cargoIds 閳?鐠愌勭仸鐟欏棜顫庢晶鐐插櫤閿?
  // 閸戝搫绨?Pickup 鐎瑰本鍨氶敍姝漚rgoIds 缁夊娅?閳?鐠愌勭仸鐠愌呭⒖閸戝繐鐨敍?
  // 閸忋儱绨?Putaway 鐎瑰本鍨氶敍姝漚rgoIds 婢х偛濮?閳?鐠愌勭仸鐠愌呭⒖婢х偛濮為妴?
  // 缁備焦顒?Three 娣囶喗鏁兼稉姘閺佺増宓?閳ユ柡鈧?閸欘亝绉风拹鐟扮穿閹垮氦绶崙鎭掆偓?
  // ============================================================

  /** 閺堢儤顫懛?cargo 鐟欏棜顫庣捄鐔兼閿涙瓍ICK 閻╅晲缍?閳?cargo 娴?AGV attach 閸?gripper閿?
   *  PLACE/鐎瑰本鍨?閳?cargo 娴?gripper 闁插﹥鏂侀敍鍫熸杹缂冾喖鍩?conveyor 娴ｅ秶鐤嗛敍澶堚偓?
   *  閸欘亝绉风拹?arm_states閿涘潷hase/current_cargo/current_agv閿涘绱濇稉宥呭灲閺傤厺绗熼崝鈥叉崲閸斅扳偓?*/
  private syncArmCargoTransfers(props: SimView3DProps): void {
    const armStates = props.robotArms ?? [];
    const cargoById = new Map((props.cargoEntities ?? []).map((cargo) => [cargo.id, cargo]));
    const stateById = new Map(armStates.map((a) => [a.id, a]));
    const gripPhases = new Set(['PRE_PICK', 'PICK', 'PICKING', 'LIFT', 'LIFTING', 'TRANSFER', 'TRANSFERRING', 'PLACE', 'PLACING', 'VERIFY', 'VERIFYING', 'COMPLETED']);

    for (const [armId, entry] of this.armMap) {
      const st = stateById.get(armId);
      if (!st) continue;
      const phase = st.phase ?? 'HOME';
      const cargoId = st.currentCargo ?? undefined;
      const agvId = st.currentAgv ?? undefined;
      const cargo = cargoId ? cargoById.get(cargoId) : undefined;
      const cargoLinked = Boolean(cargoId && (
        !cargo ||
        !cargo.holder_id ||
        cargo.holder_id === agvId ||
        cargo.holder_id === armId ||
        cargo.task_id === st.currentTaskId
      ));
      const gripper = entry.animator.getGripper();
      const gripped = this.armGrippedCargo.get(armId) ?? null;

      if (gripPhases.has(phase) && cargoId && cargoLinked) {
        if (!gripped) {
          const sourceAgv = agvId ? this.agvMap.get(agvId) : undefined;
          const mesh = sourceAgv
            ? sourceAgv.getObjectByName('cargo-on-agv') as THREE.Object3D | undefined
            : undefined;
          if (mesh && gripper) {
            gripper.attach(mesh);
            mesh.position.set(0, -0.14, 0);
            mesh.scale.setScalar(0.85);
            this.armGrippedCargo.set(armId, mesh);
          } else if (!mesh) {
            const cargoType = cargo?.type === 'carton' || cargo?.type === 'pallet' ? cargo.type : 'tote';
            const cargoColor = armId.toLowerCase().includes('inbound') ? '#d99b66' : '#4e8c6e';
            const temp = createCargo(cargoType, true, cargoColor);
            temp.userData.isCargo = true;
            temp.userData.decorative = false;
            temp.userData.interactive = true;
            temp.userData.businessCargo = true;
            temp.scale.setScalar(0.01);
            this.scene.add(temp);
            if (gripper) {
              gripper.attach(temp);
              temp.position.set(0, -0.14, 0);
              gsap.to(temp.scale, { x: 0.85, y: 0.85, z: 0.85, duration: 0.35, ease: 'back.out(1.7)' });
            }
            this.armGrippedCargo.set(armId, temp);
          }
        }
      } else if (gripped) {
        // Release onto the nearest conveyor belt point in world space (instead of local +X drift)
        const mesh = gripped;
        this.armGrippedCargo.delete(armId);
        this.scene.attach(mesh);
        const armWorldPos = entry.animator.getArmGroup().position;
        const armLayoutPt = {
          x: (armWorldPos.x / this.worldW) * this.props.layout.width,
          y: (armWorldPos.z / this.worldH) * this.props.layout.height,
        };
        const dropTarget = (props.conveyors ?? []).length > 0
          ? props.conveyors!
            .map((cv) => {
              const clampedX = Math.max(cv.x - cv.length / 2, Math.min(cv.x + cv.length / 2, armLayoutPt.x));
              const pt = this.transform.point(clampedX, cv.y);
              return { pt, dist: Math.hypot(pt.x - armWorldPos.x, pt.z - armWorldPos.z) };
            })
            .reduce((best, cur) => (cur.dist < best.dist ? cur : best)).pt
          : new THREE.Vector3(mesh.position.x, 0.38, mesh.position.z);
        const isActive = entry.state === 'working' || gripPhases.has(phase);
        if (!isActive) {
          this.scene.remove(mesh);
          this.disposeObject(mesh);
        } else {
          gsap.to(mesh.position, {
            x: dropTarget.x, y: 0.38, z: dropTarget.z,
            duration: 0.45, ease: 'power2.out',
            onComplete: () => {
              this.scene.remove(mesh);
              this.disposeObject(mesh);
            },
          });
        }
      }
    }
  }

  private syncRackCargos(props: SimView3DProps, force = false): void {
    const slots = props.rackSlots ?? {};
    const sig = JSON.stringify(slots);
    if (!force && sig === this.rackCargoSignature) return;
    this.rackCargoSignature = sig;

    const perRack = computeRackCargoCounts(slots, this.shelfList.length);

    const cargoMatCache = new Map<string, THREE.MeshStandardMaterial>();
    const cargoColors = ['#a87846', '#496985', '#527562', '#755e79'];
    const getMat = (idx: number): THREE.MeshStandardMaterial => {
      const color = cargoColors[idx % cargoColors.length];
      let mat = cargoMatCache.get(color);
      if (!mat) {
        mat = new THREE.MeshStandardMaterial({ color, roughness: 0.82, metalness: 0.01 });
        cargoMatCache.set(color, mat);
      }
      return mat;
    };

    this.shelfList.forEach((shelf, index) => {
      // 濞撳懘娅庨弮褑鎻ｉ悧?
      for (const mesh of (shelf.userData.dynamicCargos ?? []) as THREE.Object3D[]) {
        shelf.remove(mesh);
        this.disposeObject(mesh);
      }
      shelf.userData.dynamicCargos = [];
      // RACK-01 閳?index 0閿涘澃helf 妞ゅ搫绨€靛綊缍堥崷鐑樻珯缂佸嫪娆㈡い鍝勭碍閿?
      const rackId = `RACK-${String(index + 1).padStart(2, '0')}`;
      const count = perRack.get(rackId) ?? 0;
      if (count <= 0) return;
      const mounts = (shelf.userData.cargoMounts ?? []) as Array<{ x: number; y: number; z: number }>;
      const boxW = 0.34;
      const boxH = 0.16;
      const boxD = 0.4;
      for (let i = 0; i < count; i += 1) {
        const mount = mounts[Math.min(i, mounts.length - 1)] ?? { x: 0, y: 0.2, z: 0 };
        const stackLevel = Math.floor(i / Math.max(mounts.length, 1));
        const cargo = new THREE.Mesh(
          new THREE.BoxGeometry(boxW, boxH, boxD),
          getMat(i),
        );
        cargo.position.set(mount.x, mount.y + stackLevel * (boxH + 0.02), mount.z);
        cargo.castShadow = true;
        shelf.add(cargo);
        (shelf.userData.dynamicCargos as THREE.Object3D[]).push(cargo);
      }
    });
  }

  // ============================================================
  // Dynamic elements: AGVs, routes, congestion
  // ============================================================

  private syncDynamic(props: SimView3DProps, force = false): void {
    const validAgvIds = new Set(props.agvs?.map((a) => a.id) ?? []);

    // Remove stale AGVs
    for (const [id, agv] of this.agvMap) {
      if (!validAgvIds.has(id)) {
        this.robotRoot.remove(agv);
        this.disposeObject(agv);
        this.agvMap.delete(id);
        const lbl = this.agvLabelMap.get(id);
        if (lbl) {
          this.labelRoot.remove(lbl);
          this.agvLabelMap.delete(id);
        }
        const btl = this.batteryLabelMap.get(id);
        if (btl) {
          this.labelRoot.remove(btl);
          this.batteryLabelMap.delete(id);
        }
      }
    }

    // Remove stale routes
    for (const [id, route] of this.routeMap) {
      if (!validAgvIds.has(id)) {
        this.routeRoot.remove(route.line);
        this.disposeObject(route.line);
        this.routeMap.delete(id);
      }
    }

    // Sync each AGV
    (props.agvs ?? []).forEach((agvData) => this.syncAGV(agvData, force));

    // Sync arm states閿涘牏娴夋担宥夆攳閸旑煉绱伴悩鑸碘偓浣界┈鏉╀焦妞傞崥顖氬З娑撯偓濞嗏槄绱濇潻鐐电敾 tick 娑撳秹鍣哥純顕嗙礆
    const hasHandlingTask = (props.agvs ?? []).some((agv) => agv.state === 'loading' || agv.state === 'unloading');
    for (const [id, arm] of this.armMap) {
      const armData = props.robotArms?.find((item) => item.id === id);
      const desired = mapArmStateToAnimation(armData?.state) ?? (hasHandlingTask ? 'working' : 'idle');
      if (armData?.currentAgv) {
        const agvObj = this.agvMap.get(armData.currentAgv);
        if (agvObj) {
          const armPos = arm.animator.getArmGroup().position;
          const pickYaw = Math.atan2(-(agvObj.position.z - armPos.z), agvObj.position.x - armPos.x);
          const armLayoutX = (armPos.x / this.worldW) * this.props.layout.width;
          const nearestConvPt = (props.conveyors ?? []).length > 0
            ? props.conveyors!
              .map((cv) => {
                const clampedX = Math.max(cv.x - cv.length / 2, Math.min(cv.x + cv.length / 2, armLayoutX));
                const pt = this.transform.point(clampedX, cv.y);
                return { pt, dist: Math.hypot(pt.x - armPos.x, pt.z - armPos.z) };
              })
              .reduce((best, cur) => (cur.dist < best.dist ? cur : best)).pt
            : null;
          const placeYaw = nearestConvPt
            ? Math.atan2(-(nearestConvPt.z - armPos.z), nearestConvPt.x - armPos.x)
            : pickYaw + Math.PI * 0.5;
          arm.animator.setDockTransferAngles(pickYaw, placeYaw);
        }
      }
      if (
        desired !== arm.state
        || (armData && (armData.phase ?? 'HOME') !== arm.phase)
        || (armData && Math.abs((armData.progress ?? 0) - (arm.progress ?? 0)) > 0.02)
      ) {
        arm.animator.syncState(desired, armData?.phase, armData?.progress);
        arm.state = desired;
        arm.phase = armData?.phase;
        arm.progress = armData?.progress;
      }
    }

    this.syncCongestion(props, force);
  }

  private syncAGV(agvData: NonNullable<SimView3DProps['agvs']>[0], force = false): void {
    const pose = this.getAgvPose(agvData);
    if (!pose) return;

    // Per-AGV path strategy gets its own route line colour so the operator
    // can tell at a glance which strategy is winning the route.
    const strategyColor = agvData.pathStrategy
      ? AGV_PATH_STRATEGY_COLORS[agvData.pathStrategy] || AGV_STATE_COLORS[agvData.state as AgvState] || '#06b6d4'
      : (AGV_STATE_COLORS[agvData.state as AgvState] || '#06b6d4');
    const routeSignature = JSON.stringify({
      path: agvData.route,
      color: strategyColor,
    });
    const oldRoute = this.routeMap.get(agvData.id);
    if (force || !oldRoute || oldRoute.signature !== routeSignature) {
      if (oldRoute) {
        this.routeRoot.remove(oldRoute.line);
        this.disposeObject(oldRoute.line);
      }

      const line = createPathLine(
        agvData.route,
        strategyColor,
        this.transform,
      );
      if (agvData.state === 'blocked') {
        (line.material as THREE.LineDashedMaterial).color.set('#ef4444');
      }
      line.userData.robotId = agvData.id;
      this.routeRoot.add(line);
      this.routeMap.set(agvData.id, { line, signature: routeSignature });
    }

    // AGV model
    let agv = this.agvMap.get(agvData.id);
    if (!agv) {
      const rawType = String(agvData.type ?? 'tote_amr');
      const agvModelKey: ModelKey = rawType === 'pallet_amr'
        ? 'pallet_amr'
        : rawType === 'heavy_agv'
          ? 'heavy_agv'
          : 'tote_amr';
      agv = cloneWarehouseModel(agvModelKey) ?? createAGVByType(agvData.color || '#b5835f', agvData.state as AgvState, agvData.type);
      agv.userData = { id: agvData.id, isAGV: true, state: agvData.state as AgvState, agvType: agvModelKey };
      agv.position.copy(pose.position);
      agv.rotation.y = pose.rotation;
      setAGVState(agv, agvData.state as AgvState, agvData.battery);
      this.agvMap.set(agvData.id, agv);
      this.robotRoot.add(agv);

      // Name label (hidden by default, shown on hover/select)
      const nameLabel = this.createLabel(
        agvData.name || agvData.id,
        AGV_STATE_GLOW[agvData.state as AgvState] || '#94a3b8',
      );
      nameLabel.position.set(0, 0.55, 0);
      nameLabel.visible = false;
      agv.add(nameLabel);
      agv.userData.label = nameLabel;
      this.agvLabelMap.set(agvData.id, nameLabel);

      // Battery label
      const batteryLabel = this.createBatteryLabel(agvData.battery ?? 100);
      batteryLabel.position.set(0.35, 0.3, 0);
      batteryLabel.visible = false;
      agv.add(batteryLabel);
      this.batteryLabelMap.set(agvData.id, batteryLabel);
    }

    // Smooth constant-velocity segment interpolation synced to real backend tick interval
    // (eliminates the old "sprint 0.15s, freeze 0.85s" stop-and-go jerkiness).
    const nowMs = performance.now();
    const prevTarget = agv!.userData.targetPosition as THREE.Vector3 | undefined;
    const targetChanged = !prevTarget || prevTarget.distanceToSquared(pose.position) > 1e-6;
    if (force || !prevTarget) {
      agv!.position.copy(pose.position);
      agv!.rotation.y = pose.rotation;
      agv!.userData.startPosition = pose.position.clone();
      agv!.userData.targetPosition = pose.position.clone();
      agv!.userData.moveElapsed = 1;
      agv!.userData.moveDuration = 1;
      agv!.userData.lastTickMs = nowMs;
      agv!.userData.smoothedTickDt = 1.0;
    } else if (targetChanged) {
      const dist = agv!.position.distanceTo(pose.position);
      const lastTickMs = Number(agv!.userData.lastTickMs ?? nowMs);
      const rawDt = (nowMs - lastTickMs) / 1000;
      const prevSmoothDt = Number(agv!.userData.smoothedTickDt ?? 1.0);
      const smoothedDt = rawDt >= 0.2 && rawDt <= 2.5
        ? prevSmoothDt * 0.65 + rawDt * 0.35
        : prevSmoothDt;
      agv!.userData.lastTickMs = nowMs;
      agv!.userData.smoothedTickDt = smoothedDt;
      if (dist > 4.5) {
        // Large jump (e.g. reset / respawn): snap cleanly instead of sliding through walls
        agv!.position.copy(pose.position);
        agv!.userData.startPosition = pose.position.clone();
        agv!.userData.targetPosition = pose.position.clone();
        agv!.userData.moveElapsed = smoothedDt;
        agv!.userData.moveDuration = smoothedDt;
      } else {
        agv!.userData.startPosition = agv!.position.clone();
        agv!.userData.targetPosition = pose.position.clone();
        agv!.userData.moveElapsed = 0;
        // Pad slightly (1.08x) so minor backend jitter never causes visible end-of-tick freeze
        agv!.userData.moveDuration = Math.max(0.3, Math.min(2.4, smoothedDt * 1.08));
      }
    }
    agv!.userData.targetRotation = pose.rotation;

    const state = agvData.state as AgvState;
    if (agv!.userData.state !== state) {
      agv!.userData.state = state;
      setAGVState(agv!, state, agvData.battery);
      const route = this.routeMap.get(agvData.id);
      if (route) {
        (route.line.material as THREE.LineDashedMaterial).color.set(
          state === 'blocked' ? '#ef4444' : AGV_STATE_COLORS[state] || '#94a3b8',
        );
      }
    }

    // Cargo is created at the actual loading transition, not only when the
    // AGV model first mounts. Scale animation makes load/unload readable.
    let cargoMesh = agv!.getObjectByName('cargo-on-agv') as THREE.Group | undefined;
    const backendCargoIds = new Set((this.props.cargoEntities ?? []).map((cargo) => cargo.id));
    const hasBackendCargo = Boolean(agvData.cargoIds?.some((id) => backendCargoIds.has(id)));
    if (agvData.loadStatus === 'loaded' && !cargoMesh && hasBackendCargo) {
      const cargoType = agvData.type === 'pallet_amr' ? 'pallet' : 'tote';
      cargoMesh = createCargo(cargoType, true);
      cargoMesh.position.set(0, agvData.type === 'pallet_amr' ? 0.17 : 0.15, 0);
      cargoMesh.name = 'cargo-on-agv';
      cargoMesh.userData.cargoId = agvData.cargoIds?.[0];
      cargoMesh.userData.interactive = false;
      cargoMesh.scale.setScalar(0.01);
      agv!.add(cargoMesh);
      gsap.to(cargoMesh.scale, { x: 1, y: 1, z: 1, duration: 0.38, ease: 'back.out(1.7)' });
    } else if (agvData.loadStatus === 'loaded' && cargoMesh && !cargoMesh.visible) {
      cargoMesh.visible = true;
      cargoMesh.scale.setScalar(0.01);
      gsap.to(cargoMesh.scale, { x: 1, y: 1, z: 1, duration: 0.34, ease: 'back.out(1.6)' });
    } else if (agvData.loadStatus === 'empty' && cargoMesh && cargoMesh.visible) {
      cargoMesh.visible = false;
      cargoMesh.scale.setScalar(1);
    }

    const btl = this.batteryLabelMap.get(agvData.id);
    if (btl) {
      btl.element.textContent = `${agvData.battery?.toFixed(0) ?? 100}%`;
      btl.userData.lowBattery = agvData.battery !== undefined && agvData.battery <= 15;
      if (agvData.battery !== undefined && agvData.battery <= 15) {
        btl.element.style.color = '#ef4444';
        btl.element.style.fontWeight = '700';
      } else {
        btl.element.style.color = '#fff';
        btl.element.style.fontWeight = '600';
      }
    }
  }

  private syncCongestion(props: SimView3DProps, force = false): void {
    const congestionData = props.congestion ?? [];
    const signature = JSON.stringify(congestionData);
    if (!force && signature === this.congestionSignature) return;
    this.disposeGroup(this.congestionRoot);
    this.congestionMeshes.length = 0;
    this.congestionSignature = signature;

    congestionData.forEach((item) => {
      const mesh = createCongestion(
        item.x,
        item.y,
        item.radius,
        item.intensity,
        this.transform,
        item.avgWaitSeconds ?? 0,
      );
      this.congestionRoot.add(mesh);
      this.congestionMeshes.push(mesh);

      if (item.avgWaitSeconds && item.avgWaitSeconds > 0) {
        const label = this.createLabel(`${item.avgWaitSeconds}s`, '#ef4444');
        const pos = this.transform.point(item.x, item.y, 0.15);
        label.position.copy(pos);
        this.congestionRoot.add(label);
      }
    });

    this.syncStationBadges(props, force);
  }

  private syncStationBadges(props: SimView3DProps, force = false): void {
    const stations = props.stations ?? [];
    const agvs = props.agvs ?? [];
    const badges: Array<{ x: number; y: number; text: string; color: string }> = [];
    for (const st of stations) {
      if (st.type === 'charge') continue;
      let working = 0;
      let queued = 0;
      for (const agv of agvs) {
        const dist = Math.hypot(agv.position.x - st.x, agv.position.y - st.y);
        if (dist > 155) continue;
        if (
          agv.state === 'loading' ||
          agv.state === 'unloading' ||
          agv.state === 'locked_for_load' ||
          agv.state === 'locked_for_unload' ||
          agv.state === 'docking'
        ) {
          working += 1;
        } else if (
          agv.state === 'waiting_pickup' ||
          agv.state === 'waiting_dropoff' ||
          agv.state === 'waiting_workcell' ||
          agv.state === 'waiting_load' ||
          agv.state === 'waiting_unload'
        ) {
          queued += 1;
        }
      }
      if (working === 0 && queued === 0) continue;
      const parts: string[] = [];
      if (working > 0) parts.push(`作业 ${working}`);
      if (queued > 0) parts.push(`排队 ${queued}`);
      badges.push({
        x: st.x,
        y: st.y,
        text: parts.join(' · '),
        color: queued > 0 ? '#f59e0b' : '#10b981',
      });
    }
    const sig = JSON.stringify(badges);
    if (!force && sig === this.stationBadgeSignature) return;
    this.disposeGroup(this.stationBadgeRoot);
    this.stationBadgeSignature = sig;
    badges.forEach((b) => {
      const label = this.createLabel(b.text, b.color);
      const pos = this.transform.point(b.x, b.y, 0.72);
      label.position.copy(pos);
      this.stationBadgeRoot.add(label);
    });
  }

  // ============================================================
  // Walls & Doors from warehouse config
  // ============================================================

  private syncWallsAndDoors(force = false): void {
    const wc = this.props.warehouseConfig;
    const sig = JSON.stringify({
      walls: wc.walls.map(
        (w) => `${w.id}_${w.type}_${w.start.x}_${w.start.y}_${w.end.x}_${w.end.y}_${w.height}`,
      ),
      doors: wc.doors.map((d) => `${d.id}_${d.type}_${d.position.x}_${d.position.y}_${d.width}`),
    });
    if (!force && sig === this.wallSignature) return;
    this.wallSignature = sig;

    this.disposeGroup(this.wallRoot);
    this.disposeGroup(this.doorRoot);

    wc.walls.forEach((wall) => {
      this.wallRoot.add(createWallSegment(wall, this.transform));
    });

    wc.doors.forEach((door) => {
      this.doorRoot.add(createDoor(door, this.transform, this.worldW));
    });
  }

  // ============================================================
  // Safety areas from warehouse config
  // ============================================================

  private syncSafetyAreas(force = false): void {
    const wc = this.props.warehouseConfig;
    const sig = JSON.stringify(wc.safetyAreas);
    if (!force && sig === this.safetySignature) return;
    this.safetySignature = sig;
    this.disposeGroup(this.safetyRoot);

    wc.safetyAreas.forEach((area) => {
      this.safetyRoot.add(createSafetyArea(area, this.transform));
    });
  }

  // ============================================================
  // Road network visualization from warehouse config
  // ============================================================

  private syncRoadNetwork(force = false): void {
    const wc = this.props.warehouseConfig;
    const sig = JSON.stringify({
      nodes: Array.from(wc.roadNetwork.nodes.values()).map(
        (n) => `${n.id}_${n.position.x}_${n.position.y}`,
      ),
    });
    if (!force && sig === this.roadSignature) return;
    this.roadSignature = sig;

    this.disposeGroup(this.roadRoot);

    // Only semantic entry nodes are visible. Junction dots created visual
    // noise and made the scene look like an editor grid instead of a twin.
    for (const [, node] of wc.roadNetwork.nodes) {
      if (node.type === 'junction') continue;
      const pos = this.transform.point(node.position.x, node.position.y);
      const geo = new THREE.RingGeometry(0.045, 0.075, 16);
      const mat = new THREE.MeshBasicMaterial({
        color:
          node.type === 'station_entry'
            ? '#f59e0b'
            : node.type === 'charger_entry'
              ? '#8b5cf6'
              : node.type === 'buffer_entry'
                ? '#ec4899'
                : '#94a3b8',
        transparent: true,
        opacity: 0.5,
      });
      const mesh = new THREE.Mesh(geo, mat);
      mesh.rotation.x = -Math.PI / 2;
      mesh.position.set(pos.x, 0.03, pos.z);
      this.roadRoot.add(mesh);
    }

    // Build reverse lookup so we can distinguish one-way lanes vs two-way pairs
    const directedKeys = new Set<string>();
    for (const [, edge] of wc.roadNetwork.edges) {
      directedKeys.add(`${edge.from}>${edge.to}`);
    }

    const addLaneArrow = (
      ax: number,
      az: number,
      dirX: number,
      dirZ: number,
      color: string,
      scale = 1.0,
    ) => {
      const coneGeo = new THREE.ConeGeometry(0.065 * scale, 0.16 * scale, 3);
      coneGeo.rotateX(Math.PI / 2);
      const coneMat = new THREE.MeshBasicMaterial({
        color,
        transparent: true,
        opacity: 0.9,
      });
      const cone = new THREE.Mesh(coneGeo, coneMat);
      cone.scale.set(1, 0.25, 1);
      cone.position.set(ax, 0.036, az);
      cone.rotation.y = Math.atan2(dirX, dirZ);
      this.roadRoot.add(cone);
    };

    // Render each bidirectional pair once as a physical lane band with directional arrows.
    const renderedPairs = new Set<string>();
    for (const [, edge] of wc.roadNetwork.edges) {
      const pairKey = [edge.from, edge.to].sort().join('|');
      if (renderedPairs.has(pairKey)) continue;
      renderedPairs.add(pairKey);
      const fromNode = wc.roadNetwork.nodes.get(edge.from);
      const toNode = wc.roadNetwork.nodes.get(edge.to);
      if (!fromNode || !toNode) continue;

      const fromPt = this.transform.point(fromNode.position.x, fromNode.position.y);
      const toPt = this.transform.point(toNode.position.x, toNode.position.y);

      const dx = toPt.x - fromPt.x;
      const dz = toPt.z - fromPt.z;
      const length = Math.sqrt(dx * dx + dz * dz);
      const isTwoWay = directedKeys.has(`${edge.to}>${edge.from}`);
      const road = new THREE.Mesh(
        new THREE.BoxGeometry(0.46, 0.018, length),
        new THREE.MeshStandardMaterial({
          color: edge.isBlocked ? '#6b2a26' : '#352d25',
          roughness: 0.92,
          transparent: true,
          opacity: edge.isBlocked ? 0.88 : 0.72,
        }),
      );
      road.position.set((fromPt.x + toPt.x) / 2, 0.012, (fromPt.z + toPt.z) / 2);
      road.rotation.y = -Math.atan2(dx, dz);
      road.receiveShadow = true;
      this.roadRoot.add(road);

      const markerGeometry = new THREE.BufferGeometry().setFromPoints([
        new THREE.Vector3(fromPt.x, 0.028, fromPt.z),
        new THREE.Vector3(toPt.x, 0.028, toPt.z),
      ]);
      const markerColor = edge.isBlocked ? '#fb7185' : isTwoWay ? '#c9a47c' : '#e5c49d';
      const marker = new THREE.Line(
        markerGeometry,
        new THREE.LineDashedMaterial({
          color: markerColor,
          dashSize: 0.16,
          gapSize: 0.12,
          transparent: true,
          opacity: edge.isBlocked ? 0.95 : 0.78,
        }),
      );
      marker.computeLineDistances();
      this.roadRoot.add(marker);

      if (length > 0.35) {
        const ux = dx / length;
        const uz = dz / length;
        const midX = (fromPt.x + toPt.x) / 2;
        const midZ = (fromPt.z + toPt.z) / 2;
        if (isTwoWay) {
          // Subtle opposing right-hand lane chevrons
          const nx = -uz;
          const nz = ux;
          addLaneArrow(midX + nx * 0.11 + ux * 0.08, midZ + nz * 0.11 + uz * 0.08, ux, uz, markerColor, 0.78);
          addLaneArrow(midX - nx * 0.11 - ux * 0.08, midZ - nz * 0.11 - uz * 0.08, -ux, -uz, markerColor, 0.78);
        } else {
          // Crisp centered one-way directional arrow
          addLaneArrow(midX, midZ, ux, uz, markerColor, 1.05);
        }
      }
    }
  }

  // ============================================================
  // AGV pose calculation
  // ============================================================

  private getAgvPose(
    agvData: NonNullable<SimView3DProps['agvs']>[0],
  ): { position: THREE.Vector3; rotation: number } | null {
    const px = (agvData.position.x / this.props.layout.width) * this.worldW;
    const pz = (agvData.position.y / this.props.layout.height) * this.worldH;

    let rotation = 0;
    if (agvData.route && agvData.route.length >= 2) {
      const nextPt = agvData.route[1];
      const dx = nextPt[0] - agvData.position.x;
      const dz = nextPt[1] - agvData.position.y;
      rotation = Math.atan2(dx, dz);
    } else if (agvData.route && agvData.route.length === 1) {
      const pt = agvData.route[0];
      const dx = pt[0] - agvData.position.x;
      const dz = pt[1] - agvData.position.y;
      rotation = Math.atan2(dx, dz);
    }

    return {
      position: new THREE.Vector3(px, 0.1, pz),
      rotation,
    };
  }

  // ============================================================
  // Label creation
  // ============================================================

  private createLabel(
    text: string,
    color: string,
    kind: 'plain' | 'zone' | 'buffer' = 'plain',
  ): CSS2DObject {
    const element = document.createElement('div');
    element.textContent = text;
    // 缂佺喍绔?TwinLabel 妞嬪孩鐗搁敍姘箒閼规彃宕愰柅蹇旀鎼?+ 娴滎喗鏋冪€?+ 瀹革缚鏅堕悩鑸碘偓浣规蒋
    Object.assign(element.style, {
      display: 'inline-block',
      color: kind === 'zone' ? '#ecf5ff' : '#ecf5ff',
      fontSize: kind === 'zone' ? '11px' : '10px',
      fontWeight: '700',
      lineHeight: '1.25',
      letterSpacing: '0.02em',
      // Guarantee the full label is always visible 閳?never wrap or clip text.
      whiteSpace: 'nowrap',
      maxWidth: 'none',
      overflow: 'visible',
      textOverflow: 'clip',
      background: 'rgba(7, 20, 38, 0.88)',
      border: '1px solid rgba(96, 165, 250, 0.35)',
      borderLeft: `3px solid ${color}`,
      borderRadius: '6px',
      padding: '5px 9px',
      textShadow: 'none',
      transform: 'translate(0, -50%)',
      pointerEvents: 'none',
      backdropFilter: 'blur(4px)',
    });
    const obj = new CSS2DObject(element);
    // Anchor chips above their point so they never slip under the floor /
    // canvas edge and get cut off.
    obj.center.set(0.5, kind === 'zone' ? 1 : 0.5);
    return obj;
  }

  private createBatteryLabel(battery: number): CSS2DObject {
    const element = document.createElement('div');
    element.textContent = `${battery.toFixed(0)}%`;
    Object.assign(element.style, {
      color: '#f3f7ff',
      fontSize: '10px',
      fontWeight: '600',
      whiteSpace: 'nowrap',
      textShadow: '0 1px 4px rgba(0,0,0,0.8)',
      transform: 'translate(-50%, -50%)',
      background: 'rgba(7, 20, 38, 0.88)',
      border: '1px solid rgba(96, 165, 250, 0.3)',
      borderRadius: '4px',
      padding: '2px 5px',
      fontFamily: 'Inter, "Noto Sans SC", "Microsoft YaHei", system-ui, sans-serif',
    });
    return new CSS2DObject(element);
  }

  // ============================================================
  // Animation loop
  // ============================================================

  private playEntrance(): void {
    this.entranceTL?.kill();
    this.entranceTL = gsap.timeline({ defaults: { ease: 'power3.out' } });
    this.entranceTL
      .fromTo(this.staticRoot.scale, { y: 0.04 }, { y: 1, duration: 0.75 }, 0)
      .fromTo(this.wallRoot.scale, { y: 0.04 }, { y: 1, duration: 0.62 }, 0.08)
      .fromTo(this.robotRoot.position, { y: 0.45 }, { y: 0, duration: 0.72 }, 0.18)
      .fromTo(
        this.robotRoot.scale,
        { x: 0.86, y: 0.86, z: 0.86 },
        { x: 1, y: 1, z: 1, duration: 0.72 },
        0.18,
      )
      .to(
        this.camera.position,
        {
          x: this.worldW / 2,
          y: 14,
          z: this.worldH / 2 + 4.8,
          duration: 1.05,
        },
        0,
      );
  }

  private refreshRobotPresentation(): void {
    for (const [id, agv] of this.agvMap) {
      const highlighted = id === this.hoveredRobotId || id === this.props.selectedRobotId;
      const scale = id === this.props.selectedRobotId ? 1.16 : highlighted ? 1.08 : 1;
      gsap.to(agv.scale, {
        x: scale,
        y: scale,
        z: scale,
        duration: 0.28,
        ease: 'power2.out',
        overwrite: true,
      });
      const label = agv.userData.label as CSS2DObject | undefined;
      if (label) label.visible = highlighted;
      const battery = this.batteryLabelMap.get(id);
      if (battery) battery.visible = highlighted || Boolean(battery.userData.lowBattery);
    }
  }

  private findRobotAtEvent(event: PointerEvent): THREE.Group | null {
    const rect = this.renderer.domElement.getBoundingClientRect();
    this.mouse.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
    this.mouse.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
    this.raycaster.setFromCamera(this.mouse, this.camera);
    const hit = this.raycaster.intersectObjects([...this.agvMap.values()], true)[0];
    if (!hit) return null;
    let current: THREE.Object3D | null = hit.object;
    while (current && !current.userData?.isAGV) current = current.parent;
    return current instanceof THREE.Group ? current : null;
  }

  private findShelfAtEvent(event: PointerEvent): THREE.Object3D | null {
    const rect = this.renderer.domElement.getBoundingClientRect();
    this.mouse.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
    this.mouse.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
    this.raycaster.setFromCamera(this.mouse, this.camera);
    const hits = this.raycaster.intersectObjects(this.staticRoot.children, true);
    for (const hit of hits) {
      let current: THREE.Object3D | null = hit.object;
      while (current && !current.userData?.isShelf) current = current.parent;
      if (current?.userData?.isShelf) return current;
    }
    return null;
  }

  private onPointerDown = (event: PointerEvent): void => {
    const robot = this.findRobotAtEvent(event);
    if (robot) {
      this.props.onSelectRobot?.(robot.userData.id as string);
      gsap.to(this.controls.target, {
        x: robot.position.x,
        y: 0,
        z: robot.position.z,
        duration: 0.65,
        ease: 'power3.out',
        overwrite: true,
      });
      return;
    }
    const shelf = this.findShelfAtEvent(event);
    if (shelf) this.props.onSelectShelf?.(shelf.userData.id as string);
  };

  private onPointerMove = (event: PointerEvent): void => {
    const robot = this.findRobotAtEvent(event);
    const nextId = robot?.userData.id as string | undefined;
    if ((nextId ?? null) === this.hoveredRobotId) return;
    this.hoveredRobotId = nextId ?? null;
    this.renderer.domElement.style.cursor = nextId ? 'pointer' : '';
    this.refreshRobotPresentation();
  };

  private onVisibilityChange = (): void => {
    if (document.visibilityState === 'hidden') {
      cancelAnimationFrame(this.animId);
      this.animId = 0;
    } else if (!this.animId) {
      this.clock.getDelta();
      this.animate();
    }
  };

  resetCamera(): void {
    gsap.to(this.controls.target, {
      x: this.worldW / 2,
      y: 0,
      z: this.worldH / 2,
      duration: 0.45,
      ease: 'power2.out',
    });
    gsap.to(this.camera.position, {
      x: this.worldW / 2 + 7.5,
      y: 9.5,
      z: this.worldH / 2 + 10.5,
      duration: 0.45,
      ease: 'power2.out',
    });
  }

  topView(): void {
    gsap.to(this.controls.target, {
      x: this.worldW / 2,
      y: 0,
      z: this.worldH / 2,
      duration: 0.4,
      ease: 'power2.out',
    });
    gsap.to(this.camera.position, {
      x: this.worldW / 2,
      y: 16,
      z: this.worldH / 2 + 0.01,
      duration: 0.4,
      ease: 'power2.out',
    });
  }

  resize(width: number, height: number): void {
    if (width <= 0 || height <= 0) return;
    const aspect = width / height;
    const viewSize = Math.max(this.worldH + VIEW_PADDING * 2, (this.worldW + VIEW_PADDING * 2) / aspect);
    this.camera.left = (-viewSize * aspect) / 2;
    this.camera.right = (viewSize * aspect) / 2;
    this.camera.top = viewSize / 2;
    this.camera.bottom = -viewSize / 2;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(width, height);
    this.labelRenderer.setSize(width, height);
  }

  private animate = (): void => {
    this.animId = requestAnimationFrame(this.animate);
    const delta = Math.min(this.clock.getDelta(), 0.1);
    const elapsed = this.clock.elapsedTime;

    // 瀵偓閸欐垶膩瀵骏绱板В?0.5s 娑撳﹥濮ゆ稉鈧▎鈩冭閺屾挾绮虹拋鈽呯礄FPS / DrawCalls / Triangles / 閸︾儤娅欑€电钖勯弫甯礆
    this.statsFrameCount += 1;
    this.statsFrameTime += delta;
    this.statsEmitElapsed += delta;
    if (this.statsEmitElapsed >= 0.5 && !import.meta.env.PROD) {
      const fps = this.statsFrameCount / Math.max(this.statsFrameTime, 0.001);
      const renderInfo = this.renderer.info;
      const objects = this.scene.children.reduce(
        (count, root) => count + root.children.length,
        0,
      );
      window.dispatchEvent(
        new CustomEvent('sim-3d-stats', {
          detail: {
            fps,
            drawCalls: renderInfo.render.calls,
            triangles: renderInfo.render.triangles,
            sceneObjects: objects,
            agvCount: this.agvMap.size,
            rackCount: (this.props.shelves ?? []).length,
            cameraPosition: `${this.camera.position.x.toFixed(1)},${this.camera.position.y.toFixed(1)},${this.camera.position.z.toFixed(1)}`,
            webglVersion: this.renderer.getContext().getParameter(
              this.renderer.getContext().VERSION,
            ),
          },
        }),
      );
      this.statsFrameCount = 0;
      this.statsFrameTime = 0;
      this.statsEmitElapsed = 0;
    }

    // Smooth AGV motion: single constant-velocity lerp across the measured tick interval
    // (replaces the previous double-lerp with exp(-12*dt) that finished 99% in 0.18s and froze).
    const rotAlpha = 1 - Math.exp(-7 * delta);
    for (const agv of this.agvMap.values()) {
      const startPos = agv.userData.startPosition as THREE.Vector3 | undefined;
      const target = agv.userData.targetPosition as THREE.Vector3 | undefined;
      const targetRotation = agv.userData.targetRotation as number | undefined;
      if (startPos && target) {
        const duration = Math.max(0.05, Number(agv.userData.moveDuration ?? 1.0));
        const nextElapsed = Math.min(duration, Number(agv.userData.moveElapsed ?? duration) + delta);
        agv.userData.moveElapsed = nextElapsed;
        const t = nextElapsed / duration;
        const prevX = agv.position.x;
        const prevZ = agv.position.z;
        agv.position.lerpVectors(startPos, target, t);
        const frameMoved = Math.hypot(agv.position.x - prevX, agv.position.z - prevZ);
        if (frameMoved > 0.0005) {
          agv.traverse((child) => {
            if (child.name === 'agv-wheel') child.rotation.z -= Math.min(frameMoved, 0.08) * 10;
          });
        }
      }
      if (targetRotation !== undefined) {
        const difference =
          THREE.MathUtils.euclideanModulo(targetRotation - agv.rotation.y + Math.PI, Math.PI * 2) -
          Math.PI;
        agv.rotation.y += difference * rotAlpha;
      }
    }

    // 閺堢儤顫懛鍌氬彠閼哄倸濮╅悽浼欑窗閹稿璞㈤惇鐔尖偓鐔峰閹恒劏绻橀敍鍫㈡祲娴ｅ秹鈹嶉崝銊﹀付閸掕泛娅掗敍?
    const animSpeed = this.simulationSpeed;
    if (this.props.running) {
      for (const arm of this.armMap.values()) {
        arm.animator.update(delta * animSpeed);
      }
      // Animate conveyor belt chevron textures & side status LEDs live
      const liveConvs = new Map((this.props.conveyors ?? []).map((cv) => [cv.id, cv]));
      const beltHasCargo = new Set((this.props.beltCargos ?? []).map((c) => c.conveyorId));
      for (const [id, convObj] of this.conveyorObjects) {
        const live = liveConvs.get(id);
        const isActive = live?.state === 'RUNNING' || beltHasCargo.has(id);
        const tex = convObj.userData?.beltTexture as THREE.CanvasTexture | undefined;
        if (tex) {
          const speedScale = isActive ? Math.max(0.55, Math.min(2.2, (live?.speed ?? 8) / 10)) : 0.14;
          tex.offset.x -= delta * speedScale * animSpeed * 0.55;
        }
        const ledMat = convObj.userData?.statusLedMat as THREE.MeshStandardMaterial | undefined;
        if (ledMat) {
          ledMat.emissiveIntensity = isActive ? 0.55 + Math.sin(elapsed * 4.2) * 0.2 : 0.12;
        }
      }
    }

    // Pulsing routes make activity readable without permanent text labels.
    for (const route of this.routeMap.values()) {
      const material = route.line.material as THREE.LineDashedMaterial;
      material.transparent = true;
      material.opacity = 0.62 + Math.sin(elapsed * 3.2) * 0.22;
    }

    // Fault flashing
    for (const agv of this.agvMap.values()) {
      updateFaultFlash(agv, elapsed);
    }

    // Charging particles
    for (const agv of this.agvMap.values()) {
      const particles = agv.getObjectByName('charge-particles') as THREE.Group | undefined;
      if (particles && particles.visible) {
        particles.children.forEach((child, i) => {
          if (child instanceof THREE.Mesh) {
            const angle = elapsed * 3 + (i / 6) * Math.PI * 2;
            child.position.x = Math.cos(angle) * 0.15;
            child.position.z = Math.sin(angle) * 0.15;
            child.position.y = 0.1 + Math.sin(elapsed * 2 + i) * 0.03;
          }
        });
      }
    }

    // Congestion pulsing
    this.congestionMeshes.forEach((mesh) => {
      const material = mesh.material as THREE.MeshBasicMaterial;
      const base = mesh.userData.baseOpacity as number;
      material.opacity =
        base +
        Math.sin(elapsed * 2 + (mesh.userData.pulseOffset as number)) * Math.min(base * 0.35, 0.12);
    });

    this.controls.update();
    this.renderer.render(this.scene, this.camera);
    this.labelRenderer.render(this.scene, this.camera);
  };

  // ============================================================
  // Cleanup
  // ============================================================

  private disposeObject(object: THREE.Object3D): void {
    object.traverse((child) => {
      if (child instanceof THREE.Mesh || child instanceof THREE.Line) {
        if (!child.userData?.sharedGlbGeometry) {
          child.geometry.dispose();
        }
        if (!child.userData?.sharedGlbMaterial) {
          const material = child.material;
          if (Array.isArray(material)) material.forEach((item) => item.dispose());
          else material.dispose();
        }
      }
    });
  }

  private disposeGroup(group: THREE.Group): void {
    [...group.children].forEach((child) => {
      group.remove(child);
      this.disposeObject(child);
    });
  }

  dispose(): void {
    cancelAnimationFrame(this.animId);
    this.unsubModelsReady?.();
    this.unsubModelsReady = null;
    this.entranceTL?.kill();
    for (const arm of this.armMap.values()) arm.animator.dispose();
    this.armMap.clear();
    document.removeEventListener('visibilitychange', this.onVisibilityChange);
    this.renderer.domElement.removeEventListener('pointerdown', this.onPointerDown);
    this.renderer.domElement.removeEventListener('pointermove', this.onPointerMove);
    this.disposeGroup(this.staticRoot);
    this.disposeGroup(this.routeRoot);
    this.disposeGroup(this.robotRoot);
    this.disposeGroup(this.congestionRoot);
    this.disposeGroup(this.stationBadgeRoot);
    this.disposeGroup(this.bufferRoot);
    this.disposeGroup(this.bufferStackRoot);
    this.conveyorObjects.clear();
    this.disposeGroup(this.labelRoot);
    this.disposeGroup(this.wallRoot);
    this.disposeGroup(this.doorRoot);
    this.disposeGroup(this.safetyRoot);
    this.disposeGroup(this.roadRoot);
    this.controls.dispose();
    this.scene.environment = null;
    this.envRT?.dispose();
    this.envRT = null;
    this.pmremGenerator?.dispose();
    this.pmremGenerator = null;
    this.renderer.dispose();
    this.labelRenderer.domElement.remove();
    if (this.container.contains(this.renderer.domElement))
      this.container.removeChild(this.renderer.domElement);
  }
}

// ============================================================
// 3D helpers for walls, doors, safety areas
// ============================================================

function createWallSegment(wall: WallSegment, transform: WarehouseTransform): THREE.Group {
  const group = new THREE.Group();
  const start = transform.point(wall.start.x, wall.start.y);
  const end = transform.point(wall.end.x, wall.end.y);

  const dx = end.x - start.x;
  const dz = end.z - start.z;
  const length = Math.sqrt(dx * dx + dz * dz);
  const angle = Math.atan2(dx, dz);

  // Cutaway digital-twin walls: enough height for spatial context without
  // hiding equipment in top/isometric views.
  const height3D =
    wall.type === WallType.EXTERIOR ? 0.52 : wall.type === WallType.INTERIOR ? 0.28 : 0.2;

  let color = '#94a3b8';
  if (wall.type === WallType.EXTERIOR) color = '#64748b';
  else if (wall.type === WallType.INTERIOR) color = '#cbd5e1';
  else if (wall.type === WallType.FIRE_EXIT) color = '#ef4444';
  else if (wall.type === WallType.PERSONNEL_GATE) color = '#22c55e';

  const wallMesh = new THREE.Mesh(
    new THREE.BoxGeometry(wall.type === WallType.EXTERIOR ? 0.075 : 0.045, height3D, length),
    new THREE.MeshStandardMaterial({
      color,
      roughness: 0.55,
      metalness: 0.12,
      transparent: true,
      opacity: wall.type === WallType.EXTERIOR ? 0.84 : 0.62,
    }),
  );
  wallMesh.position.set((start.x + end.x) / 2, height3D / 2, (start.z + end.z) / 2);
  wallMesh.rotation.y = -angle;
  wallMesh.castShadow = true;
  wallMesh.receiveShadow = true;
  group.add(wallMesh);

  return group;
}

function createDoor(door: Door, transform: WarehouseTransform, worldW: number): THREE.Group {
  const group = new THREE.Group();
  const pos = transform.point(door.position.x, door.position.y);

  let color = '#f59e0b';
  if (door.type === DoorType.PERSONNEL) color = '#22c55e';
  else if (door.type === DoorType.FIRE_EXIT) color = '#ef4444';

  // Door frame
  const frame = new THREE.Mesh(
    new THREE.BoxGeometry(0.08, 0.5, (door.width / 1200) * worldW),
    new THREE.MeshStandardMaterial({
      color,
      emissive: color,
      emissiveIntensity: 0.2,
      transparent: true,
      opacity: 0.7,
    }),
  );
  frame.position.set(pos.x, 0.25, pos.z);
  group.add(frame);

  // Door indicator light
  const light = new THREE.Mesh(
    new THREE.SphereGeometry(0.03, 8, 8),
    new THREE.MeshBasicMaterial({ color: door.isOpen ? '#22c55e' : '#ef4444' }),
  );
  light.position.set(pos.x, 0.55, pos.z);
  group.add(light);

  return group;
}

function createSafetyArea(
  area: { x: number; y: number; w: number; h: number },
  transform: WarehouseTransform,
): THREE.Group {
  const group = new THREE.Group();
  const center = transform.point(area.x + area.w / 2, area.y + area.h / 2);
  const { width: w3, height: h3 } = transform.size(area.w, area.h);

  // Dashed boundary
  const geo = new THREE.PlaneGeometry(w3, h3);
  const mat = new THREE.MeshBasicMaterial({
    color: '#f59e0b',
    transparent: true,
    opacity: 0.06,
    side: THREE.DoubleSide,
  });
  const plane = new THREE.Mesh(geo, mat);
  plane.rotation.x = -Math.PI / 2;
  plane.position.set(center.x, 0.03, center.z);
  group.add(plane);

  // Dashed border line
  const edges = new THREE.EdgesGeometry(new THREE.PlaneGeometry(w3, h3));
  const lineMat = new THREE.LineDashedMaterial({
    color: '#f59e0b',
    dashSize: 0.15,
    gapSize: 0.08,
    transparent: true,
    opacity: 0.5,
  });
  const border = new THREE.LineSegments(edges, lineMat);
  border.rotation.x = -Math.PI / 2;
  border.position.set(center.x, 0.04, center.z);
  border.computeLineDistances();
  group.add(border);

  return group;
}
