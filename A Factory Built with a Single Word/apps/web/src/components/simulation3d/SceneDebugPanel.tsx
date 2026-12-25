import { useEffect, useState } from 'react';

export interface SceneStats {
  fps: number;
  drawCalls: number;
  triangles: number;
  sceneObjects: number;
  agvCount: number;
  rackCount: number;
  cameraPosition: string;
  webglVersion: string;
}

/**
 * SceneDebugPanel — 开发模式 3D 调试面板。
 * 通过 SceneStats 订阅源（由 SimView3D 每帧回调）刷新。
 * 生产环境不渲染。
 */
export function SceneDebugPanel({ stats }: { stats: SceneStats }) {
  const [hidden, setHidden] = useState(true); // 默认收起（不遮挡 3D 场景）
  if (hidden) {
    return (
      <div
        onClick={() => setHidden(false)}
        style={{
          position: 'absolute',
          right: 12,
          bottom: 12,
          zIndex: 6,
          fontSize: 10,
          color: '#d8ba9a',
          background: 'rgba(33,28,23,0.88)',
          border: '1px solid rgba(201,164,124,0.32)',
          borderRadius: 6,
          padding: '3px 9px',
          cursor: 'pointer',
          letterSpacing: '0.06em',
        }}
      >
        DEBUG ▾
      </div>
    );
  }
  return (
    <div
      style={{
        position: 'absolute',
        right: 12,
        bottom: 12,
        zIndex: 6,
        fontSize: 10.5,
        fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace',
        color: '#c8b6a4',
        background: 'rgba(33,28,23,0.92)',
        border: '1px solid rgba(201,164,124,0.32)',
        borderRadius: 8,
        padding: '8px 10px',
        lineHeight: 1.7,
        minWidth: 210,
        pointerEvents: 'none',
      }}
    >
      <div
        style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4, pointerEvents: 'auto', cursor: 'pointer' }}
        onClick={() => setHidden(true)}
      >
        <span style={{ color: '#e5c49d', fontWeight: 700 }}>SCENE DEBUG</span>
        <span style={{ color: '#be6156' }}>✕</span>
      </div>
      <div>FPS: <span style={{ color: stats.fps >= 45 ? '#4e8c6e' : stats.fps >= 25 ? '#c9964c' : '#be6156' }}>{stats.fps.toFixed(0)}</span></div>
      <div>Draw Calls: {stats.drawCalls}</div>
      <div>Triangles: {stats.triangles.toLocaleString()}</div>
      <div>Scene Objects: {stats.sceneObjects}</div>
      <div>AGV Count: <span style={{ color: '#e5c49d' }}>{stats.agvCount}</span></div>
      <div>Rack Count: {stats.rackCount}</div>
      <div>Camera: {stats.cameraPosition}</div>
      <div>WebGL: {stats.webglVersion}</div>
    </div>
  );
}

/** 每帧收集 stats 的 hook（由 SimView3D 调用） */
// eslint-disable-next-line react-refresh/only-export-components -- development-only hook intentionally lives with the panel
export function useSceneStatsProvider(): {
  stats: SceneStats;
  attach: (provider: (stats: SceneStats) => void) => () => void;
} {
  const [stats, setStats] = useState<SceneStats>({
    fps: 0,
    drawCalls: 0,
    triangles: 0,
    sceneObjects: 0,
    agvCount: 0,
    rackCount: 0,
    cameraPosition: '0,0,0',
    webglVersion: '',
  });

  useEffect(() => {
    if (import.meta.env.PROD) return;
    // 订阅 SimView3D 的 stats 回调（通过自定义事件）
    const onStats = (event: Event) => {
      const detail = (event as CustomEvent).detail as Partial<SceneStats> | undefined;
      if (detail) setStats((prev) => ({ ...prev, ...detail }));
    };
    window.addEventListener('sim-3d-stats', onStats as EventListener);
    return () => {
      window.removeEventListener('sim-3d-stats', onStats as EventListener);
    };
  }, []);

  return {
    stats,
    attach: (_provider: (stats: SceneStats) => void) => () => undefined,
  };
}
