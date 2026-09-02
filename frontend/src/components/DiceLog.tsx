import { useGameStore } from '../store/gameStore';
import type { DiceLogEntry } from '../types/game';

/** 骰值日志（玩家视图：暗骰已脱敏；DM 视图经 useRollLog 拉全量）。 */
export function DiceLog({ entries }: { entries?: DiceLogEntry[] }) {
  const diceLog = useGameStore((s) => s.diceLog);
  const list = entries !== undefined ? entries : diceLog;

  return (
    <div className="rounded-xl border border-bg-tertiary bg-bg-secondary p-4">
      <h3 className="mb-2 text-sm font-semibold text-text-primary">🎲 骰值记录</h3>
      <div className="max-h-40 space-y-1 overflow-y-auto text-xs">
        {list.length === 0 && <div className="text-text-muted">暂无掷骰</div>}
        {list.map((entry) => {
          if (entry.visibility === 'secret') {
            return (
              <div key={entry.id} className="text-text-muted italic">
                🎲 {entry.label} — <span className="text-accent-purple">DM 暗骰（结果隐藏）</span>
              </div>
            );
          }
          const r = entry.result;
          if (!r) return null;
          const rollsTxt = r.rolls.map((x, i) =>
            i === r.rolls.length - 1 ? `${x}` : `${x}+`,
          ).join('');
          const advTxt = r.advantage === 'adv' ? ' 优势' : r.advantage === 'dis' ? ' 劣势' : '';
          const modTxt = r.modifier > 0 ? `+${r.modifier}` : r.modifier < 0 ? `${r.modifier}` : '';
          return (
            <div key={entry.id} className="flex justify-between text-text-primary">
              <span>{entry.label}: d20={rollsTxt}{modTxt}{advTxt}</span>
              <span className="font-bold text-accent-green">{r.total}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
