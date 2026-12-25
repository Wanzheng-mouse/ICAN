import { useEffect, useRef, useState } from 'react';
import { Empty } from 'antd';

export interface LogEntry {
  time: string;
  level: 'info' | 'warn' | 'error' | 'success';
  message: string;
}

const LEVEL_CLASS = { info: 'log-level-info', warn: 'log-level-warn', error: 'log-level-error', success: 'log-level-success' };

interface Props {
  /** 真实事件条目（唯一数据源；无默认假数据，禁止合成日志） */
  entries?: LogEntry[];
  running?: boolean;
}

export function TaskLog({ entries = [], running = false }: Props) {
  const [logs, setLogs] = useState<LogEntry[]>(entries);
  const scrollRef = useRef<HTMLDivElement>(null);

  // 后端真实事件为唯一来源：entries 变化时同步展示（保留最多 100 条）
  useEffect(() => {
    setLogs(entries.slice(-100));
  }, [entries]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight });
  }, [logs]);

  return (
    <div className="sim-task-log" ref={scrollRef}>
      {logs.length === 0 ? (
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={running ? '等待实时事件…' : '暂无任务日志'} />
      ) : (
        logs.map((log, i) => (
          <div key={i} className="log-line">
            <span className="log-time">{log.time}</span>
            <span className={LEVEL_CLASS[log.level]}>{log.message}</span>
          </div>
        ))
      )}
    </div>
  );
}
