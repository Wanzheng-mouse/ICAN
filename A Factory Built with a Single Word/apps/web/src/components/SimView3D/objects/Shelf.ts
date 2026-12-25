import * as THREE from 'three';
import type { WarehouseTransform } from '../WarehouseTransform';

/**
 * Creates a realistic high-bay shelf unit with multiple levels and slots.
 * Matches the warehouseFactory shelf zone layout.
 */
export function createShelf(
  x: number, y: number, w: number, h: number,
  color: string, transform: WarehouseTransform,
  levels: number = 4,
): THREE.Group {
  const group = new THREE.Group();
  const center = transform.point(x + w / 2, y + h / 2);
  const { width: w3, height: h3 } = transform.size(w, h);

  const rackHeight = 2.15;
  const uprightMat = new THREE.MeshStandardMaterial({ color: '#334155', roughness: 0.38, metalness: 0.72 });
  const beamMat = new THREE.MeshStandardMaterial({ color, roughness: 0.34, metalness: 0.58 });
  const deckMat = new THREE.MeshStandardMaterial({ color: '#64748b', roughness: 0.48, metalness: 0.68 });
  // Muted industrial packaging colors keep shelves readable without turning
  // every occupied cell into a neon stripe in the overview camera.

  // Open pallet-rack construction: visible uprights and beams rather than
  // opaque white slabs. This keeps the high-bay storage readable at overview
  // scale and makes every bay look physically accessible from an aisle.
  const bayCount = Math.max(3, Math.round(w / 58));
  const bayWidth = w3 / bayCount;
  for (let bay = 0; bay <= bayCount; bay += 1) {
    const x = center.x - w3 / 2 + bay * bayWidth;
    for (const zOffset of [-h3 / 2, h3 / 2]) {
      const upright = new THREE.Mesh(new THREE.BoxGeometry(0.04, rackHeight, 0.04), uprightMat);
      upright.position.set(x, rackHeight / 2, center.z + zOffset);
      upright.castShadow = true;
      group.add(upright);
    }
  }

  // 货物挂载点（bay × level 网格）：由 SimScene 根据 RackSlot.cargoIds 动态填充，
  // 不再静态生成货物（出库减少 / 入库增加由引擎 RackSlot 驱动）。
  const cargoMounts: Array<{ x: number; y: number; z: number }> = [];
  for (let level = 0; level < levels; level += 1) {
    const levelY = 0.12 + level * (rackHeight - 0.16) / levels;
    for (const zOffset of [-h3 / 2, h3 / 2]) {
      const rail = new THREE.Mesh(new THREE.BoxGeometry(w3, 0.055, 0.045), beamMat);
      rail.position.set(center.x, levelY, center.z + zOffset);
      rail.castShadow = true;
      group.add(rail);
    }
    for (let bay = 0; bay < bayCount; bay += 1) {
      const x = center.x - w3 / 2 + (bay + 0.5) * bayWidth;
      const deck = new THREE.Mesh(new THREE.BoxGeometry(bayWidth * 0.78, 0.018, h3 * 0.78), deckMat);
      deck.position.set(x, levelY - 0.012, center.z);
      deck.receiveShadow = true;
      group.add(deck);
      cargoMounts.push({ x, y: levelY + 0.095, z: center.z });
    }
  }

  group.userData.kind = 'warehouse-rack';
  group.userData.cargoMounts = cargoMounts;
  group.userData.dynamicCargos = [];

  const braceMaterial = new THREE.MeshStandardMaterial({ color: '#475569', roughness: 0.42, metalness: 0.78 });
  const yAxis = new THREE.Vector3(0, 1, 0);
  const addBrace = (start: THREE.Vector3, end: THREE.Vector3) => {
    const direction = end.clone().sub(start);
    const brace = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.012, direction.length(), 6), braceMaterial);
    brace.position.copy(start).add(end).multiplyScalar(0.5);
    brace.quaternion.setFromUnitVectors(yAxis, direction.clone().normalize());
    brace.castShadow = true;
    group.add(brace);
  };
  for (let bay = 0; bay < bayCount; bay += 1) {
    const left = center.x - w3 / 2 + bay * bayWidth;
    const right = left + bayWidth;
    addBrace(new THREE.Vector3(left, 0.14, center.z - h3 / 2), new THREE.Vector3(right, rackHeight - 0.12, center.z - h3 / 2));
    addBrace(new THREE.Vector3(right, 0.14, center.z - h3 / 2), new THREE.Vector3(left, rackHeight - 0.12, center.z - h3 / 2));
  }
  const rackHeader = new THREE.Mesh(new THREE.BoxGeometry(Math.min(w3 * 0.42, 0.9), 0.13, 0.045), beamMat);
  rackHeader.position.set(center.x, rackHeight + 0.1, center.z + h3 / 2);
  rackHeader.castShadow = true;
  group.add(rackHeader);

  return group;
}

/**
 * Creates a stacker crane for high-bay storage.
 * Features: vertical rail, horizontal beam, lifting mechanism, fork.
 */
export function createStackerCrane(
  x: number, y: number, transform: WarehouseTransform,
  color: string = '#eab308',
): THREE.Group {
  const group = new THREE.Group();
  const pos = transform.point(x, y);
  const cx = pos.x;
  const cz = pos.z;

  const railMat = new THREE.MeshStandardMaterial({ color: '#475569', roughness: 0.4, metalness: 0.8 });
  const craneMat = new THREE.MeshStandardMaterial({ color, roughness: 0.3, metalness: 0.6 });
  const darkMat = new THREE.MeshStandardMaterial({ color: '#1e293b', roughness: 0.5, metalness: 0.4 });

  // Vertical rail (runs along aisle)
  const rail = new THREE.Mesh(new THREE.BoxGeometry(0.03, 2.5, 0.03), railMat);
  rail.position.set(cx, 1.25, cz);
  rail.castShadow = true;
  group.add(rail);

  // Base plate
  const base = new THREE.Mesh(new THREE.BoxGeometry(0.2, 0.03, 0.2), darkMat);
  base.position.set(cx, 0.015, cz);
  base.castShadow = true;
  group.add(base);

  // Cross beam (horizontal)
  const beam = new THREE.Mesh(new THREE.BoxGeometry(0.02, 0.03, 0.6), railMat);
  beam.position.set(cx, 0.3, cz);
  group.add(beam);

  // Lifting carriage
  const carriage = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.06, 0.08), craneMat);
  carriage.position.set(cx, 0.5, cz);
  carriage.castShadow = true;
  carriage.name = 'crane-carriage';
  group.add(carriage);

  // Fork mechanism
  const fork = new THREE.Mesh(new THREE.BoxGeometry(0.3, 0.02, 0.02), darkMat);
  fork.position.set(cx + 0.15, 0.5, cz);
  group.add(fork);

  // Status LED
  const led = new THREE.Mesh(
    new THREE.SphereGeometry(0.02, 8, 8),
    new THREE.MeshStandardMaterial({ color: '#22c55e', emissive: '#22c55e', emissiveIntensity: 0.5 }),
  );
  led.position.set(cx, 2.5, cz);
  group.add(led);

  return group;
}

function createConveyorBeltTexture(accentHex: string): THREE.CanvasTexture | null {
  if (typeof document === 'undefined') return null;
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 64;
  const ctx = canvas.getContext('2d');
  if (!ctx) return null;

  ctx.fillStyle = '#2d3540';
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  // Subtle metallic roller slats
  for (let x = 0; x < canvas.width; x += 32) {
    ctx.fillStyle = '#3b4553';
    ctx.fillRect(x, 0, 12, canvas.height);
    ctx.fillStyle = 'rgba(255,255,255,0.06)';
    ctx.fillRect(x, 0, 2, canvas.height);
  }

  // Directional chevrons pointing +X (flow direction)
  ctx.strokeStyle = accentHex;
  ctx.lineWidth = 4;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  ctx.globalAlpha = 0.72;
  for (let x = 24; x < canvas.width; x += 64) {
    ctx.beginPath();
    ctx.moveTo(x - 10, 16);
    ctx.lineTo(x + 8, 32);
    ctx.lineTo(x - 10, 48);
    ctx.stroke();
  }
  ctx.globalAlpha = 1.0;

  const texture = new THREE.CanvasTexture(canvas);
  texture.wrapS = THREE.RepeatWrapping;
  texture.wrapT = THREE.ClampToEdgeWrapping;
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

/**
 * Creates a conveyor belt section with animated roller/chevron texture and status rail.
 */
export function createConveyor(
  x: number, y: number, length: number, transform: WarehouseTransform,
  color: string = '#64748b',
  conveyorId = '',
): THREE.Group {
  const group = new THREE.Group();
  const center = transform.point(x, y);
  const { width: w3 } = transform.size(length, 0);
  const isInbound = conveyorId.toLowerCase().includes('inbound');
  const accentHex = isInbound ? '#d99b66' : '#5ea882';

  const frameMat = new THREE.MeshStandardMaterial({ color, roughness: 0.55, metalness: 0.45 });
  const beltTex = createConveyorBeltTexture(accentHex);
  if (beltTex) {
    beltTex.repeat.set(Math.max(2, Math.round(w3 * 1.4)), 1);
  }
  const beltMat = new THREE.MeshStandardMaterial({
    color: beltTex ? '#ffffff' : '#334155',
    map: beltTex ?? undefined,
    roughness: 0.72,
    metalness: 0.12,
  });

  // Support legs
  for (const xOff of [-length / 3, 0, length / 3]) {
    const leg = new THREE.Mesh(new THREE.BoxGeometry(0.03, 0.3, 0.32), frameMat);
    const p = transform.point(x + xOff, y);
    leg.position.set(p.x, 0.15, p.z);
    group.add(leg);
  }

  // Belt surface
  const belt = new THREE.Mesh(new THREE.BoxGeometry(w3, 0.025, 0.35), beltMat);
  belt.position.set(center.x, 0.32, center.z);
  belt.receiveShadow = true;
  belt.name = 'conveyor-belt-surface';
  group.add(belt);

  // Side rails + thin directional LED accent strip
  const statusLedMat = new THREE.MeshStandardMaterial({
    color: accentHex,
    emissive: accentHex,
    emissiveIntensity: 0.25,
    roughness: 0.35,
  });
  for (const zOff of [-0.185, 0.185]) {
    const rail = new THREE.Mesh(new THREE.BoxGeometry(w3, 0.045, 0.025), frameMat);
    rail.position.set(center.x, 0.345, center.z + zOff);
    group.add(rail);
    const ledStrip = new THREE.Mesh(new THREE.BoxGeometry(w3 - 0.08, 0.014, 0.01), statusLedMat);
    ledStrip.position.set(center.x, 0.372, center.z + zOff);
    ledStrip.name = 'conveyor-led-strip';
    group.add(ledStrip);
  }

  group.userData = {
    ...group.userData,
    beltTexture: beltTex,
    statusLedMat,
    accentHex,
    isInbound,
  };

  return group;
}

/**
 * Creates a charger station.
 */
export function createCharger(
  x: number, y: number, transform: WarehouseTransform,
  color: string = '#10b981',
): THREE.Group {
  const group = new THREE.Group();
  const pos = transform.point(x, y);

  // Base platform
  const base = new THREE.Mesh(
    new THREE.CylinderGeometry(0.12, 0.14, 0.04, 12),
    new THREE.MeshStandardMaterial({ color: '#1e293b', roughness: 0.5 }),
  );
  base.position.set(pos.x, 0.02, pos.z);
  group.add(base);

  // Post
  const post = new THREE.Mesh(
    new THREE.BoxGeometry(0.08, 0.5, 0.08),
    new THREE.MeshStandardMaterial({ color: '#334155', roughness: 0.4, metalness: 0.7 }),
  );
  post.position.set(pos.x, 0.29, pos.z);
  post.castShadow = true;
  group.add(post);

  // Charging panel
  const panel = new THREE.Mesh(
    new THREE.BoxGeometry(0.06, 0.25, 0.02),
    new THREE.MeshStandardMaterial({ color, roughness: 0.3, metalness: 0.5 }),
  );
  panel.position.set(pos.x, 0.4, pos.z + 0.05);
  group.add(panel);

  // Status light
  const light = new THREE.Mesh(
    new THREE.SphereGeometry(0.03, 8, 8),
    new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 0.4 }),
  );
  light.position.set(pos.x, 0.56, pos.z);
  group.add(light);

  return group;
}
