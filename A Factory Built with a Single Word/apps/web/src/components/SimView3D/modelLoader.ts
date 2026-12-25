import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';

export type ModelKey =
  | 'tote_amr'
  | 'pallet_amr'
  | 'heavy_agv'
  | 'robot_arm'
  | 'robot_arm_cobot'
  | 'robot_arm_palletizer'
  | 'charger'
  | 'station';

const MODEL_PATHS: Record<ModelKey, string> = {
  tote_amr: '/models/tote_amr.glb',
  pallet_amr: '/models/pallet_amr.glb',
  heavy_agv: '/models/heavy_agv.glb',
  robot_arm: '/models/robot_arm.glb',
  robot_arm_cobot: '/models/robot_arm_cobot.glb',
  robot_arm_palletizer: '/models/robot_arm_palletizer.glb',
  charger: '/models/charger.glb',
  station: '/models/station.glb',
};

const templateCache = new Map<ModelKey, THREE.Group>();
const failedKeys = new Set<ModelKey>();
let preloadPromise: Promise<void> | null = null;
const readyListeners = new Set<() => void>();

/** Clone materials on meshes whose names indicate dynamic runtime state coloring. */
function isMutableIndicator(name: string): boolean {
  return (
    name.startsWith('status-ring')
    || name.startsWith('status-led')
    || name.startsWith('floor-glow')
    || name.startsWith('charger-status-light')
    || name.startsWith('charger-floor-led')
    || name.startsWith('station-status-light')
  );
}

export function onModelsReady(listener: () => void): () => void {
  if (templateCache.size === Object.keys(MODEL_PATHS).length) {
    listener();
    return () => undefined;
  }
  readyListeners.add(listener);
  return () => {
    readyListeners.delete(listener);
  };
}

export function preloadWarehouseModels(): Promise<void> {
  if (preloadPromise) return preloadPromise;

  // In Node / Vitest jsdom there is no WebGL/fetch asset server for /models/*.glb
  if (typeof window === 'undefined' || typeof fetch === 'undefined') {
    preloadPromise = Promise.resolve();
    return preloadPromise;
  }

  const loader = new GLTFLoader();
  const entries = Object.entries(MODEL_PATHS) as Array<[ModelKey, string]>;

  preloadPromise = Promise.all(
    entries.map(
      ([key, url]) =>
        new Promise<void>((resolve) => {
          loader.load(
            url,
            (gltf) => {
              const root = gltf.scene;
              root.traverse((obj) => {
                if (obj instanceof THREE.Mesh) {
                  obj.castShadow = !obj.name.startsWith('floor-glow');
                  obj.receiveShadow = true;
                  if (obj.name.startsWith('floor-glow') && obj.material instanceof THREE.MeshStandardMaterial) {
                    obj.material.transparent = true;
                    obj.material.opacity = 0.24;
                    obj.material.depthWrite = false;
                  }
                }
              });
              templateCache.set(key, root);
              resolve();
            },
            undefined,
            () => {
              failedKeys.add(key);
              resolve();
            },
          );
        }),
    ),
  ).then(() => {
    readyListeners.forEach((fn) => fn());
    readyListeners.clear();
  });

  return preloadPromise;
}

export function isModelLoaded(key: ModelKey): boolean {
  return templateCache.has(key);
}

export function cloneWarehouseModel(key: ModelKey): THREE.Group | null {
  const source = templateCache.get(key);
  if (!source) return null;

  const clone = source.clone(true);
  // Ensure each cloned instance owns its own mutable indicator materials
  // and mark meshes as sharing cached GLB geometries so scene resets never dispose them.
  clone.traverse((obj) => {
    if (obj instanceof THREE.Mesh) {
      obj.castShadow = !obj.name.startsWith('floor-glow');
      obj.receiveShadow = true;
      obj.userData.sharedGlbGeometry = true;
      if (isMutableIndicator(obj.name)) {
        if (Array.isArray(obj.material)) {
          obj.material = obj.material.map((m) => m.clone());
        } else if (obj.material) {
          obj.material = obj.material.clone();
        }
      } else {
        obj.userData.sharedGlbMaterial = true;
      }
    }
  });

  const wrapper = new THREE.Group();
  wrapper.name = `glb-${key}`;
  wrapper.add(clone);
  return wrapper;
}

export function hasAnyModelFailed(): boolean {
  return failedKeys.size > 0;
}
