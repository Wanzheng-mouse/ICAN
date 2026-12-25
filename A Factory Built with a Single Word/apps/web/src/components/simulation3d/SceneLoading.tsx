import { useEffect, useState } from 'react';

const LOADING_STEPS = [
  '初始化 WebGL 渲染器',
  '构建数字孪生仓库地板与通道',
  '生成高层货架与在架库存',
  '放置工作站、传送带与充电桩',
  '加载 AGV 与协作机械臂 3D 模型',
  '建立有向导航路网',
  '校准相机视角与光照',
];

interface SceneLoadingProps {
  active?: boolean;
  title?: string;
  subtitle?: string;
}

/**
 * SceneLoading — 暖色调 3D 场景与仿真初始化加载遮罩。
 */
export function SceneLoading({
  active = true,
  title = '正在加载数字孪生仓库',
  subtitle,
}: SceneLoadingProps) {
  const [stepIndex, setStepIndex] = useState(0);
  const [progress, setProgress] = useState(12);

  useEffect(() => {
    if (!active) return;
    const id = setInterval(() => {
      setStepIndex((i) => {
        const next = Math.min(i + 1, LOADING_STEPS.length - 1);
        setProgress(Math.min(96, 12 + Math.round((next / LOADING_STEPS.length) * 84)));
        return next;
      });
    }, 260);
    return () => clearInterval(id);
  }, [active]);

  useEffect(() => {
    if (!active) {
      setProgress(100);
      setStepIndex(LOADING_STEPS.length - 1);
    }
  }, [active]);

  if (!active) return null;

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        zIndex: 4,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 16,
        background: 'radial-gradient(circle at 50% 42%, rgba(56, 44, 34, 0.94), rgba(28, 22, 18, 0.97))',
        borderRadius: 12,
        color: '#f2e8da',
        fontFamily: 'inherit',
      }}
    >
      <style>{`
        @keyframes twin-spin {
          to { transform: rotate(360deg); }
        }
        @keyframes twin-pulse {
          0%, 100% { transform: scale(0.92); opacity: 0.55; }
          50% { transform: scale(1.08); opacity: 1; }
        }
      `}</style>
      <div
        style={{
          position: 'relative',
          width: 48,
          height: 48,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
        }}
      >
        <div
          style={{
            position: 'absolute',
            inset: 0,
            borderRadius: '50%',
            border: '2.5px solid rgba(229, 196, 157, 0.16)',
            borderTopColor: '#d99b66',
            borderRightColor: '#e5c49d',
            animation: 'twin-spin 0.95s linear infinite',
          }}
        />
        <div
          style={{
            width: 10,
            height: 10,
            borderRadius: '50%',
            background: '#e5c49d',
            boxShadow: '0 0 12px rgba(217, 155, 102, 0.7)',
            animation: 'twin-pulse 1.5s ease-in-out infinite',
          }}
        />
      </div>
      <div style={{ fontSize: 16, fontWeight: 600, color: '#f3e5d0', letterSpacing: '0.04em' }}>
        {title}
      </div>
      <div
        style={{
          width: 280,
          height: 4,
          borderRadius: 999,
          background: 'rgba(229, 196, 157, 0.16)',
          overflow: 'hidden',
        }}
      >
        <div
          style={{
            height: '100%',
            borderRadius: 999,
            background: 'linear-gradient(90deg, #b87344, #e5c49d)',
            transition: 'width 0.25s ease',
            width: `${progress}%`,
          }}
        />
      </div>
      <div style={{ fontSize: 12.5, color: '#bfa890', fontFamily: 'ui-monospace, monospace' }}>
        {subtitle ?? `${progress}% · ${LOADING_STEPS[stepIndex]}`}
      </div>
    </div>
  );
}
