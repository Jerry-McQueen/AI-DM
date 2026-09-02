import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import { useGameApi } from '../hooks/useGameApi';
import { useGameStore } from '../store/gameStore';
import type { CharacterListItem } from '../types/game';

const ABILITY_LABELS = ['力量', '敏捷', '体质', '智力', '感知', '魅力'];
const ABILITY_KEYS = ['STR', 'DEX', 'CON', 'INT', 'WIS', 'CHA'];
const METHODS = [
  { value: 'roll', label: '掷骰 (4d6 取 3)' },
  { value: 'point_buy', label: '购点法 (27点)' },
  { value: 'custom', label: '自定义 (3-20)' },
] as const;

// 2024 购点成本表（book-xphb：8=0 … 15=9）
const POINT_BUY_COSTS: Record<number, number> = {
  8: 0, 9: 1, 10: 2, 11: 3, 12: 4, 13: 5, 14: 7, 15: 9,
};
const POINT_BUY_BUDGET = 27;

export default function CharacterCreate(): JSX.Element {
  const navigate = useNavigate();
  const api = useGameApi();

  const activeModule = useGameStore((s) => s.activeModule);
  const language = useGameStore((s) => s.language);
  const setCharacterName = useGameStore((s) => s.setCharacterName);
  const setGameData = useGameStore((s) => s.setGameData);
  const clearMessages = useGameStore((s) => s.clearMessages);
  const error = useGameStore((s) => s.error);

  const [meta, setMeta] = useState<{ races: string[]; classes: string[]; backgrounds: string[] }>({
    races: [],
    classes: [],
    backgrounds: [],
  });
  const [characters, setCharacters] = useState<CharacterListItem[]>([]);

  const [name, setName] = useState('');
  const [race, setRace] = useState('');
  const [cls, setCls] = useState('');
  const [background, setBackground] = useState('');
  const [method, setMethod] = useState<'roll' | 'point_buy' | 'custom'>('roll');
  const [customScores, setCustomScores] = useState<number[]>([10, 10, 10, 10, 10, 10]);
  const [pointBuyScores, setPointBuyScores] = useState<number[]>([8, 8, 8, 8, 8, 8]);

  const pointBuySpent = pointBuyScores.reduce((acc, s) => acc + (POINT_BUY_COSTS[s] ?? 0), 0);
  const pointBuyRemaining = POINT_BUY_BUDGET - pointBuySpent;

  const adjustPointBuy = (index: number, delta: 1 | -1): void => {
    setPointBuyScores((prev) => {
      const next = [...prev];
      const target = next[index] + delta;
      if (target < 8 || target > 15) return prev;
      if (delta === 1 && (POINT_BUY_COSTS[target] ?? 0) - (POINT_BUY_COSTS[next[index]] ?? 0) > pointBuyRemaining) {
        return prev; // 点数不足
      }
      next[index] = target;
      return next;
    });
  };

  const moduleName = activeModule?.name ?? activeModule?.id ?? '';

  useEffect(() => {
    let alive = true;
    const run = async (): Promise<void> => {
      try {
        const [metaData, chars] = await Promise.all([api.fetchCharacterMeta(), api.listCharacters()]);
        if (!alive) return;
        setMeta(metaData);
        setCharacters(chars);
        setRace(metaData.races[0] ?? '');
        setCls(metaData.classes[0] ?? '');
        setBackground(metaData.backgrounds[0] ?? '');
      } catch {
        // 错误由 useGameApi 写入 store
      }
    };
    void run();
    return () => {
      alive = false;
    };
  }, [api]);

  const canStart = useMemo(() => name.trim().length >= 1 && race && cls && background, [name, race, cls, background]);

  const startWithCharacter = async (characterName: string): Promise<void> => {
    if (!activeModule) return;
    setCharacterName(characterName);
    const resp = await api.startGame(activeModule.id, language, characterName);
    setGameData(resp);
    clearMessages();
    navigate('/game');
  };

  const onCreate = async (): Promise<void> => {
    if (!canStart) return;
    try {
      const resp = await api.createCharacter({
        player_name: name.trim(),
        race,
        class_name: cls,
        background,
        level: 1,
        method,
        custom_scores:
          method === 'custom' ? customScores : method === 'point_buy' ? pointBuyScores : null,
      });
      if (resp.ok) {
        const createdName = (resp.character?.player_name as string) || name.trim();
        await startWithCharacter(createdName);
      }
    } catch {
      // 错误由 useGameApi 处理
    }
  };

  return (
    <div className="min-h-screen bg-bg-primary text-text-primary p-8">
      <div className="mx-auto max-w-5xl">
        <header className="mb-6 flex items-center justify-between">
          <div>
            <h1 className="text-3xl font-bold">🎭 创建角色</h1>
            <p className="mt-1 text-sm text-text-secondary">
              模组：{moduleName} · 语言：{language}
            </p>
          </div>
          <button
            type="button"
            className="rounded border border-bg-tertiary px-3 py-1 text-sm text-text-secondary hover:text-text-primary"
            onClick={() => navigate('/')}
          >
            ← 返回
          </button>
        </header>

        {error ? (
          <div className="mb-4 rounded border border-accent-red/40 bg-accent-red/10 p-3 text-sm">{error}</div>
        ) : null}

        <div className="grid gap-6 lg:grid-cols-2">
          {/* 已有角色 */}
          <section className="rounded-xl border border-bg-tertiary bg-bg-secondary p-5">
            <h2 className="mb-3 text-lg font-semibold">已有角色</h2>
            {characters.length === 0 ? (
              <p className="text-sm text-text-muted">暂无角色，请在右侧创建。</p>
            ) : (
              <ul className="space-y-2">
                {characters.map((c) => (
                  <li
                    key={c.player_name}
                    className="flex items-center justify-between rounded-lg border border-bg-tertiary bg-bg-tertiary/30 px-3 py-2"
                  >
                    <div>
                      <div className="text-sm font-medium">{c.player_name}</div>
                      <div className="text-xs text-text-muted">
                        {c.race} · {c.class_name} · Lv.{c.level}
                      </div>
                    </div>
                    <button
                      type="button"
                      className="rounded bg-accent-green/70 px-3 py-1 text-xs hover:bg-accent-green"
                      onClick={() => void startWithCharacter(c.player_name)}
                    >
                      用此角色开局
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {/* 创建角色 */}
          <section className="rounded-xl border border-bg-tertiary bg-bg-secondary p-5">
            <h2 className="mb-4 text-lg font-semibold">创建新角色</h2>

            <label className="mb-1 block text-xs text-text-muted">角色名</label>
            <input
              className="mb-3 w-full rounded-md border border-bg-tertiary bg-bg-tertiary/40 px-3 py-2 text-sm outline-none focus:border-accent-blue"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="输入角色名"
            />

            <div className="mb-3 grid grid-cols-3 gap-2">
              {[
                { label: '种族', options: meta.races, value: race, set: setRace },
                { label: '职业', options: meta.classes, value: cls, set: setCls },
                { label: '背景', options: meta.backgrounds, value: background, set: setBackground },
              ].map((f) => (
                <div key={f.label}>
                  <label className="mb-1 block text-xs text-text-muted">{f.label}</label>
                  <select
                    className="w-full rounded-md border border-bg-tertiary bg-bg-tertiary/40 px-2 py-2 text-sm outline-none focus:border-accent-blue"
                    value={f.value}
                    onChange={(e) => f.set(e.target.value)}
                  >
                    {f.options.map((opt) => (
                      <option key={opt} value={opt}>
                        {opt}
                      </option>
                    ))}
                  </select>
                </div>
              ))}
            </div>

            <label className="mb-1 block text-xs text-text-muted">属性生成方式</label>
            <div className="mb-3 flex flex-wrap gap-2">
              {METHODS.map((m) => (
                <button
                  key={m.value}
                  type="button"
                  onClick={() => setMethod(m.value)}
                  className={`rounded border px-3 py-1 text-xs ${
                    method === m.value
                      ? 'border-accent-blue bg-accent-blue/20 text-accent-blue'
                      : 'border-bg-tertiary text-text-secondary hover:text-text-primary'
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>

            {method === 'point_buy' ? (
              <div className="mb-3 rounded-lg border border-bg-tertiary bg-bg-tertiary/30 p-3">
                <div className="mb-2 flex items-center justify-between text-xs">
                  <span className="text-text-muted">27 点购点分配（8-15，成本递增；背景还会提供 +2/+1）</span>
                  <span className={pointBuyRemaining > 0 ? 'text-accent-green' : 'text-text-muted'}>
                    剩余 {pointBuyRemaining} 点
                  </span>
                </div>
                <div className="grid grid-cols-3 gap-2">
                  {ABILITY_KEYS.map((key, i) => {
                    const score = pointBuyScores[i];
                    const cost = POINT_BUY_COSTS[score] ?? 0;
                    return (
                      <div key={key} className="rounded bg-bg-tertiary/40 p-2 text-center">
                        <label className="block text-[10px] text-text-muted">
                          {ABILITY_LABELS[i]}（{key}）
                        </label>
                        <div className="mt-1 flex items-center justify-center gap-2">
                          <button
                            type="button"
                            className="h-6 w-6 rounded bg-bg-tertiary text-text-secondary hover:text-accent-red disabled:opacity-30"
                            disabled={score <= 8}
                            onClick={() => adjustPointBuy(i, -1)}
                          >
                            −
                          </button>
                          <span className="w-6 text-center text-sm font-semibold">{score}</span>
                          <button
                            type="button"
                            className="h-6 w-6 rounded bg-bg-tertiary text-text-secondary hover:text-accent-green disabled:opacity-30"
                            disabled={
                              score >= 15 ||
                              (POINT_BUY_COSTS[score + 1] ?? 99) - cost > pointBuyRemaining
                            }
                            onClick={() => adjustPointBuy(i, 1)}
                          >
                            +
                          </button>
                        </div>
                        <div className="text-[10px] text-text-muted">花费 {cost} 点</div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : null}

            {method === 'custom' ? (
              <div className="mb-3 rounded-lg border border-bg-tertiary bg-bg-tertiary/30 p-3">
                <div className="grid grid-cols-6 gap-2">
                  {ABILITY_KEYS.map((key, i) => (
                    <div key={key}>
                      <label className="block text-center text-[10px] text-text-muted">
                        {ABILITY_LABELS[i]} ({key})
                      </label>
                      <input
                        type="number"
                        min={8}
                        max={18}
                        className="w-full rounded-md border border-bg-tertiary bg-bg-tertiary/40 px-1 py-1 text-center text-sm outline-none focus:border-accent-blue"
                        value={customScores[i]}
                        onChange={(e) => {
                          const v = Number(e.target.value);
                          const next = [...customScores];
                          next[i] = Number.isFinite(v) ? Math.min(18, Math.max(8, v)) : 8;
                          setCustomScores(next);
                        }}
                      />
                    </div>
                  ))}
                </div>
              </div>
            ) : null}

            <button
              type="button"
              disabled={!canStart}
              className="w-full rounded-md bg-accent-blue/80 px-4 py-2 text-sm font-medium hover:bg-accent-blue disabled:opacity-40"
              onClick={() => void onCreate()}
            >
              创建并开局
            </button>
          </section>
        </div>
      </div>
    </div>
  );
}
