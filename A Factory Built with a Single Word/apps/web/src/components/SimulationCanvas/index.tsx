import { useEffect, useRef, useState } from 'react';
import { Stage, Layer, Rect, Circle, Line, Group, Text } from 'react-konva';

export interface TwinAgv {
  id: string;
  name: string;
  x: number;
  y: number;
  status: 'running' | 'waiting' | 'fault' | 'charging';
  battery: number;
  direction?: number;
  taskId?: string;
}

export interface TwinZone {
  id: string;
  label: string;
  x: number;
  y: number;
  w: number;
  h: number;
  color?: string;
}

export interface TwinStation {
  id: string;
  label: string;
  x: number;
  y: number;
  type: 'pick' | 'pack' | 'charge';
}

export interface TwinPath {
  points: number[];
  color?: string;
  dashed?: boolean;
}

export interface CongestionZone {
  x: number;
  y: number;
  radius: number;
  intensity: number;
}

interface Props {
  width?: number;
  height?: number;
  agvs?: TwinAgv[];
  zones?: TwinZone[];
  stations?: TwinStation[];
  paths?: TwinPath[];
  congestion?: CongestionZone[];
  selectedAgvId?: string | null;
  onSelectAgv?: (id: string) => void;
  onSelectCongestion?: (zone: CongestionZone) => void;
  running?: boolean;
}

const AGV_STATUS_COLORS: Record<TwinAgv['status'], string> = {
  running: '#22c55e',
  waiting: '#64748b',
  fault: '#ef4444',
  charging: '#f59e0b',
};

const ZONE_COLORS = ['#1e3a8a', '#1e40af', '#312e81'];

export function SimulationCanvas({
  width = 900,
  height = 560,
  agvs = [],
  zones = [],
  stations = [],
  paths = [],
  congestion = [],
  selectedAgvId,
  onSelectAgv,
  onSelectCongestion,
  running = false,
}: Props) {
  const stageRef = useRef<any>(null);
  const [tick, setTick] = useState(0);

  // Simple animation loop for moving AGVs
  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => setTick((t) => t + 1), 120);
    return () => clearInterval(id);
  }, [running]);

  const animatedAgvs = agvs.map((agv, i) => {
    if (!running) return agv;
    // subtle idle movement along a small sine wave
    const drift = Math.sin((tick + i * 3) / 8) * 6;
    return { ...agv, x: agv.x + drift };
  });

  return (
    <Stage ref={stageRef} width={width} height={height}>
      {/* 背景网格 */}
      <Layer>
        <Rect x={0} y={0} width={width} height={height} fill="#071426" />
        {Array.from({ length: Math.ceil(width / 40) }).map((_, i) => (
          <Line key={`v-${i}`} points={[i * 40, 0, i * 40, height]} stroke="rgba(66,121,255,0.06)" strokeWidth={1} />
        ))}
        {Array.from({ length: Math.ceil(height / 40) }).map((_, i) => (
          <Line key={`h-${i}`} points={[0, i * 40, width, i * 40]} stroke="rgba(66,121,255,0.06)" strokeWidth={1} />
        ))}
        {/* 坐标轴 */}
        <Text x={8} y={height - 16} text="X →" fill="#45557a" fontSize={11} fontFamily="monospace" />
        <Text x={8} y={8} text="Y ↑" fill="#45557a" fontSize={11} fontFamily="monospace" />
      </Layer>

      {/* 仓库区域 */}
      <Layer>
        {zones.map((z, i) => (
          <Group key={z.id}>
            <Rect
              x={z.x} y={z.y} width={z.w} height={z.h}
              fill={(ZONE_COLORS[i % ZONE_COLORS.length]) + '55'}
              stroke="#3b82f6" strokeWidth={1.5} cornerRadius={6}
            />
            <Text x={z.x + 6} y={z.y + 6} text={z.label} fill="#93b4ff" fontSize={13} fontStyle="bold" />
            {/* 货架线条 */}
            {Array.from({ length: Math.floor(z.h / 34) }).map((_, r) => (
              <Line
                key={`${z.id}-shelf-${r}`}
                points={[z.x + 8, z.y + 26 + r * 34, z.x + z.w - 8, z.y + 26 + r * 34]}
                stroke="rgba(148,163,184,0.25)" strokeWidth={2}
              />
            ))}
          </Group>
        ))}

        {/* 工作站 */}
        {stations.map((s) => (
          <Group key={s.id}>
            <Rect
              x={s.x - 24} y={s.y - 24} width={48} height={48}
              fill={s.type === 'pick' ? 'rgba(43,111,255,0.2)' : s.type === 'pack' ? 'rgba(34,211,238,0.2)' : 'rgba(245,158,11,0.2)'}
              stroke={s.type === 'pick' ? '#2b6fff' : s.type === 'pack' ? '#22d3ee' : '#f59e0b'}
              strokeWidth={1.5} cornerRadius={8}
            />
            <Text x={s.x - 20} y={s.y - 8} text={s.label} fill="#c7d6f5" fontSize={11} align="center" width={40} />
          </Group>
        ))}
      </Layer>

      {/* 路径规划 */}
      <Layer>
        {paths.map((p, i) => (
          <Line
            key={`path-${i}`}
            points={p.points}
            stroke={p.color ?? '#2b6fff'}
            strokeWidth={2.5}
            dash={p.dashed ? [8, 6] : undefined}
            opacity={p.dashed ? 0.5 : 0.8}
            lineCap="round"
          />
        ))}
        {/* AGV 历史轨迹 */}
        {agvs.map((agv) => (
          <Line
            key={`trail-${agv.id}`}
            points={[agv.x - 40, agv.y, agv.x - 20, agv.y, agv.x, agv.y]}
            stroke="rgba(34,211,238,0.25)"
            strokeWidth={1.5}
            dash={[4, 4]}
          />
        ))}
      </Layer>

      {/* 拥堵热力 */}
      <Layer>
        {congestion.map((c, i) => (
          <Group key={`cng-${i}`} onClick={() => onSelectCongestion?.(c)} onTap={() => onSelectCongestion?.(c)}>
            <Circle
              x={c.x} y={c.y} radius={c.radius}
              fill={`rgba(239,68,68,${0.08 + c.intensity * 0.25})`}
              stroke="rgba(239,68,68,0.6)" strokeWidth={1.5} dash={[6, 4]}
            />
            <Text x={c.x - 30} y={c.y - 30} text="拥堵" fill="#fca5a5" fontSize={10} width={60} align="center" />
          </Group>
        ))}
      </Layer>

      {/* AGV 机器人 */}
      <Layer>
        {animatedAgvs.map((agv) => {
          const color = AGV_STATUS_COLORS[agv.status];
          const selected = selectedAgvId === agv.id;
          return (
            <Group
              key={agv.id}
              x={agv.x}
              y={agv.y}
              onClick={() => onSelectAgv?.(agv.id)}
              onTap={() => onSelectAgv?.(agv.id)}
              rotation={agv.direction ?? 0}
            >
              {/* 选中光圈 */}
              {selected && (
                <Circle radius={22} fill="rgba(43,111,255,0.15)" stroke="#2b6fff" strokeWidth={1.5} dash={[4, 3]} />
              )}
              {/* 车身 */}
              <Rect x={-11} y={-8} width={22} height={16} fill={color} cornerRadius={4} shadowColor={color} shadowBlur={10} />
              <Rect x={-11} y={-8} width={22} height={5} fill="rgba(255,255,255,0.2)" cornerRadius={[4, 4, 0, 0]} />
              {/* 方向指示 */}
              <Circle x={0} y={-2} radius={2} fill="#fff" />
              {/* 电量 */}
              <Text x={-12} y={12} text={`${agv.name} ${agv.battery}%`} fill="#c7d6f5" fontSize={9} width={50} align="center" fontFamily="monospace" />
            </Group>
          );
        })}
      </Layer>
    </Stage>
  );
}
