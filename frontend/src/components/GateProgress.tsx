import type { GatesStatus } from '../types/game';

interface GateProgressProps {
  gatesStatus: GatesStatus | null;
  onAdvance: () => void;
  loading: boolean;
}

function maskTarget(target: string, unlocked: boolean): string {
  if (!unlocked) {
    return '???';
  }
  return target.length > 8 ? `${target.slice(0, 8)}...` : target;
}

export default function GateProgress({ gatesStatus, onAdvance, loading }: GateProgressProps): JSX.Element {
  const totalRequired = gatesStatus?.total_required ?? 0;
  const unlockedRequired = gatesStatus?.unlocked_required ?? 0;
  const allRequiredCleared = gatesStatus?.all_required_cleared ?? false;
  const percent = totalRequired > 0 ? Math.round((unlockedRequired / totalRequired) * 100) : 100;

  return (
    <div className="rounded-lg border border-bg-tertiary bg-bg-secondary p-3">
      <div className="mb-2 text-sm font-semibold">🔓 Gate 进度</div>
      <div className="h-2 w-full rounded bg-bg-tertiary overflow-hidden">
        <div className="h-full bg-accent-green transition-all" style={{ width: `${percent}%` }} />
      </div>
      <div className="mt-2 text-xs text-text-secondary">
        {unlockedRequired} / {totalRequired}
      </div>

      <div className="mt-3 space-y-2">
        {(gatesStatus?.gates ?? []).map((gate) => (
          <div
            key={gate.id}
            className={`rounded border px-2 py-1 text-xs ${
              gate.required ? 'border-accent-green/40' : 'border-bg-tertiary'
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <span className={gate.unlocked ? 'text-accent-green' : 'text-text-muted'}>
                {gate.unlocked ? '✓' : '○'} {maskTarget(gate.semantic_target, gate.unlocked)}
              </span>
              <span className="text-text-muted">{gate.id}</span>
            </div>
          </div>
        ))}
      </div>

      {allRequiredCleared ? (
        <button
          type="button"
          className="mt-3 w-full rounded bg-accent-purple/80 px-3 py-2 text-sm font-medium hover:bg-accent-purple disabled:opacity-50"
          disabled={loading}
          onClick={onAdvance}
        >
          继续深入
        </button>
      ) : null}
    </div>
  );
}
