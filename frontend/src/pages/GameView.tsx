import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import ChatPanel from '../components/ChatPanel';
import { LevelUpWizard } from '../components/LevelUpWizard';
import SaveManager from '../components/SaveManager';
import { SecretRollIndicator } from '../components/SecretRollIndicator';
import SettingsModal from '../components/SettingsModal';
import SidePanel from '../components/SidePanel';
import Toolbar from '../components/Toolbar';
import { useGameApi } from '../hooks/useGameApi';
import { useGameSocket } from '../hooks/useGameSocket';
import { useGameStore } from '../store/gameStore';
import type { SaveInfo } from '../types/game';

export default function GameView(): JSX.Element {
  const navigate = useNavigate();
  const api = useGameApi();
  const { connect, disconnect, sendQuestion, sendAdvanceChapter } = useGameSocket();

  const loading = useGameStore((s) => s.loading);
  const gameState = useGameStore((s) => s.gameState);
  const gatesStatus = useGameStore((s) => s.gatesStatus);
  const chapterInfo = useGameStore((s) => s.chapterInfo);
  const activeModule = useGameStore((s) => s.activeModule);
  const language = useGameStore((s) => s.language);
  const characterName = useGameStore((s) => s.characterName);
  const messages = useGameStore((s) => s.messages);
  const error = useGameStore((s) => s.error);
  const setGameData = useGameStore((s) => s.setGameData);
  const setGameState = useGameStore((s) => s.setGameState);
  const setGatesStatus = useGameStore((s) => s.setGatesStatus);
  const clearMessages = useGameStore((s) => s.clearMessages);

  const [saveOpen, setSaveOpen] = useState(false);
  const [saves, setSaves] = useState<SaveInfo[]>([]);
  const [statusText, setStatusText] = useState<string | null>(null);
  const [mobilePanelOpen, setMobilePanelOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);

  useEffect(() => {
    connect();
    return () => {
      disconnect();
    };
  }, [connect, disconnect]);

  useEffect(() => {
    if (gameState) return;
    // 直接打开/刷新 /game：从服务端恢复会话，失败才回首页
    let alive = true;
    void (async () => {
      try {
        const [state, gates] = await Promise.all([
          api.fetchGameState(),
          api.fetchGatesStatus(),
        ]);
        if (!alive) return;
        setGameState(state);
        setGatesStatus(gates);
      } catch {
        if (alive) navigate('/');
      }
    })();
    return () => {
      alive = false;
    };
  }, [gameState, navigate, api, setGameState, setGatesStatus]);

  useEffect(() => {
    if (!saveOpen) {
      return;
    }
    const loadSaves = async (): Promise<void> => {
      try {
        const list = await api.fetchSaves();
        setSaves(list);
      } catch {
        // 错误由 useGameApi 写入 store
      }
    };
    void loadSaves();
  }, [api, saveOpen]);

  const world = (gameState?.world ?? {}) as Record<string, unknown>;
  const progress = (gameState?.progress ?? {}) as Record<string, unknown>;
  const chapterName = String(chapterInfo?.name ?? world.current_chapter ?? 'Unknown');
  const moduleName = activeModule?.name ?? activeModule?.id ?? 'Unknown Module';

  const turnCount = Number(progress.turn_count ?? 0);
  const currentChapterId = String(world.current_chapter ?? '');
  const chapterQuestionCount = (progress.chapter_question_count as Record<string, number> | undefined) ?? {};
  const questionCount = Number(chapterQuestionCount[currentChapterId] ?? 0);

  const currentModuleId = activeModule?.id ?? '';

  const SUGGESTIONS_BY_MODE: Record<string, string[]> = {
    rpg: ['查看四周', '检查背包', '与附近的人交谈', '继续前进'],
    lateral_thinking: ['这是什么？', '案发时间是什么时候？', '死者的身份是什么？', '请给一个提示'],
  };
  const suggestions = SUGGESTIONS_BY_MODE[activeModule?.game_mode ?? ''] ?? [];

  const onSave = async (): Promise<void> => {
    try {
      await api.saveGame();
      setStatusText('存档成功');
      window.setTimeout(() => setStatusText(null), 2000);
    } catch {
      // 错误由 useGameApi 处理
    }
  };

  const onNewGame = async (): Promise<void> => {
    if (!currentModuleId) {
      return;
    }
    if (!window.confirm('确认开始新游戏？当前进度会被覆盖。')) {
      return;
    }
    try {
      const resp = await api.startGame(currentModuleId, language, characterName ?? undefined);
      setGameData(resp);
      clearMessages();
      setStatusText('已开始新游戏');
      window.setTimeout(() => setStatusText(null), 2000);
    } catch {
      // 错误由 useGameApi 处理
    }
  };

  const onLoadSave = async (save: SaveInfo, useBackup = false): Promise<void> => {
    const targetModuleId = save.module_id || currentModuleId;
    if (!targetModuleId) {
      return;
    }
    try {
      const resp = await api.loadGame(targetModuleId, useBackup);
      setGameData(resp);
      clearMessages();
      setSaveOpen(false);
      setStatusText(useBackup ? '已加载备份存档' : '已加载存档');
      window.setTimeout(() => setStatusText(null), 2000);
    } catch {
      // 错误由 useGameApi 处理
    }
  };

  const panelClass = useMemo(() => 'hidden lg:block lg:w-80 border-l border-bg-tertiary', []);

  return (
    <div className="h-screen flex flex-col bg-bg-primary text-text-primary">
      <Toolbar
        moduleName={moduleName}
        chapterName={chapterName}
        loading={loading}
        statusText={statusText}
        onSave={() => void onSave()}
        onLoad={() => setSaveOpen(true)}
        onNewGame={() => void onNewGame()}
        onSettings={() => setSettingsOpen(true)}
        onBack={() => navigate('/')}
      />

      {error ? <div className="px-4 py-2 text-sm bg-accent-red/10 text-accent-red border-b border-accent-red/30">{error}</div> : null}

      <div className="flex-1 flex overflow-hidden">
        <div className="flex-1">
          <ChatPanel messages={messages} loading={loading} onSend={sendQuestion} suggestions={suggestions} />
        </div>

        <div className={panelClass}>
          <SidePanel
            chapterInfo={chapterInfo}
            gatesStatus={gatesStatus}
            turnCount={turnCount}
            questionCount={questionCount}
            onAdvance={sendAdvanceChapter}
            loading={loading}
            gameState={gameState}
          />
        </div>
      </div>

      <SaveManager
        open={saveOpen}
        saves={saves}
        moduleId={currentModuleId}
        loading={loading}
        onClose={() => setSaveOpen(false)}
        onLoad={(save) => void onLoadSave(save, false)}
        onLoadBackup={(save) => void onLoadSave(save, true)}
      />

      <button
        type="button"
        className="lg:hidden fixed bottom-4 right-4 rounded-full bg-accent-purple/85 px-4 py-2 text-sm shadow-lg"
        onClick={() => setMobilePanelOpen(true)}
      >
        章节信息
      </button>

      {mobilePanelOpen ? (
        <div className="lg:hidden fixed inset-0 z-40 bg-black/60" onClick={() => setMobilePanelOpen(false)}>
          <div
            className="absolute inset-x-0 bottom-0 max-h-[70vh] rounded-t-xl border border-bg-tertiary bg-bg-primary"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between p-3 border-b border-bg-tertiary">
              <div className="text-sm font-semibold">章节信息面板</div>
              <button type="button" className="text-text-secondary" onClick={() => setMobilePanelOpen(false)}>
                关闭
              </button>
            </div>
            <SidePanel
              chapterInfo={chapterInfo}
              gatesStatus={gatesStatus}
              turnCount={turnCount}
              questionCount={questionCount}
              onAdvance={sendAdvanceChapter}
              loading={loading}
              gameState={gameState}
            />
          </div>
        </div>
      ) : null}

      {/* D&D 5e：DM 暗骰提示 + 升级向导 */}
      <SecretRollIndicator />
      <LevelUpWizard />

      {/* API 接入设置 */}
      <SettingsModal open={settingsOpen} onClose={() => setSettingsOpen(false)} />
    </div>
  );
}
