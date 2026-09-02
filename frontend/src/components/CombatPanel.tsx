import type { GameState } from '../types/game';

interface CombatParticipant {
  name: string;
  side: 'player' | 'enemy';
  hp: number;
  max_hp: number;
  ac: number;
  initiative: number;
  conditions?: string[];
}

interface CombatStateData {
  active?: boolean;
  round?: number;
  participants?: CombatParticipant[];
  order?: string[];
  surprised?: string[];
}

/** 战斗面板：先攻序 + HP 条（仅战斗活跃时显示）。 */
export function CombatPanel({ gameState }: { gameState: GameState }) {
  const world = gameState.world as Record<string, unknown>;
  const combat = (world.combat ?? null) as CombatStateData | null;
  if (!combat || !combat.active) {
    return null;
  }

  const participants = combat.participants ?? [];
  const order = combat.order ?? participants.map((p) => p.name);
  const ordered = [...participants].sort(
    (a, b) => order.indexOf(a.name) - order.indexOf(b.name),
  );

  return (
    <div className="rounded-xl border border-bg-tertiary bg-bg-secondary p-4">
      <h3 className="mb-2 text-sm font-semibold text-text-primary">
        ⚔️ 战斗 · 第 {combat.round ?? 1} 轮
        {combat.surprised && combat.surprised.length > 0 && (
          <span className="ml-2 text-xs font-normal text-accent-amber">
            {combat.surprised.join('、')} 被突袭（先攻劣势）
          </span>
        )}
      </h3>
      <div className="space-y-2">
        {ordered.map((p) => {
          const pct = p.max_hp > 0 ? Math.round((p.hp / p.max_hp) * 100) : 0;
          const isPlayer = p.side === 'player';
          return (
            <div key={p.name} className="text-xs">
              <div className="mb-0.5 flex justify-between">
                <span className={isPlayer ? 'text-accent-blue' : 'text-accent-red'}>
                  {p.name}
                  {isPlayer ? '' : ` (AC ${p.ac})`}
                  <span className="ml-1 text-text-muted">先攻 {p.initiative}</span>
                </span>
                <span className="text-text-muted">
                  {p.hp}/{p.max_hp}
                  {p.conditions && p.conditions.length > 0 && (
                    <span className="ml-1 text-accent-amber">{p.conditions.join('、')}</span>
                  )}
                </span>
              </div>
              <div className="h-1.5 overflow-hidden rounded bg-bg-tertiary">
                <div
                  className={`h-full ${isPlayer ? 'bg-accent-blue' : 'bg-accent-red'}`}
                  style={{ width: `${pct}%` }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
