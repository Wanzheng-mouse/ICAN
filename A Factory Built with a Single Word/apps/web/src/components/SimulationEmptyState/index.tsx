import { Button } from 'antd';
import { PlusOutlined } from '@ant-design/icons';
import type React from 'react';

interface Props {
  onCreate?: () => void;
  onUseTemplate?: (tpl: string) => void;
  /** 覆盖标题/描述/按钮文案（用于项目已选择但未创建场景的状态） */
  title?: string;
  description?: React.ReactNode;
  actionText?: string;
}

export function SimulationEmptyState({ onCreate, onUseTemplate, title, description, actionText }: Props) {
  return (
    <div className="sim-empty-state">
      <div className="sim-empty-illustration">
        <svg viewBox="0 0 280 180" fill="none" xmlns="http://www.w3.org/2000/svg">
          {/* 仓库线框 */}
          <g stroke="#b5835f" strokeWidth="1.2" opacity="0.55">
            <path d="M40 40 L240 40 L240 140 L40 140 Z" />
            <path d="M70 40 L70 140" strokeDasharray="4 4" />
            <path d="M130 40 L130 140" strokeDasharray="4 4" />
            <path d="M190 40 L190 140" strokeDasharray="4 4" />
            <path d="M40 80 L240 80" strokeDasharray="4 4" />
            <path d="M40 110 L240 110" strokeDasharray="4 4" />
          </g>
          {/* 货架 */}
          {[50, 110, 170].map((x) => (
            <g key={x} stroke="#6b8896" strokeWidth="1" opacity="0.65">
              <rect x={x + 6} y={48} width={20} height={26} rx="2" />
              <line x1={x + 6} y1={58} x2={x + 26} y2={58} />
              <line x1={x + 6} y1={68} x2={x + 26} y2={68} />
              <rect x={x + 6} y={86} width={20} height={26} rx="2" />
              <line x1={x + 6} y1={96} x2={x + 26} y2={96} />
            </g>
          ))}
          {/* AGV */}
          <g>
            <rect x={52} y={120} width="18" height="12" rx="3" fill="#4e8c6e" opacity="0.85" />
            <rect x={112} y={120} width="18" height="12" rx="3" fill="#4e8c6e" opacity="0.55" />
            <rect x={172} y={120} width="18" height="12" rx="3" fill="#918275" opacity="0.55" />
          </g>
          {/* 路径 */}
          <path d="M61 126 L121 126 L181 126" stroke="#b5835f" strokeWidth="1.5" strokeDasharray="6 4" opacity="0.72" />
          {/* 机械臂 */}
          <g stroke="#8e7688" strokeWidth="1.2" opacity="0.72">
            <circle cx="228" cy="50" r="6" />
            <line x1="228" y1="50" x2="228" y2="76" />
            <line x1="228" y1="76" x2="244" y2="92" />
            <rect x="240" y="90" width="8" height="6" rx="1" fill="#8e7688" opacity="0.4" />
          </g>
          {/* 光效 */}
          <circle cx="61" cy="126" r="14" fill="#4e8c6e" opacity="0.08" />
          <circle cx="61" cy="126" r="14" fill="url(#glow)" />
          <defs>
            <radialGradient id="glow">
              <stop offset="0%" stopColor="#4e8c6e" stopOpacity="0.22" />
              <stop offset="100%" stopColor="#4e8c6e" stopOpacity="0" />
            </radialGradient>
          </defs>
        </svg>
      </div>
      <div className="sim-empty-title">{title ?? '暂未加载仿真场景'}</div>
      <div className="sim-empty-desc">
        {description ?? (
          <>
            请创建项目并配置仓库环境，开始无人仓方案推演。<br />
            系统将自动生成数字孪生场景并启动多智能体协同仿真。
          </>
        )}
      </div>
      <Button className="sim-btn-primary" icon={<PlusOutlined />} size="large" onClick={onCreate}>{actionText ?? '创建仿真项目'}</Button>
      <div className="sim-empty-templates">
        {['电商仓', '冷链仓', '3C仓', '医药仓'].map((t) => (
          <div key={t} className="sim-empty-tpl" onClick={() => onUseTemplate?.(t)}>{t}</div>
        ))}
      </div>
    </div>
  );
}
