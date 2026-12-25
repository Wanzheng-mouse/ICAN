/**
 * 高保真 SVG 工厂/仓库插画
 * 用于 Hero、模板卡、案例卡等场景
 * 特点：分层结构、丰富细节、动画点缀
 */

interface HeroIllustrationProps {
  variant?:
    | 'warehouse'
    | 'ecom'
    | 'coldchain'
    | '3c'
    | 'medical'
    | 'medical_report'
    | 'agv'
    | 'arm'
    | 'isometric'
    | 'symmetric_dual_end_v1'
    | 'pallet_highbay_v1'
    | 'compact_cold_3c_v1';
  height?: number;
  className?: string;
}

export function HeroIllustration({ variant = 'warehouse', height = 240, className }: HeroIllustrationProps) {
  if (variant === 'agv') return <AgvIllustration height={height} className={className} />;
  if (variant === 'arm') return <ArmIllustration height={height} className={className} />;
  if (variant === 'medical_report') return <MedicalReportIllustration height={height} className={className} />;
  if (variant === 'isometric') return <IsometricWarehouseIllustration height={height} className={className} />;
  return <WarehouseIllustration variant={variant} height={height} className={className} />;
}

/**
 * Hero 区专用的 3D 等距视角仓库插画 —— 对齐 Front-images/image01：
 * - 等距投影（30° 倾角）的工厂车间
 * - 高密度货架（带货物）
 * - AGV + 机械臂 + 充电桩
 * - 地面网格 + 顶灯 + 数据流粒子
 */
function IsometricWarehouseIllustration({ height, className }: { height: number; className?: string }) {
  // True 2:1 isometric projection: x -> right-down, y -> left-down, z -> up
  const OX = 320;
  const OY = 112;
  const iso = (x: number, y: number, z = 0): [number, number] => [
    OX + (x - y) * 26,
    OY + (x + y) * 13 - z * 16,
  ];
  const pts = (list: Array<[number, number, number]>) =>
    list.map(([x, y, z]) => {
      const [px, py] = iso(x, y, z);
      return `${px.toFixed(1)},${py.toFixed(1)}`;
    }).join(' ');

  const Box = ({
    x, y, z, w, d, h, top, left, right, stroke = 'rgba(0,0,0,0.18)', sw = 0.5,
  }: {
    x: number; y: number; z: number; w: number; d: number; h: number;
    top: string; left: string; right: string; stroke?: string; sw?: number;
  }) => (
    <g stroke={stroke} strokeWidth={sw} strokeLinejoin="round">
      <polygon points={pts([[x, y + d, z], [x + w, y + d, z], [x + w, y + d, z + h], [x, y + d, z + h]])} fill={left} />
      <polygon points={pts([[x + w, y, z], [x + w, y + d, z], [x + w, y + d, z + h], [x + w, y, z + h]])} fill={right} />
      <polygon points={pts([[x, y, z + h], [x + w, y, z + h], [x + w, y + d, z + h], [x, y + d, z + h]])} fill={top} />
    </g>
  );

  const cargoPalette: Array<[string, string, string]> = [
    ['#e0b484', '#bd8856', '#9b6b3e'],
    ['#8ebfa8', '#60967d', '#44725d'],
    ['#b2c0d1', '#8195ad', '#5e7289'],
    ['#deb2a0', '#b87f69', '#945f4b'],
  ];

  const renderRack = (rx: number, ry: number, bays = 3, levels = 3, seed = 0) => {
    const bw = 0.9;
    const rd = 0.85;
    const lh = 0.92;
    const totalW = bays * bw;
    const totalH = levels * lh + 0.15;
    const items: React.ReactNode[] = [];
    // Back posts
    for (let b = 0; b <= bays; b++) {
      items.push(
        <Box key={`bp-${rx}-${b}`} x={rx + b * bw - 0.06} y={ry} z={0} w={0.12} d={0.12} h={totalH} top="#8f9aa6" left="#5f6b77" right="#46505a" sw={0.3} />,
      );
    }
    // Levels back-to-front
    for (let l = 0; l < levels; l++) {
      const lz = l * lh + 0.12;
      // Shelf deck
      items.push(
        <Box key={`dk-${rx}-${l}`} x={rx} y={ry} z={lz} w={totalW} d={rd} h={0.1} top="#7a8591" left="#535d67" right="#3d454d" sw={0.3} />,
      );
      // Totes/pallets on deck
      for (let b = 0; b < bays; b++) {
        if ((l + b + seed) % 5 === 4) continue;
        const [top, left, right] = cargoPalette[(l * 3 + b + seed) % cargoPalette.length];
        items.push(
          <Box
            key={`cg-${rx}-${l}-${b}`}
            x={rx + b * bw + 0.12}
            y={ry + 0.1}
            z={lz + 0.1}
            w={bw - 0.24}
            d={rd - 0.2}
            h={0.56}
            top={top}
            left={left}
            right={right}
          />,
        );
      }
    }
    // Front posts
    for (let b = 0; b <= bays; b++) {
      items.push(
        <Box key={`fp-${rx}-${b}`} x={rx + b * bw - 0.06} y={ry + rd - 0.12} z={0} w={0.12} d={0.12} h={totalH} top="#a7b2bd" left="#707d8a" right="#525d68" sw={0.3} />,
      );
    }
    return <g key={`rack-${rx}-${ry}`}>{items}</g>;
  };

  const renderAgv = (x: number, y: number, bodyTop: string, accent: string) => {
    const [cx, cy] = iso(x + 0.35, y + 0.28, 0.02);
    return (
      <g>
        <ellipse cx={cx} cy={cy + 3} rx="18" ry="8" fill="rgba(0,0,0,0.34)" />
        <Box x={x} y={y} z={0.05} w={0.78} d={0.56} h={0.26} top={bodyTop} left="#384047" right="#272d33" stroke="rgba(255,255,255,0.12)" sw={0.4} />
        <Box x={x + 0.16} y={y + 0.1} z={0.31} w={0.46} d={0.36} h={0.36} top="#e4b784" left="#bc8958" right="#96693d" />
        <circle cx={cx + 5} cy={cy - 1} r="2.2" fill={accent} />
      </g>
    );
  };

  const renderArm = (x: number, y: number) => {
    const [bx, by] = iso(x, y, 0.45);
    return (
      <g>
        <Box x={x - 0.32} y={y - 0.32} z={0} w={0.64} d={0.64} h={0.28} top="#6c757d" left="#495057" right="#343a40" />
        <circle cx={bx} cy={by + 2} r="7" fill="#c98b55" stroke="#5b3b20" strokeWidth="0.8" />
        <line x1={bx} y1={by} x2={bx - 13} y2={by - 20} stroke="#dfb07d" strokeWidth="5.5" strokeLinecap="round" />
        <circle cx={bx - 13} cy={by - 20} r="4.2" fill="#594a3f" />
        <line x1={bx - 13} y1={by - 20} x2={bx + 9} y2={by - 26} stroke="#e9c496" strokeWidth="4.4" strokeLinecap="round" />
        <circle cx={bx + 9} cy={by - 26} r="3" fill="#4e8c6e" />
        <line x1={bx + 9} y1={by - 24} x2={bx + 9} y2={by - 15} stroke="#a8b3be" strokeWidth="2" />
      </g>
    );
  };

  const [r1x, r1y] = iso(0.9, 5.2, 0.02);
  const [r2x, r2y] = iso(4.2, 5.2, 0.02);
  const [r3x, r3y] = iso(6.9, 4.1, 0.02);
  const [r4x, r4y] = iso(6.9, 2.2, 0.02);

  const [agvStartX, agvStartY] = iso(1.2, 5.6, 0.04);
  const [agvEndX, agvEndY] = iso(4.5, 5.6, 0.04);

  return (
    <svg
      viewBox="0 0 640 340"
      height={height}
      className={className}
      preserveAspectRatio="xMidYMid meet"
      style={{ width: '100%', height: '100%', display: 'block' }}
    >
      <defs>
        <radialGradient id="studio-glow" cx="50%" cy="54%" r="50%">
          <stop offset="0%" stopColor="rgba(196, 132, 76, 0.16)" />
          <stop offset="60%" stopColor="rgba(196, 132, 76, 0.05)" />
          <stop offset="100%" stopColor="rgba(196, 132, 76, 0)" />
        </radialGradient>
        <linearGradient id="slab-top" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#f8f0e4" />
          <stop offset="100%" stopColor="#e8dac7" />
        </linearGradient>
        <linearGradient id="belt-top" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor="#6f8b9c" />
          <stop offset="100%" stopColor="#526d7d" />
        </linearGradient>
      </defs>

      {/* Soft ambient radial warmth directly on transparent background */}
      <rect width="640" height="340" fill="url(#studio-glow)" />

      {/* Grounded warm drop shadow */}
      <polygon points={pts([[0.15, 0.35, -0.56], [8.32, 0.35, -0.56], [8.32, 8.12, -0.56], [0.15, 8.12, -0.56]])} fill="rgba(110, 78, 50, 0.14)" />

      {/* Raised isometric warehouse slab */}
      <Box x={0} y={0} z={-0.38} w={8.1} d={7.8} h={0.38} top="url(#slab-top)" left="#d9c6b0" right="#c2ab90" stroke="rgba(128, 94, 64, 0.22)" sw={0.7} />

      {/* Subtle architectural floor grid */}
      <g stroke="rgba(142, 108, 78, 0.16)" strokeWidth="0.7">
        {Array.from({ length: 9 }).map((_, i) => {
          const [ax, ay] = iso(i, 0, 0);
          const [bx, by] = iso(i, 7.8, 0);
          return <line key={`gx-${i}`} x1={ax} y1={ay} x2={bx} y2={by} />;
        })}
        {Array.from({ length: 9 }).map((_, i) => {
          const [ax, ay] = iso(0, i * 0.975, 0);
          const [bx, by] = iso(8.1, i * 0.975, 0);
          return <line key={`gy-${i}`} x1={ax} y1={ay} x2={bx} y2={by} />;
        })}
      </g>

      {/* Zone floor tints */}
      <polygon points={pts([[0.45, 0.5, 0.01], [7.6, 0.5, 0.01], [7.6, 2.95, 0.01], [0.45, 2.95, 0.01]])} fill="rgba(94, 134, 160, 0.11)" stroke="rgba(94, 134, 160, 0.32)" strokeWidth="0.8" />
      <polygon points={pts([[0.45, 6.25, 0.01], [2.4, 6.25, 0.01], [2.4, 7.4, 0.01], [0.45, 7.4, 0.01]])} fill="rgba(78, 140, 110, 0.14)" stroke="rgba(78, 140, 110, 0.42)" strokeWidth="0.8" />
      <polygon points={pts([[5.85, 6.25, 0.01], [7.6, 6.25, 0.01], [7.6, 7.4, 0.01], [5.85, 7.4, 0.01]])} fill="rgba(200, 138, 85, 0.14)" stroke="rgba(181, 131, 95, 0.42)" strokeWidth="0.8" />

      {/* Dashed AGV travel paths */}
      <path
        d={`M ${r1x} ${r1y} L ${r2x} ${r2y} L ${r3x} ${r3y} L ${r4x} ${r4y}`}
        fill="none"
        stroke="#b57c4a"
        strokeWidth="1.9"
        strokeDasharray="6 5"
        opacity="0.82"
      >
        <animate attributeName="stroke-dashoffset" from="22" to="0" dur="2.2s" repeatCount="indefinite" />
      </path>
      <circle cx={r1x} cy={r1y} r="3" fill="#4e8c6e" opacity="0.95" />
      <circle cx={r3x} cy={r3y} r="3" fill="#c4844c" opacity="0.95" />

      {/* Storage high-bay racks (strictly aligned, back-to-front painter's order) */}
      {renderRack(0.75, 0.75, 2, 3, 0)}
      {renderRack(3.15, 0.75, 2, 3, 1)}
      {renderRack(5.55, 0.75, 2, 3, 2)}

      {/* Central conveyor spine + pick station */}
      <Box x={1.25} y={3.72} z={0} w={5.3} d={0.62} h={0.34} top="url(#belt-top)" left="#3c5260" right="#2c3e4a" />
      <Box x={3.25} y={3.48} z={0} w={1.3} d={1.1} h={0.42} top="#e8d6c0" left="#bea58b" right="#9e856c" />
      {/* Moving cargo totes on conveyor */}
      <Box x={1.9} y={3.85} z={0.34} w={0.45} d={0.36} h={0.32} top="#8ec2aa" left="#5f947c" right="#44705c" />
      <Box x={4.95} y={3.85} z={0.34} w={0.45} d={0.36} h={0.32} top="#e5b884" left="#be8b52" right="#996b38" />

      {/* Articulated robotic arms flanking inbound/outbound conveyor ends */}
      {renderArm(1.7, 4.9)}
      {renderArm(6.2, 4.9)}

      {/* Receiving & shipping dock pads */}
      <Box x={0.65} y={6.45} z={0} w={1.4} d={0.78} h={0.22} top="#7fb89d" left="#4f876d" right="#3a6651" />
      <Box x={6.0} y={6.45} z={0} w={1.4} d={0.78} h={0.22} top="#e3b178" left="#ba8248" right="#916231" />

      {/* Charging station */}
      <Box x={3.55} y={6.55} z={0} w={0.52} d={0.42} h={0.95} top="#7bc49f" left="#4e8c6e" right="#35664e" />

      {/* Active AGVs */}
      <g>
        {renderAgv(1.2, 5.2, '#6fa091', '#72f0b5')}
        <animateTransform
          attributeName="transform"
          type="translate"
          values={`0 0; ${(agvEndX - agvStartX) * 0.35} ${(agvEndY - agvStartY) * 0.35}; 0 0`}
          dur="6s"
          repeatCount="indefinite"
        />
      </g>
      {renderAgv(4.8, 5.2, '#c79360', '#f5c76b')}
    </svg>
  );
}

function GoldenSpineBlueprint({
  height,
  className,
  rows,
  cols,
  bg,
  floor,
  border,
  rackColor,
  inColor,
  outColor,
  armColor,
  agvCount,
  chargerCount,
  badge,
  subBadge,
  agvLabel,
}: {
  height: number;
  className?: string;
  rows: number;
  cols: number;
  bg: string;
  floor: string;
  border: string;
  rackColor: string;
  inColor: string;
  outColor: string;
  armColor: string;
  agvCount: number;
  chargerCount: number;
  badge: string;
  subBadge: string;
  agvLabel: string;
}) {
  const innerX = 28;
  const innerW = 424;
  const rackGapX = 8;
  const rackW = (innerW - rackGapX * (cols - 1)) / cols;
  const rackH = rows >= 3 ? 13 : 16;
  const rowStep = rows >= 3 ? 18 : 22;
  const rackStartY = rows >= 3 ? 28 : 32;

  return (
    <svg viewBox="0 0 480 240" height={height || undefined} className={className} preserveAspectRatio="xMidYMid meet" style={{ width: '100%', height: height ? height : '100%', display: 'block', background: bg }}>
      <rect width="480" height="240" fill={bg} />
      <rect x="16" y="16" width="448" height="208" rx="8" fill={floor} stroke={border} strokeWidth="1.5" />
      {/* Orthogonal grid lines */}
      <g stroke={border} strokeWidth="0.4" opacity="0.28">
        {[92, 180, 240, 300, 388].map((x) => (
          <line key={`gx-${x}`} x1={x} y1="16" x2={x} y2="224" />
        ))}
        {[88, 128, 178].map((y) => (
          <line key={`gy-${y}`} x1="16" y1={y} x2="464" y2={y} />
        ))}
      </g>

      {/* Top High-Bay Storage Zone */}
      <rect x="22" y="22" width="436" height={rows >= 3 ? 64 : 58} rx="4" fill={rackColor} opacity="0.08" stroke={rackColor} strokeWidth="0.8" strokeDasharray="3 3" />
      {Array.from({ length: rows }).map((_, r) =>
        Array.from({ length: cols }).map((__, c) => {
          const rx = innerX + c * (rackW + rackGapX);
          const ry = rackStartY + r * rowStep;
          return (
            <g key={`rk-${r}-${c}`}>
              <rect x={rx} y={ry} width={rackW} height={rackH} rx="2" fill={rackColor} opacity="0.22" stroke={rackColor} strokeWidth="0.9" />
              <rect x={rx + 3} y={ry + 3} width={rackW * 0.28} height={rackH - 6} rx="1" fill={rackColor} opacity="0.72" />
              <rect x={rx + rackW * 0.36} y={ry + 3} width={rackW * 0.28} height={rackH - 6} rx="1" fill={armColor} opacity="0.65" />
              <rect x={rx + rackW * 0.69} y={ry + 3} width={rackW * 0.24} height={rackH - 6} rx="1" fill={inColor} opacity="0.6" />
            </g>
          );
        }),
      )}

      {/* Badge header */}
      <rect x="26" y="19" width="66" height="11" rx="3" fill={rackColor} opacity="0.88" />
      <text x="59" y="27" fontSize="6.8" fontWeight="700" fill="#fff" textAnchor="middle">{badge}</text>
      <text x="454" y="27" fontSize="6.8" fill={border} textAnchor="end" fontWeight="600">{subBadge}</text>

      {/* Orthogonal north lane */}
      <line x1="28" y1="96" x2="452" y2="96" stroke={border} strokeWidth="1.2" strokeDasharray="5 4" opacity="0.65" />

      {/* Paired Stations (North of Arms) */}
      {[104, 152].map((sx, idx) => (
        <rect key={`in-st-${idx}`} x={sx - 18} y="103" width="36" height="12" rx="2" fill={inColor} opacity="0.28" stroke={inColor} strokeWidth="0.9" />
      ))}
      <rect x="220" y="103" width="40" height="12" rx="2" fill="#8b9eb7" opacity="0.3" stroke="#64748b" strokeWidth="0.9" />
      <text x="240" y="111" fontSize="5.8" fill="#334155" textAnchor="middle" fontWeight="600">拣选</text>
      {[328, 376].map((sx, idx) => (
        <rect key={`out-st-${idx}`} x={sx - 18} y="103" width="36" height="12" rx="2" fill={outColor} opacity="0.28" stroke={outColor} strokeWidth="0.9" />
      ))}

      {/* Dual-end Arms (Inbound LOAD_AGV + Outbound UNLOAD_AGV, non-overlapping rings) */}
      {[104, 152].map((ax, idx) => (
        <g key={`in-arm-${idx}`} transform={`translate(${ax}, 134)`}>
          <circle r="13" fill={inColor} opacity="0.14" stroke={inColor} strokeWidth="0.8" strokeDasharray="2 2" />
          <circle r="4.5" fill={inColor} />
          <line x1="0" y1="0" x2="0" y2="-11" stroke={inColor} strokeWidth="2.2" strokeLinecap="round" />
          <circle cx="0" cy="-11" r="2" fill="#fff" stroke={inColor} strokeWidth="0.8" />
        </g>
      ))}
      {[328, 376].map((ax, idx) => (
        <g key={`out-arm-${idx}`} transform={`translate(${ax}, 134)`}>
          <circle r="13" fill={outColor} opacity="0.14" stroke={outColor} strokeWidth="0.8" strokeDasharray="2 2" />
          <circle r="4.5" fill={outColor} />
          <line x1="0" y1="0" x2="0" y2="11" stroke={outColor} strokeWidth="2.2" strokeLinecap="round" />
          <circle cx="0" cy="11" r="2" fill="#fff" stroke={outColor} strokeWidth="0.8" />
        </g>
      ))}

      {/* Zero-Gap Dock-Conveyor Spine */}
      <rect x="28" y="150" width="44" height="18" rx="2.5" fill={inColor} opacity="0.88" />
      <text x="50" y="161" fontSize="7" fontWeight="700" fill="#fff" textAnchor="middle">收货月台</text>
      <rect x="69" y="154" width="144" height="10" fill="#475569" opacity="0.86" />
      {[84, 114, 144, 174, 200].map((cx) => (
        <rect key={`ib-${cx}`} x={cx} y="156" width="8" height="6" rx="1" fill="#e5c49d" />
      ))}
      <rect x="210" y="148" width="60" height="22" rx="3" fill="#4e8c6e" opacity="0.92" />
      <text x="240" y="161" fontSize="6.8" fontWeight="700" fill="#fff" textAnchor="middle">分拣质检</text>
      <rect x="267" y="154" width="144" height="10" fill="#475569" opacity="0.86" />
      {[282, 314, 344, 374, 398].map((cx) => (
        <rect key={`ob-${cx}`} x={cx} y="156" width="8" height="6" rx="1" fill="#9ecfb3" />
      ))}
      <rect x="408" y="150" width="44" height="18" rx="2.5" fill={outColor} opacity="0.9" />
      <text x="430" y="161" fontSize="7" fontWeight="700" fill="#fff" textAnchor="middle">发货月台</text>

      {/* Orthogonal south main trunk + AGV fleet */}
      <line x1="28" y1="186" x2="452" y2="186" stroke={border} strokeWidth="1.2" strokeDasharray="5 4" opacity="0.65" />
      {Array.from({ length: Math.min(agvCount, 10) }).map((_, i) => {
        const count = Math.min(agvCount, 10);
        const ax = 48 + i * (320 / Math.max(count - 1, 1));
        const fill = i < count / 2 ? inColor : outColor;
        return (
          <g key={`agv-${i}`} transform={`translate(${ax}, 186)`}>
            <rect x="-7" y="-5" width="14" height="10" rx="2" fill={fill} stroke="#fff" strokeWidth="0.8" />
            <circle cx="0" cy="0" r="1.6" fill="#fff" opacity="0.85" />
          </g>
        );
      })}
      <text x="208" y="206" fontSize="6.8" fill={border} textAnchor="middle" fontWeight="600">{agvLabel}</text>

      {/* Charger Zone */}
      <rect x="336" y="198" width={Math.max(46, chargerCount * 24 + 12)} height="18" rx="3" fill="#4e8c6e" opacity="0.16" stroke="#4e8c6e" strokeWidth="0.8" />
      {Array.from({ length: chargerCount }).map((_, i) => (
        <rect key={`ch-${i}`} x={344 + i * 24} y="202" width="14" height="10" rx="1.5" fill="#4e8c6e" />
      ))}
      <text x="448" y="210" fontSize="6.8" fill="#36664f" textAnchor="end" fontWeight="700">⚡×{chargerCount}</text>
    </svg>
  );
}

function ColdChainBlueprint({ height, className }: { height: number; className?: string }) {
  return (
    <svg viewBox="0 0 480 240" height={height || undefined} className={className} preserveAspectRatio="xMidYMid meet" style={{ width: '100%', height: height ? height : '100%', display: 'block', background: '#e6f1f2' }}>
      <rect width="480" height="240" fill="#e6f1f2" />
      <rect x="16" y="16" width="448" height="208" rx="8" fill="#f3f9f9" stroke="#6b9ca3" strokeWidth="1.5" />
      {/* 3 Insulated temperature zones */}
      <rect x="26" y="28" width="140" height="132" rx="4" fill="#2c6f82" opacity="0.16" stroke="#2c6f82" strokeWidth="1.5" />
      <text x="96" y="45" fontSize="9" fontWeight="700" fill="#1f5362" textAnchor="middle">❄ -18°C 冷冻库</text>
      {[0, 1, 2].map((r) => (
        <rect key={`fz-${r}`} x="38" y={58 + r * 30} width="116" height="18" rx="2" fill="#2c6f82" opacity="0.45" />
      ))}

      <rect x="174" y="28" width="140" height="132" rx="4" fill="#4b9499" opacity="0.16" stroke="#4b9499" strokeWidth="1.5" />
      <text x="244" y="45" fontSize="9" fontWeight="700" fill="#2f6b70" textAnchor="middle">🧊 2~8°C 冷藏库</text>
      {[0, 1, 2].map((c) => (
        <rect key={`cl-${c}`} x={188 + c * 40} y="60" width="28" height="86" rx="2" fill="#4b9499" opacity="0.42" />
      ))}

      <rect x="322" y="28" width="132" height="132" rx="4" fill="#82b3b0" opacity="0.18" stroke="#5c8e8c" strokeWidth="1.5" />
      <text x="388" y="45" fontSize="9" fontWeight="700" fill="#3a615f" textAnchor="middle">🌡 15°C 缓冲穿堂</text>
      {/* Airlock doors */}
      <rect x="165" y="130" width="10" height="22" fill="#0f4c5c" rx="1" />
      <rect x="313" y="130" width="10" height="22" fill="#0f4c5c" rx="1" />
      <rect x="342" y="64" width="90" height="24" rx="3" fill="#5c8e8c" opacity="0.35" stroke="#3a615f" strokeWidth="0.9" />
      <text x="387" y="79" fontSize="7.5" fill="#1e3c3b" textAnchor="middle" fontWeight="600">保温月台 ×2</text>
      <circle cx="362" cy="122" r="14" fill="#3a615f" opacity="0.16" stroke="#3a615f" strokeDasharray="2 2" />
      <circle cx="362" cy="122" r="4.5" fill="#3a615f" />
      <circle cx="412" cy="122" r="14" fill="#3a615f" opacity="0.16" stroke="#3a615f" strokeDasharray="2 2" />
      <circle cx="412" cy="122" r="4.5" fill="#3a615f" />

      {/* Closed insulated loop + AMR */}
      <rect x="44" y="178" width="392" height="28" rx="14" fill="none" stroke="#2c6f82" strokeWidth="1.5" strokeDasharray="5 4" opacity="0.6" />
      {[86, 178, 268, 358].map((x) => (
        <rect key={`ca-${x}`} x={x - 10} y="185" width="20" height="12" rx="3" fill="#2c6f82" stroke="#fff" strokeWidth="1" />
      ))}
      <text x="240" y="218" fontSize="7" fill="#2c6f82" textAnchor="middle" fontWeight="600">闭环保温动线 · 气闸门控 · 防结露 AMR</text>
    </svg>
  );
}

function ThreeCBlueprint({ height, className }: { height: number; className?: string }) {
  return (
    <svg viewBox="0 0 480 240" height={height || undefined} className={className} preserveAspectRatio="xMidYMid meet" style={{ width: '100%', height: height ? height : '100%', display: 'block', background: '#efe9ec' }}>
      <rect width="480" height="240" fill="#efe9ec" />
      <rect x="16" y="16" width="448" height="208" rx="8" fill="#f9f5f7" stroke="#9e8291" strokeWidth="1.5" />
      {/* High-density micro-bin racks left & right */}
      <g opacity="0.88">
        {[0, 1, 2, 3].map((r) => (
          <rect key={`3l-${r}`} x="32" y={34 + r * 36} width="104" height="22" rx="2" fill="#8e7688" opacity="0.45" stroke="#6f5869" strokeWidth="0.9" />
        ))}
        {[0, 1, 2, 3].map((r) => (
          <rect key={`3r-${r}`} x="344" y={34 + r * 36} width="104" height="22" rx="2" fill="#8e7688" opacity="0.45" stroke="#6f5869" strokeWidth="0.9" />
        ))}
      </g>
      <text x="84" y="196" fontSize="7.5" fill="#5e4958" textAnchor="middle" fontWeight="700">ESD 防静电料箱区</text>
      <text x="396" y="196" fontSize="7.5" fill="#5e4958" textAnchor="middle" fontWeight="700">高频微SKU矩阵</text>

      {/* Central U-shaped picking island with rotary cobot cells */}
      <path d="M 164 44 L 316 44 L 316 146 L 284 146 L 284 74 L 196 74 L 196 146 L 164 146 Z" fill="#b5835f" opacity="0.24" stroke="#9e6d4d" strokeWidth="1.3" />
      <text x="240" y="63" fontSize="8" fontWeight="700" fill="#6f4830" textAnchor="middle">U 型高速拆零拣选岛</text>
      {[180, 240, 300].map((cx) => (
        <g key={`cb-${cx}`} transform={`translate(${cx}, 116)`}>
          <circle r="16" fill="#8e7688" opacity="0.18" stroke="#8e7688" strokeDasharray="3 2" />
          <circle r="5.5" fill="#8e7688" />
          <line x1="0" y1="0" x2="0" y2="-13" stroke="#8e7688" strokeWidth="2.4" strokeLinecap="round" />
        </g>
      ))}
      <text x="240" y="156" fontSize="7" fill="#5e4958" textAnchor="middle" fontWeight="600">协作臂环形工位 ×3</text>

      {/* Bidirectional fast ring */}
      <rect x="148" y="30" width="184" height="162" rx="16" fill="none" stroke="#8e7688" strokeWidth="1.3" strokeDasharray="5 3" opacity="0.6" />
      {[[148, 92], [332, 92], [210, 192], [270, 192]].map(([ax, ay], i) => (
        <rect key={`3a-${i}`} x={ax - 8} y={ay - 5} width="16" height="10" rx="2.5" fill={i % 2 ? '#b5835f' : '#8e7688'} stroke="#fff" strokeWidth="0.9" />
      ))}
      <text x="240" y="216" fontSize="7" fill="#6f5869" textAnchor="middle" fontWeight="600">双向快环 · 料箱 AMR 高频吞吐</text>
    </svg>
  );
}

function MedicalBlueprint({ height, className }: { height: number; className?: string }) {
  return (
    <svg viewBox="0 0 480 240" height={height || undefined} className={className} preserveAspectRatio="xMidYMid meet" style={{ width: '100%', height: height ? height : '100%', display: 'block', background: '#e6f2ec' }}>
      <rect width="480" height="240" fill="#e6f2ec" />
      <rect x="16" y="16" width="448" height="208" rx="8" fill="#f3faf6" stroke="#5b967a" strokeWidth="1.5" />
      {/* 4-stage GMP unidirectional flow */}
      {[
        { x: 28, w: 94, label: '01 待检隔离区', color: '#c9964c' },
        { x: 136, w: 112, label: '02 阴凉合规库', color: '#4e8c6e' },
        { x: 262, w: 94, label: '03 双人复核区', color: '#5c8c9e' },
        { x: 370, w: 82, label: '04 合格发货', color: '#3b7a5e' },
      ].map((s) => (
        <g key={s.label}>
          <rect x={s.x} y="30" width={s.w} height="130" rx="4" fill={s.color} opacity="0.14" stroke={s.color} strokeWidth="1.2" />
          <text x={s.x + s.w / 2} y="47" fontSize="7.4" fontWeight="700" fill={s.color} textAnchor="middle">{s.label}</text>
        </g>
      ))}
      {/* Stage details */}
      <rect x="44" y="72" width="62" height="58" rx="3" fill="#c9964c" opacity="0.3" />
      <text x="75" y="104" fontSize="8" fill="#7c5720" textAnchor="middle" fontWeight="700">GSP 抽检</text>
      {[0, 1, 2].map((c) => (
        <rect key={`mr-${c}`} x={150 + c * 30} y="62" width="22" height="82" rx="2" fill="#4e8c6e" opacity="0.45" />
      ))}
      <circle cx="309" cy="100" r="18" fill="#5c8c9e" opacity="0.22" stroke="#5c8c9e" strokeDasharray="3 2" />
      <circle cx="309" cy="100" r="6" fill="#5c8c9e" />
      <rect x="386" y="70" width="50" height="22" rx="2" fill="#3b7a5e" opacity="0.7" />
      <rect x="386" y="106" width="50" height="22" rx="2" fill="#3b7a5e" opacity="0.7" />
      {/* One-way traceability arrows between stages */}
      {[122, 248, 356].map((x) => (
        <polygon key={`ar-${x}`} points={`${x},95 ${x + 12},100 ${x},105`} fill="#3b7a5e" />
      ))}
      {/* Cross-corridor return lane */}
      <line x1="40" y1="186" x2="440" y2="186" stroke="#4e8c6e" strokeWidth="1.5" strokeDasharray="6 4" opacity="0.65" />
      {[110, 236, 362].map((x) => (
        <rect key={`ma-${x}`} x={x - 9} y="180" width="18" height="12" rx="2.5" fill="#4e8c6e" stroke="#fff" strokeWidth="0.9" />
      ))}
      <text x="240" y="212" fontSize="7" fill="#2f5f49" textAnchor="middle" fontWeight="600">GMP 单向防混批动线 · 批号全链路追溯</text>
    </svg>
  );
}

function MedicalReportIllustration({ height, className }: { height: number; className?: string }) {
  return (
    <svg viewBox="0 0 480 240" height={height || undefined} className={className} preserveAspectRatio="xMidYMid meet" style={{ width: '100%', height: height ? height : '100%', display: 'block', background: '#ecf2ef' }}>
      <defs>
        <linearGradient id="mr-bg" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#f2f7f4" />
          <stop offset="100%" stopColor="#e2ece6" />
        </linearGradient>
        <linearGradient id="mr-accent" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor="#4e8c6e" />
          <stop offset="100%" stopColor="#6ea88b" />
        </linearGradient>
      </defs>
      <rect width="480" height="240" fill="url(#mr-bg)" />
      <g fill="#4e8c6e" opacity="0.14">
        {Array.from({ length: 12 }).map((_, c) =>
          Array.from({ length: 6 }).map((__, r) => (
            <circle key={`md-${c}-${r}`} cx={24 + c * 39} cy={22 + r * 39} r="1.4" />
          )),
        )}
      </g>

      <rect x="44" y="24" width="272" height="192" rx="10" fill="#fffdf9" stroke="#bfd4c8" strokeWidth="1.4" />
      <rect x="44" y="24" width="272" height="32" rx="10" fill="url(#mr-accent)" />
      <rect x="44" y="42" width="272" height="14" fill="url(#mr-accent)" />
      <text x="62" y="45" fontSize="10.5" fontWeight="700" fill="#fffdf9">GSP / GDP 合规审计报告</text>
      <rect x="252" y="33" width="48" height="14" rx="7" fill="rgba(255,255,255,0.22)" />
      <text x="276" y="43" fontSize="7.5" fontWeight="700" fill="#fffdf9" textAnchor="middle">已核验</text>

      {[
        { x: 60, label: '温控达标率', value: '99.8%', color: '#3b7a5e' },
        { x: 144, label: '批次追溯', value: '100%', color: '#4c7c8c' },
        { x: 228, label: '复核准时', value: '98.4%', color: '#b5835f' },
      ].map((kpi) => (
        <g key={kpi.label}>
          <rect x={kpi.x} y="68" width="74" height="44" rx="6" fill="#f6faf7" stroke="#d5e4db" strokeWidth="1" />
          <text x={kpi.x + 8} y="83" fontSize="7.2" fill="#6b7e74" fontWeight="600">{kpi.label}</text>
          <text x={kpi.x + 8} y="102" fontSize="13.5" fill={kpi.color} fontWeight="800">{kpi.value}</text>
        </g>
      ))}

      <rect x="60" y="124" width="240" height="76" rx="6" fill="#fafcf9" stroke="#dce8e1" strokeWidth="1" />
      <text x="72" y="139" fontSize="7.4" fill="#5e7267" fontWeight="700">近 7 日合规指标与审计日志趋势</text>
      {[26, 34, 30, 42, 38, 46, 48].map((bh, i) => (
        <rect key={`mb-${i}`} x={74 + i * 31} y={192 - bh} width="18" height={bh} rx="3" fill={i === 6 ? '#4e8c6e' : '#b7d4c4'} />
      ))}
      <polyline points="83,166 114,158 145,161 176,150 207,154 238,146 269,144" fill="none" stroke="#2f5f49" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />

      <rect x="332" y="34" width="106" height="90" rx="10" fill="#fffdf9" stroke="#bfd4c8" strokeWidth="1.4" />
      <circle cx="385" cy="70" r="21" fill="#4e8c6e" opacity="0.14" />
      <path d="M 385 52 L 400 58 L 400 72 C 400 81 393 88 385 91 C 377 88 370 81 370 72 L 370 58 Z" fill="#4e8c6e" />
      <polyline points="378,71 383,76 393,65" fill="none" stroke="#fffdf9" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
      <text x="385" y="112" fontSize="8.5" fontWeight="700" fill="#2f5f49" textAnchor="middle">GSP 合规认证</text>

      <rect x="332" y="136" width="106" height="72" rx="10" fill="#fffdf9" stroke="#bfd4c8" strokeWidth="1.4" />
      {['温湿度记录', '双人复核签章', '异常闭环审计'].map((item, idx) => (
        <g key={item} transform={`translate(344, ${154 + idx * 20})`}>
          <circle cx="5" cy="-3" r="4.5" fill="#4e8c6e" />
          <polyline points="3,-3 4.6,-1.4 7.5,-4.6" fill="none" stroke="#fff" strokeWidth="1.3" strokeLinecap="round" />
          <text x="16" y="0" fontSize="8" fill="#3a4a42" fontWeight="600">{item}</text>
        </g>
      ))}
    </svg>
  );
}

function WarehouseIllustration({ variant, height, className }: { variant: string; height: number; className?: string }) {
  if (variant === 'symmetric_dual_end_v1' || variant === 'warehouse') {
    return (
      <GoldenSpineBlueprint
        height={height}
        className={className}
        rows={2}
        cols={6}
        bg="#f4ebdf"
        floor="#fbf6ee"
        border="#b59472"
        rackColor="#4f7494"
        inColor="#c9854c"
        outColor="#4e8c6e"
        armColor="#b5835f"
        agvCount={9}
        chargerCount={2}
        badge="2×6 标准货架"
        subBadge="双端 2+2 臂 · 零间隙"
        agvLabel="混编 AGV 车队 (料箱 + 托盘)"
      />
    );
  }
  if (variant === 'ecom') {
    return (
      <svg viewBox="0 0 480 240" height={height || undefined} className={className} preserveAspectRatio="xMidYMid meet" style={{ width: '100%', height: height ? height : '100%', display: 'block', background: '#f5ece0' }}>
        <rect width="480" height="240" fill="#f5ece0" />
        <rect x="16" y="16" width="448" height="208" rx="10" fill="#fcf8f2" stroke="#c3a482" strokeWidth="1.5" />
        <rect x="28" y="28" width="276" height="90" rx="6" fill="#b5835f" opacity="0.08" stroke="#c3a482" strokeWidth="0.9" strokeDasharray="3 3" />
        <text x="38" y="42" fontSize="7.4" fontWeight="700" fill="#8b5e3c">高速拆零波次货架 · 6 列</text>
        {Array.from({ length: 6 }).map((_, c) => (
          <g key={`ec-${c}`}>
            <rect x={38 + c * 43} y="50" width="33" height="26" rx="3" fill="#4f7494" opacity="0.24" stroke="#4f7494" strokeWidth="0.9" />
            <rect x={42 + c * 43} y="54" width="11" height="18" rx="1.5" fill="#4f7494" opacity="0.72" />
            <rect x={56 + c * 43} y="54" width="11" height="18" rx="1.5" fill="#c9854c" opacity="0.72" />
            <rect x={38 + c * 43} y="82" width="33" height="26" rx="3" fill="#4f7494" opacity="0.24" stroke="#4f7494" strokeWidth="0.9" />
            <rect x={42 + c * 43} y="86" width="11" height="18" rx="1.5" fill="#4e8c6e" opacity="0.68" />
            <rect x={56 + c * 43} y="86" width="11" height="18" rx="1.5" fill="#b5835f" opacity="0.68" />
          </g>
        ))}

        <rect x="318" y="28" width="134" height="142" rx="6" fill="#4e8c6e" opacity="0.09" stroke="#5b967a" strokeWidth="1" />
        <text x="385" y="44" fontSize="8" fontWeight="700" fill="#2f664b" textAnchor="middle">电商打包发货岛</text>
        {[0, 1, 2].map((i) => (
          <g key={`pk-${i}`} transform={`translate(334, ${56 + i * 34})`}>
            <rect width="102" height="24" rx="4" fill="#fffdf9" stroke="#85b59c" strokeWidth="1" />
            <rect x="8" y="6" width="14" height="12" rx="2" fill="#c9854c" opacity="0.82" />
            <rect x="28" y="7" width="42" height="4" rx="2" fill="#4e8c6e" opacity="0.45" />
            <rect x="28" y="14" width="28" height="3.5" rx="1.75" fill="#9eb8aa" />
            <circle cx="88" cy="12" r="5" fill="#4e8c6e" opacity="0.86" />
          </g>
        ))}

        <rect x="28" y="138" width="276" height="24" rx="5" fill="#3a4552" />
        <text x="72" y="153" fontSize="7.2" fontWeight="700" fill="#f3e6d6" textAnchor="middle">波次汇流线</text>
        {[116, 148, 180, 212, 244, 276].map((cx, i) => (
          <rect key={`eb-${cx}`} x={cx} y="144" width="16" height="12" rx="2" fill={i % 2 ? '#e5b887' : '#8ac4a4'} />
        ))}
        <polygon points="304,144 318,150 304,156" fill="#4e8c6e" />

        <line x1="28" y1="188" x2="452" y2="188" stroke="#b5835f" strokeWidth="1.4" strokeDasharray="6 4" opacity="0.7" />
        {[64, 136, 208, 280, 356, 420].map((ax, i) => (
          <g key={`ea-${i}`} transform={`translate(${ax}, 188)`}>
            <rect x="-10" y="-7" width="20" height="14" rx="3" fill={i % 2 ? '#4e8c6e' : '#c9854c'} stroke="#fff" strokeWidth="1" />
            <circle cx="0" cy="0" r="2" fill="#fff" opacity="0.9" />
          </g>
        ))}
        <text x="240" y="213" fontSize="7.6" fontWeight="600" fill="#7c6042" textAnchor="middle">日均 1–5 万单 · 高频拣选 / 打包 / 分拣出库闭环</text>
      </svg>
    );
  }
  if (variant === 'pallet_highbay_v1') {
    return (
      <GoldenSpineBlueprint
        height={height}
        className={className}
        rows={3}
        cols={5}
        bg="#efe8de"
        floor="#f9f4ec"
        border="#8b735d"
        rackColor="#5b6f82"
        inColor="#b87344"
        outColor="#3e7861"
        armColor="#9b6642"
        agvCount={10}
        chargerCount={3}
        badge="3×5 高密托盘"
        subBadge="重型码垛臂 · 3 桩充电"
        agvLabel="重型托盘叉车 AMR 车队"
      />
    );
  }
  if (variant === 'compact_cold_3c_v1') {
    return (
      <GoldenSpineBlueprint
        height={height}
        className={className}
        rows={2}
        cols={5}
        bg="#e8f0f0"
        floor="#f5f9f9"
        border="#6b969c"
        rackColor="#537c88"
        inColor="#5c8e99"
        outColor="#4e8c6e"
        armColor="#7c6c84"
        agvCount={8}
        chargerCount={2}
        badge="2×5 紧凑货架"
        subBadge="协作臂 2+2 · 1.18x"
        agvLabel="高速料箱 AMR 车队"
      />
    );
  }
  if (variant === 'coldchain') return <ColdChainBlueprint height={height} className={className} />;
  if (variant === '3c') return <ThreeCBlueprint height={height} className={className} />;
  if (variant === 'medical') return <MedicalBlueprint height={height} className={className} />;
  return (
    <GoldenSpineBlueprint
      height={height}
      className={className}
      rows={2}
      cols={6}
      bg="#f4ebdf"
      floor="#fbf6ee"
      border="#b59472"
      rackColor="#4f7494"
      inColor="#c9854c"
      outColor="#4e8c6e"
      armColor="#b5835f"
      agvCount={9}
      chargerCount={2}
      badge="2×6 标准货架"
      subBadge="双端对称黄金样板"
      agvLabel="AGV 车队"
    />
  );
}

function AgvIllustration({ height, className }: { height: number; className?: string }) {
  return (
    <svg viewBox="0 0 480 240" height={height || undefined} className={className} preserveAspectRatio="xMidYMid meet" style={{ width: '100%', height: height ? height : '100%', display: 'block', background: '#f2e8da' }}>
      <defs>
        <linearGradient id="grad-agv-bg" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#f8f1e7" />
          <stop offset="100%" stopColor="#ecdfd0" />
        </linearGradient>
        <radialGradient id="agv-hot" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#c97a63" stopOpacity="0.45" />
          <stop offset="100%" stopColor="#c97a63" stopOpacity="0" />
        </radialGradient>
      </defs>
      <rect width="480" height="240" fill="url(#grad-agv-bg)" />
      <g opacity="0.22">
        {Array.from({ length: 10 }).map((_, i) => (
          <line key={`h${i}`} x1="0" y1={i * 24} x2="480" y2={i * 24} stroke="#b5835f" strokeWidth="0.6" />
        ))}
        {Array.from({ length: 20 }).map((_, i) => (
          <line key={`v${i}`} x1={i * 24} y1="0" x2={i * 24} y2="240" stroke="#b5835f" strokeWidth="0.6" />
        ))}
      </g>

      <rect x="18" y="16" width="444" height="208" rx="10" fill="rgba(255,253,249,0.56)" stroke="rgba(181,131,95,0.32)" strokeWidth="1.2" />

      <circle cx="240" cy="116" r="56" fill="url(#agv-hot)" />
      <circle cx="240" cy="116" r="30" fill="none" stroke="#c97a63" strokeWidth="1.3" strokeDasharray="4 3" opacity="0.7" />
      <text x="240" y="76" fontSize="8" fontWeight="700" fill="#a25540" textAnchor="middle">热区避让节点</text>

      <path d="M 48 148 L 154 148 C 186 148 192 50 240 50 C 288 50 294 148 326 148 L 432 148" fill="none" stroke="#4e8c6e" strokeWidth="2.8" strokeDasharray="7 5" />
      <path d="M 48 116 L 432 116" fill="none" stroke="#c97a63" strokeWidth="1.8" strokeDasharray="4 5" opacity="0.6" />
      <polygon points="434,148 422,142 422,154" fill="#4e8c6e" />

      <g transform="translate(108, 148)">
        <rect x="-15" y="-10" width="30" height="20" rx="5" fill="#4e8c6e" stroke="#fffdf9" strokeWidth="1.5" />
        <rect x="-8" y="-6" width="16" height="12" rx="2.5" fill="#d99b66" opacity="0.9" />
      </g>
      <g transform="translate(240, 50)">
        <rect x="-16" y="-10" width="32" height="20" rx="5" fill="#526d7a" stroke="#fffdf9" strokeWidth="1.5" />
        <circle cx="0" cy="0" r="3" fill="#b7dbc9" />
      </g>
      <g transform="translate(366, 148)">
        <rect x="-15" y="-10" width="30" height="20" rx="5" fill="#4e8c6e" stroke="#fffdf9" strokeWidth="1.5" />
        <rect x="-8" y="-6" width="16" height="12" rx="2.5" fill="#8ac4a4" opacity="0.95" />
      </g>

      {[
        { x: 42, label: '路径冲突下降', val: '-42%', color: '#3b7a5e' },
        { x: 184, label: '动态重规划', val: '时间窗预约', color: '#b5835f' },
        { x: 326, label: '通行效率', val: '+28%', color: '#4c7c8c' },
      ].map((chip) => (
        <g key={chip.label} transform={`translate(${chip.x}, 178)`}>
          <rect width="112" height="32" rx="7" fill="#fffdf9" stroke="rgba(181,131,95,0.26)" strokeWidth="1" />
          <text x="10" y="13" fontSize="6.8" fill="#7c6b5d" fontWeight="600">{chip.label}</text>
          <text x="10" y="25" fontSize="9.5" fill={chip.color} fontWeight="800">{chip.val}</text>
        </g>
      ))}
    </svg>
  );
}

function ArmIllustration({ height, className }: { height: number; className?: string }) {
  return (
    <svg viewBox="0 0 480 240" height={height || undefined} className={className} preserveAspectRatio="xMidYMid meet" style={{ width: '100%', height: height ? height : '100%', display: 'block', background: '#f4ebe4' }}>
      <defs>
        <linearGradient id="grad-arm-bg" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#f4ebe4" />
          <stop offset="100%" stopColor="#e8d8cd" />
        </linearGradient>
      </defs>
      <rect width="480" height="240" fill="url(#grad-arm-bg)" />
      <g opacity="0.2">
        {Array.from({ length: 10 }).map((_, i) => (
          <line key={`h${i}`} x1="0" y1={i * 24} x2="480" y2={i * 24} stroke="#8e7688" strokeWidth="0.6" />
        ))}
        {Array.from({ length: 20 }).map((_, i) => (
          <line key={`v${i}`} x1={i * 24} y1="0" x2={i * 24} y2="240" stroke="#8e7688" strokeWidth="0.6" />
        ))}
      </g>
      {/* 机械臂大图 */}
      <g transform="translate(240, 126)">
        {/* 基座 */}
        <rect x="-34" y="38" width="68" height="20" fill="#6e5c50" rx="4" />
        <rect x="-22" y="18" width="44" height="22" fill="#8b7768" rx="3" />
        {/* 第一臂 */}
        <line x1="0" y1="18" x2="-32" y2="-32" stroke="#b5835f" strokeWidth="11" strokeLinecap="round" />
        <circle cx="0" cy="18" r="8" fill="#8d5e40" />
        {/* 关节 */}
        <circle cx="-32" cy="-32" r="8" fill="#8d5e40" />
        {/* 第二臂 */}
        <line x1="-32" y1="-32" x2="42" y2="-52" stroke="#c2916e" strokeWidth="10" strokeLinecap="round" />
        <circle cx="-32" cy="-32" r="8" fill="#8d5e40" />
        {/* 末端执行器 */}
        <g transform="translate(42, -52)">
          <rect x="-6" y="-4" width="12" height="20" fill="#5e4e43" rx="2" />
          <path d="M -8 16 L 8 16 L 6 22 L -6 22 Z" fill="#2f2620" />
          <circle cx="0" cy="0" r="3" fill="#4e8c6e" />
        </g>
        <text x="0" y="78" fontSize="15" fontWeight="700" textAnchor="middle" fill="#2f2620">机械臂</text>
        <text x="0" y="96" fontSize="11" textAnchor="middle" fill="#685a4e">6 轴 · 智能拣选</text>
      </g>
    </svg>
  );
}
