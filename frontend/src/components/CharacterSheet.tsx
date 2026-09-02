import type { GameState } from '../types/game';

/** D&D 5e 角色卡：AC/HP/六维/熟练/XP/生命骰/状态。 */
export function CharacterSheet({ gameState }: { gameState: GameState }) {
  const player = gameState.player as Record<string, unknown>;
  const stats = (player.stats ?? {}) as Record<string, number>;
  const hp = (player.hp ?? {}) as { current: number; max: number };
  const hitDice = player.hit_dice as { current?: number; max?: number; sides?: number } | undefined;
  const conditions = (player.conditions ?? []) as string[];
  const exhaustion = (player.exhaustion ?? 0) as number;

  const abilityEntries: [string, string][] = [
    ['力量', 'strength'],
    ['敏捷', 'dexterity'],
    ['体质', 'constitution'],
    ['智力', 'intelligence'],
    ['感知', 'wisdom'],
    ['魅力', 'charisma'],
  ];

  const hpPct = hp.max > 0 ? Math.round((hp.current / hp.max) * 100) : 0;

  return (
    <div className="rounded-xl border border-bg-tertiary bg-bg-secondary p-4">
      <div className="mb-2 flex items-baseline justify-between">
        <h3 className="text-sm font-semibold text-text-primary">
          {String(player.name ?? '冒险者')}
          <span className="ml-2 text-xs font-normal text-text-muted">
            {String(player.race ?? '')} · {String(player.class ?? '')} Lv.{String(player.level ?? 1)}
          </span>
        </h3>
        {String(player.background ?? '') && (
          <span className="text-xs text-text-muted">{String(player.background)}</span>
        )}
      </div>

      {/* HP / AC / XP / 生命骰 */}
      <div className="mb-3 grid grid-cols-4 gap-2 text-center text-xs">
        <div className="rounded-lg bg-bg-tertiary/50 p-2">
          <div className="text-text-muted">HP</div>
          <div className="font-bold text-accent-red">{hp.current}/{hp.max}</div>
          <div className="mt-1 h-1 overflow-hidden rounded bg-bg-tertiary">
            <div className="h-full bg-accent-red" style={{ width: `${hpPct}%` }} />
          </div>
        </div>
        <div className="rounded-lg bg-bg-tertiary/50 p-2">
          <div className="text-text-muted">AC</div>
          <div className="font-bold text-accent-blue">{String(player.ac ?? 10)}</div>
        </div>
        <div className="rounded-lg bg-bg-tertiary/50 p-2">
          <div className="text-text-muted">XP</div>
          <div className="font-bold text-accent-green">{String(player.xp ?? 0)}</div>
        </div>
        <div className="rounded-lg bg-bg-tertiary/50 p-2">
          <div className="text-text-muted">熟练</div>
          <div className="font-bold text-accent-purple">
            +{String(player.proficiency_bonus ?? 0)}
          </div>
        </div>
      </div>

      {/* 六维 */}
      <div className="mb-2 grid grid-cols-3 gap-1.5 text-center text-xs">
        {abilityEntries.map(([cn, key]) => {
          const score = Number(stats[key] ?? 10);
          const mod = Math.floor((score - 10) / 2);
          return (
            <div key={key} className="rounded bg-bg-tertiary/50 px-1 py-1">
              <span className="text-text-muted">{cn}</span>{' '}
              <span className="font-semibold text-text-primary">{score}</span>{' '}
              <span className={mod >= 0 ? 'text-accent-green' : 'text-accent-red'}>
                {mod >= 0 ? `+${mod}` : mod}
              </span>
            </div>
          );
        })}
      </div>

      {/* 生命骰 / 力竭 / 状态 */}
      <div className="space-y-1 text-xs text-text-muted">
        {hitDice && (
          <div>
            生命骰: <span className="text-text-primary">{hitDice.current ?? 0}/{hitDice.max ?? 0}</span>
            {hitDice.sides ? ` d${hitDice.sides}` : ''}
          </div>
        )}
        {exhaustion > 0 && (
          <div>
            力竭等级: <span className="text-accent-red">{exhaustion}</span>
            （d20 检定 −{exhaustion * 2}、速度 −{exhaustion * 5} 尺）
          </div>
        )}
        {conditions.length > 0 && (
          <div>
            状态: <span className="text-accent-amber">{conditions.join('、')}</span>
          </div>
        )}
      </div>
    </div>
  );
}
