import { useState } from 'react';

import type { AgentTraceEntry } from '../types/game';

const AGENT_LABELS: Record<string, string> = {
  action_analysis: '行动解析',
  rule: '规则校验',
  narrative: '叙事生成',
  status: '状态校验',
};

const STATUS_META: Record<string, { label: string; className: string }> = {
  ok: { label: '通过', className: 'bg-accent-green/10 text-accent-green' },
  error: { label: '错误', className: 'bg-accent-red/10 text-accent-red' },
  skipped: { label: '跳过', className: 'bg-bg-tertiary text-text-muted' },
};

interface AgentTraceProps {
  trace?: AgentTraceEntry[];
}

export default function AgentTrace({ trace }: AgentTraceProps): JSX.Element | null {
  const [open, setOpen] = useState(false);

  if (!trace || trace.length === 0) {
    return null;
  }

  const llmTotal = trace.reduce((s, t) => s + (t.llm_calls ?? 0), 0);
  const msTotal = trace.reduce((s, t) => s + (t.total_ms ?? 0), 0);

  return (
    <div className="mt-2 overflow-hidden rounded border border-bg-tertiary bg-bg-primary/70">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center justify-between px-2.5 py-1.5 text-left"
      >
        <span className="text-xs font-semibold text-text-secondary">
          🤖 Agent 轨迹 <span className="text-text-muted">({trace.length} 个 Agent)</span>
        </span>
        <span className="flex items-center gap-2 text-[11px] text-text-muted">
          <span>⚡ {llmTotal} LLM</span>
          <span>⏱ {msTotal}ms</span>
          <span className="text-text-secondary">{open ? '▾' : '▸'}</span>
        </span>
      </button>

      {open ? (
        <div className="space-y-1.5 border-t border-bg-tertiary px-2.5 py-2">
          {trace.map((t, index) => {
            const meta = STATUS_META[t.status] ?? STATUS_META.skipped;
            const label = AGENT_LABELS[t.agent] ?? t.agent;
            return (
              <div key={`${t.agent}-${index}`} className="rounded bg-bg-secondary px-2 py-1.5">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5">
                    <span className="text-xs font-semibold text-text-primary">{label}</span>
                    {t.agent !== label ? (
                      <span className="font-mono text-[10px] text-text-muted">{t.agent}</span>
                    ) : null}
                    <span className={`rounded px-1.5 py-px text-[10px] font-medium ${meta.className}`}>
                      {meta.label}
                    </span>
                  </div>
                  <div className="flex items-center gap-2 text-[10px] text-text-muted">
                    <span>{t.llm_calls ?? 0} LLM</span>
                    <span>{(t.llm_ms ?? 0)}ms</span>
                    <span>{(t.total_ms ?? 0)}ms</span>
                  </div>
                </div>

                {t.input_excerpt ? (
                  <div className="mt-1 break-words text-[11px] leading-snug text-text-secondary">
                    <span className="text-text-muted">入·</span>
                    {t.input_excerpt}
                  </div>
                ) : null}

                {t.output ? (
                  <div className="mt-0.5 break-words text-[11px] leading-snug text-text-secondary">
                    <span className="text-text-muted">出·</span>
                    {t.output}
                  </div>
                ) : null}

                {t.error ? (
                  <div className="mt-0.5 break-words text-[11px] leading-snug text-accent-red">
                    <span className="text-text-muted">错·</span>
                    {t.error}
                  </div>
                ) : null}
              </div>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
