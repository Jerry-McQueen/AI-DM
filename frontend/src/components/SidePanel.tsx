import type { GameState, GatesStatus } from '../types/game';
import { CharacterSheet } from './CharacterSheet';
import { CombatPanel } from './CombatPanel';
import { DiceLog } from './DiceLog';
import { EquipmentPanel } from './EquipmentPanel';
import GateProgress from './GateProgress';
import SoupTextCard from './SoupTextCard';

interface SidePanelProps {
  chapterInfo: Record<string, unknown> | null;
  gatesStatus: GatesStatus | null;
  turnCount: number;
  questionCount: number;
  onAdvance: () => void;
  loading: boolean;
  gameState?: GameState | null;
}

export default function SidePanel({
  chapterInfo,
  gatesStatus,
  turnCount,
  questionCount,
  onAdvance,
  loading,
  gameState,
}: SidePanelProps): JSX.Element {
  const chapterName = String(chapterInfo?.name ?? 'Unknown Chapter');
  const soupText = String(chapterInfo?.soup_text ?? '');
  const isRpg = gameState?.player != null && Boolean(
    (gameState.player as Record<string, unknown>).class,
  );

  return (
    <div className="h-full overflow-y-auto bg-bg-primary p-3 space-y-3">
      {isRpg && gameState ? (
        <>
          <CharacterSheet gameState={gameState} />
          <CombatPanel gameState={gameState} />
          <EquipmentPanel gameState={gameState} />
          <DiceLog />
        </>
      ) : (
        <>
          <SoupTextCard chapterName={chapterName} soupText={soupText} />
          <GateProgress gatesStatus={gatesStatus} onAdvance={onAdvance} loading={loading} />

          <div className="rounded-lg border border-bg-tertiary bg-bg-secondary p-3 text-xs text-text-secondary space-y-1">
            <div>章节：{chapterName}</div>
            <div>总回合：{turnCount}</div>
            <div>本章提问数：{questionCount}</div>
          </div>
        </>
      )}
    </div>
  );
}
