import { useEffect, useState } from 'react';

export interface MetricDef {
  key: string;
  label: string;
  value: number | string;
  unit: string;
  color: 'green' | 'blue' | 'yellow' | 'red' | 'purple';
}

interface Props {
  metrics?: MetricDef[];
  running?: boolean;
}

const DEFAULT_METRICS: MetricDef[] = [
  { key: 'completion', label: '任务完成率', value: 96, unit: '%', color: 'green' },
  { key: 'wait', label: '平均等待时间', value: 12, unit: 's', color: 'yellow' },
  { key: 'congestion', label: '拥堵次数', value: 3, unit: '次', color: 'red' },
  { key: 'utilization', label: '机器人利用率', value: 87, unit: '%', color: 'blue' },
];

export function MetricCard({ metrics = DEFAULT_METRICS, running = false }: Props) {
  const [values, setValues] = useState(metrics);

  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => {
      setValues((prev) =>
        prev.map((m) => {
          const base = typeof m.value === 'number' ? m.value : parseFloat(m.value) || 0;
          const drift = (Math.random() - 0.5) * 4;
          const next = base + drift;
          return {
            ...m,
            value: m.key === 'congestion' ? String(Math.max(0, Math.round(next))) : String(Math.min(100, Math.max(0, Math.round(next * 10) / 10))),
          };
        }),
      );
    }, 3000);
    return () => clearInterval(id);
  }, [running]);

  return (
    <div className="sim-metrics-grid">
      {values.map((m) => (
        <div key={m.key} className={`sim-metric-card ${m.color}`}>
          <div className="sim-metric-label">{m.label}</div>
          <div className="sim-metric-value">{m.value}<span className="sim-metric-unit">{m.unit}</span></div>
        </div>
      ))}
    </div>
  );
}
