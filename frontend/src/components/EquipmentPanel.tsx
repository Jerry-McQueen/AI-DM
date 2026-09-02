import { useGameSocket } from '../hooks/useGameSocket';
import type { GameState } from '../types/game';

interface ItemEntry {
  name: string;
  kind?: string;
  category?: string;
  damage?: string;
  mastery?: string;
  ac?: number;
  weight?: number;
}

interface EquippedData {
  main_hand: ItemEntry | null;
  off_hand: ItemEntry | null;
  armor: ItemEntry | null;
  attuned: ItemEntry[];
  worn: Record<string, ItemEntry>;
}

interface BackpackEntry {
  name: string;
  quantity: number;
  effect?: string;
  tags?: string[];
  weight?: number;
}

const SLOT_LABELS: [keyof Pick<EquippedData, 'main_hand' | 'off_hand' | 'armor'>, string][] = [
  ['main_hand', '主手'],
  ['off_hand', '副手'],
  ['armor', '护甲'],
];

/** 装备栏：身体槽位 + 同调 + 背包（装备/卸下/使用按钮）。 */
export function EquipmentPanel({ gameState }: { gameState: GameState }) {
  const { sendItemAction } = useGameSocket();
  const inventory = gameState.inventory as Record<string, unknown>;
  const equipped = (inventory.equipped ?? {}) as Partial<EquippedData>;
  const backpack = (inventory.backpack ?? []) as BackpackEntry[];
  const player = gameState.player as Record<string, unknown>;
  const strength = Number(((player.stats ?? {}) as Record<string, number>).strength ?? 10);
  const capacity = strength * 15;
  const weight = backpack.reduce(
    (acc, item) => acc + Number(item.weight ?? 0) * Number(item.quantity ?? 1),
    0,
  );
  const equippedWeight = SLOT_LABELS.reduce((acc, [slot]) => {
    const item = equipped[slot] as ItemEntry | null;
    return acc + Number(item?.weight ?? 0);
  }, 0);
  const totalWeight = weight + equippedWeight;

  return (
    <div className="rounded-xl border border-bg-tertiary bg-bg-secondary p-4">
      <div className="mb-2 flex items-baseline justify-between">
        <h3 className="text-sm font-semibold text-text-primary">🎒 装备栏</h3>
        <span className="text-xs text-text-muted">
          负重 {totalWeight}/{capacity} 磅
        </span>
      </div>

      {/* 身体槽位 */}
      <div className="mb-3 grid grid-cols-3 gap-2 text-center text-xs">
        {SLOT_LABELS.map(([slot, cn]) => {
          const item = equipped[slot] as ItemEntry | null;
          return (
            <div key={slot} className="rounded-lg bg-bg-tertiary/50 p-2">
              <div className="text-text-muted">{cn}</div>
              <div className="mt-0.5 font-semibold text-text-primary">
                {item?.name ?? '—'}
              </div>
              {item?.damage && <div className="text-text-muted">{item.damage}</div>}
              {item?.ac != null && <div className="text-text-muted">AC {item.ac}</div>}
              {item?.mastery && (
                <div className="text-accent-purple">精通·{item.mastery}</div>
              )}
              {item && (
                <button
                  onClick={() => sendItemAction('unequip', item.name)}
                  className="mt-1 rounded bg-bg-tertiary px-1.5 py-0.5 text-text-muted hover:text-accent-red"
                >
                  卸下
                </button>
              )}
            </div>
          );
        })}
      </div>

      {/* 同调 */}
      <div className="mb-3 text-xs text-text-muted">
        同调: {String((equipped.attuned ?? []).length)}/3
      </div>

      {/* 背包 */}
      <div className="space-y-1">
        {backpack.length === 0 && (
          <div className="text-xs text-text-muted">背包空空如也</div>
        )}
        {backpack.map((item) => (
          <div
            key={item.name}
            className="flex items-center justify-between rounded bg-bg-tertiary/30 px-2 py-1 text-xs"
          >
            <span className="text-text-primary">
              {item.name}
              <span className="ml-1 text-text-muted">×{item.quantity}</span>
            </span>
            <span className="flex gap-1">
              <button
                onClick={() => sendItemAction('equip', item.name)}
                className="rounded bg-bg-tertiary px-1.5 py-0.5 text-text-muted hover:text-accent-blue"
              >
                装备
              </button>
              <button
                onClick={() => sendItemAction('use', item.name)}
                className="rounded bg-bg-tertiary px-1.5 py-0.5 text-text-muted hover:text-accent-green"
              >
                使用
              </button>
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
