import * as THREE from 'three';
import type { WarehouseTransform } from '../WarehouseTransform';

/**
 * 工作站 / 充电桩 3D 标记 — 增强版
 * 充电桩：立柱 + 发光球 + 占用指示 + 排队 AGV 标记
 * 工位：平台 + 状态灯 + 排队指示
 */
export function createStation(
  x: number,
  y: number,
  label: string,
  type: string,
  color: string,
  transform: WarehouseTransform,
  isCharger = false,
): THREE.Group {
  const group = new THREE.Group();
  const position = transform.point(x, y);
  const cx = position.x;
  const cz = position.z;
  group.userData = { label, stationType: type, isStation: true };

  const metal = new THREE.MeshStandardMaterial({ color: '#334155', roughness: 0.34, metalness: 0.72 });
  const dark = new THREE.MeshStandardMaterial({ color: '#0f172a', roughness: 0.5, metalness: 0.45 });
  const surface = new THREE.MeshStandardMaterial({ color: '#cbd5e1', roughness: 0.58, metalness: 0.22 });
  const accent = new THREE.MeshStandardMaterial({ color, roughness: 0.3, metalness: 0.5 });
  const emissive = new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 0.65 });
  const box = (w: number, h: number, d: number, material: THREE.Material, px: number, py: number, pz: number, name = '') => {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), material);
    mesh.position.set(cx + px, py, cz + pz);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    mesh.name = name;
    group.add(mesh);
    return mesh;
  };

  const footprint = new THREE.Mesh(
    new THREE.RingGeometry(0.36, 0.43, 4),
    new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.25, side: THREE.DoubleSide }),
  );
  footprint.rotation.set(-Math.PI / 2, 0, Math.PI / 4);
  footprint.position.set(cx, 0.006, cz);
  group.add(footprint);

  if (type === 'charge' || isCharger) {
    box(0.52, 0.035, 0.4, dark, 0, 0.018, 0);
    box(0.18, 0.66, 0.18, metal, 0.14, 0.35, -0.04);
    box(0.035, 0.28, 0.22, accent, 0.03, 0.42, 0.065);
    box(0.06, 0.018, 0.3, emissive, -0.16, 0.045, 0, 'charger-floor-led');
    const display = box(0.13, 0.11, 0.012, dark, 0.03, 0.5, 0.18);
    display.material = new THREE.MeshStandardMaterial({ color: '#07111f', emissive: '#22d3ee', emissiveIntensity: 0.35 });
  } else if (type === 'inbound' || type === 'outbound' || type === 'recv' || type === 'ship') {
    box(0.78, 0.055, 0.48, metal, 0, 0.03, 0);
    box(0.68, 0.025, 0.36, surface, 0, 0.07, 0);
    box(0.08, 0.14, 0.5, accent, -0.36, 0.1, 0);
    box(0.08, 0.14, 0.5, accent, 0.36, 0.1, 0);
    for (const z of [-0.13, 0, 0.13]) box(0.58, 0.012, 0.018, dark, 0, 0.09, z);
  } else if (type === 'qc') {
    box(0.7, 0.08, 0.4, metal, 0, 0.05, 0);
    box(0.62, 0.025, 0.32, surface, 0, 0.1, 0);
    box(0.035, 0.42, 0.035, accent, -0.26, 0.3, 0);
    box(0.035, 0.42, 0.035, accent, 0.26, 0.3, 0);
    box(0.55, 0.035, 0.035, accent, 0, 0.5, 0);
    const beam = box(0.5, 0.008, 0.008, emissive, 0, 0.28, 0, 'qc-scan-beam');
    (beam.material as THREE.MeshStandardMaterial).transparent = true;
    (beam.material as THREE.MeshStandardMaterial).opacity = 0.62;
  } else if (type === 'inbound_buffer' || type === 'outbound_buffer') {
    box(0.74, 0.035, 0.5, dark, 0, 0.02, 0);
    for (const px of [-0.24, 0, 0.24]) {
      box(0.18, 0.025, 0.34, surface, px, 0.05, 0);
      box(0.14, 0.1, 0.2, accent, px, 0.115, 0);
    }
    for (const px of [-0.37, 0.37]) for (const pz of [-0.25, 0.25]) box(0.025, 0.2, 0.025, metal, px, 0.1, pz);
  } else if (type === 'sort') {
    const base = new THREE.Mesh(new THREE.CylinderGeometry(0.3, 0.34, 0.09, 16), metal);
    base.position.set(cx, 0.055, cz); base.castShadow = true; group.add(base);
    const carousel = new THREE.Mesh(new THREE.CylinderGeometry(0.26, 0.26, 0.035, 20), accent);
    carousel.position.set(cx, 0.12, cz); carousel.castShadow = true; carousel.name = 'sort-carousel'; group.add(carousel);
    for (let i = 0; i < 3; i += 1) {
      const chute = box(0.28, 0.025, 0.12, surface, 0, 0.1, 0);
      chute.rotation.y = (i / 3) * Math.PI * 2;
      chute.position.x += Math.cos(chute.rotation.y) * 0.28;
      chute.position.z += Math.sin(chute.rotation.y) * 0.28;
    }
  } else if (type === 'maintenance') {
    box(0.78, 0.04, 0.5, dark, 0, 0.025, 0);
    box(0.18, 0.52, 0.18, metal, -0.25, 0.28, -0.12);
    box(0.16, 0.18, 0.02, accent, -0.25, 0.36, 0.095);
    box(0.035, 0.58, 0.035, accent, 0.26, 0.3, -0.17);
    box(0.035, 0.58, 0.035, accent, 0.26, 0.3, 0.17);
    box(0.035, 0.035, 0.38, accent, 0.26, 0.58, 0);
  } else {
    box(0.7, 0.055, 0.44, metal, 0, 0.03, 0);
    box(0.62, 0.035, 0.36, surface, 0, 0.075, 0);
    for (const px of [-0.27, 0.27]) for (const pz of [-0.16, 0.16]) box(0.025, 0.32, 0.025, metal, px, 0.22, pz);
    if (type === 'pick') {
      for (let i = 0; i < 3; i += 1) box(0.15, 0.12, 0.12, i === 1 ? accent : dark, -0.18 + i * 0.18, 0.2, -0.11);
      box(0.13, 0.1, 0.02, emissive, 0.23, 0.26, 0.2);
    } else {
      box(0.24, 0.16, 0.2, new THREE.MeshStandardMaterial({ color: '#b7793f', roughness: 0.88 }), 0, 0.17, 0);
      box(0.012, 0.17, 0.21, dark, 0, 0.18, 0);
    }
  }

  const statusPost = box(0.025, 0.28, 0.025, metal, 0.32, 0.19, -0.18);
  statusPost.castShadow = true;
  const indicator = new THREE.Mesh(new THREE.SphereGeometry(0.035, 12, 10), emissive);
  indicator.position.set(cx + 0.32, 0.35, cz - 0.18);
  indicator.name = type === 'charge' || isCharger ? 'charger-status-light' : 'station-status-light';
  group.add(indicator);
  return group;
}

/**
 * 拥堵热区 — 增强版 (带平均等待时间标签)
 */
export function createCongestion(
  x: number,
  y: number,
  radius: number,
  intensity: number,
  transform: WarehouseTransform,
  _avgWaitSeconds = 0,
): THREE.Mesh {
  const position = transform.point(x, y);
  const cx = position.x;
  const cz = position.z;
  const r = transform.size(radius, radius).width;

  const ring = new THREE.Mesh(
    new THREE.RingGeometry(0, r, 32),
    new THREE.MeshBasicMaterial({
      color: intensity > 0.6 ? '#ef4444' : '#f59e0b',
      transparent: true,
      opacity: intensity * 0.35,
      side: THREE.DoubleSide,
    }),
  );
  ring.rotation.x = -Math.PI / 2;
  ring.position.set(cx, 0.04, cz);
  ring.userData = { baseOpacity: intensity * 0.35, pulseOffset: (x + y) / 100 };

  return ring;
}

/**
 * 缓冲区可视化
 */
export function createBufferZone(
  x: number,
  y: number,
  w: number,
  h: number,
  color: string,
  transform: WarehouseTransform,
): THREE.Group {
  const group = new THREE.Group();
  const center = transform.point(x + w / 2, y + h / 2);
  const { width: w3, height: h3 } = transform.size(w, h);

  // 半透明地面
  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(w3, h3),
    new THREE.MeshStandardMaterial({
      color,
      transparent: true,
      opacity: 0.1,
      roughness: 1,
    }),
  );
  floor.rotation.x = -Math.PI / 2;
  floor.position.set(center.x, 0.01, center.z);
  group.add(floor);

  // 虚线边框
  const edges = new THREE.EdgesGeometry(new THREE.PlaneGeometry(w3, h3));
  const border = new THREE.LineSegments(
    edges,
    new THREE.LineDashedMaterial({
      color,
      dashSize: 0.15,
      gapSize: 0.1,
      transparent: true,
      opacity: 0.5,
    }),
  );
  border.rotation.x = -Math.PI / 2;
  border.position.set(center.x, 0.02, center.z);
  border.computeLineDistances();
  group.add(border);

  return group;
}
