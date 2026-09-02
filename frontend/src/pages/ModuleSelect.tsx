import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import SettingsModal from '../components/SettingsModal';
import { useGameApi } from '../hooks/useGameApi';
import { useGameStore } from '../store/gameStore';
import type { Language, ModuleInfo, SaveInfo } from '../types/game';
import { LANGUAGE_OPTIONS, LANGUAGE_STORAGE_KEY } from '../types/game';

function modeLabel(mode: ModuleInfo['game_mode']): string {
  return mode === 'lateral_thinking' ? '海龟汤' : 'RPG';
}

export default function ModuleSelect(): JSX.Element {
  const navigate = useNavigate();
  const api = useGameApi();

  const modules = useGameStore((s) => s.modules);
  const loading = useGameStore((s) => s.loading);
  const error = useGameStore((s) => s.error);
  const language = useGameStore((s) => s.language);
  const setLanguage = useGameStore((s) => s.setLanguage);

  const setModules = useGameStore((s) => s.setModules);
  const setGameData = useGameStore((s) => s.setGameData);
  const setActiveModule = useGameStore((s) => s.setActiveModule);
  const clearMessages = useGameStore((s) => s.clearMessages);

  const selectLanguage = (lang: Language): void => {
    setLanguage(lang);
    try {
      window.localStorage.setItem(LANGUAGE_STORAGE_KEY, lang);
    } catch {
      // noop
    }
  };

  const [saves, setSaves] = useState<SaveInfo[]>([]);
  const [settingsOpen, setSettingsOpen] = useState(false);

  useEffect(() => {
    let alive = true;

    const run = async (): Promise<void> => {
      try {
        const [mods, saveList] = await Promise.all([api.fetchModules(), api.fetchSaves()]);
        if (!alive) return;
        setModules(mods);
        setSaves(saveList);
      } catch {
        // 错误写入 store，由 useGameApi 统一处理
      }
    };

    void run();
    return () => {
      alive = false;
    };
  }, [api, setModules, setSaves]);

  const savesMap = useMemo(() => {
    const m = new Map<string, SaveInfo>();
    for (const item of saves) {
      m.set(item.module_id, item);
    }
    return m;
  }, [saves]);

  const onStart = async (moduleId: string): Promise<void> => {
    try {
      const resp = await api.startGame(moduleId, language);
      setGameData(resp);
      setActiveModule(resp.module_info);
      clearMessages();
      navigate('/game');
    } catch {
      // 错误已由 hook 写入 store
    }
  };

  const onLoad = async (moduleId: string): Promise<void> => {
    try {
      const resp = await api.loadGame(moduleId);
      setGameData(resp);
      setActiveModule(resp.module_info);
      clearMessages();
      navigate('/game');
    } catch {
      // 错误已由 hook 写入 store
    }
  };

  return (
    <div className="min-h-screen bg-bg-primary text-text-primary p-8">
      <div className="mx-auto max-w-6xl">
        <header className="mb-8 flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-4xl font-bold">🎲 AI Dungeon Master</h1>
            <p className="mt-2 text-text-secondary">选择游戏模块开始冒险</p>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-xs text-text-muted">语言</span>
            <div className="flex items-center rounded-lg border border-bg-tertiary bg-bg-secondary p-1">
              {LANGUAGE_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => selectLanguage(opt.value)}
                  className={`rounded px-3 py-1 text-xs transition ${
                    language === opt.value
                      ? 'bg-accent-blue/80 text-white'
                      : 'text-text-secondary hover:text-text-primary'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
            <button
              type="button"
              className="rounded-lg border border-bg-tertiary bg-bg-secondary px-3 py-1 text-xs text-text-secondary hover:text-text-primary"
              onClick={() => setSettingsOpen(true)}
            >
              ⚙️ API 设置
            </button>
          </div>
        </header>

        {error ? <div className="mb-4 rounded border border-accent-red/40 bg-accent-red/10 p-3 text-sm">{error}</div> : null}

        <div className="grid gap-4 md:grid-cols-2">
          {modules.map((module) => {
            const save = savesMap.get(module.id);
            return (
              <div
                key={module.id}
                className="rounded-xl border border-bg-tertiary bg-bg-secondary p-5 shadow-lg transition hover:border-accent-purple/60 hover:shadow-accent-purple/10"
              >
                <div className="flex items-center justify-between">
                  <h2 className="text-xl font-semibold">{module.name}</h2>
                  <span className="rounded px-2 py-1 text-xs border border-bg-tertiary text-text-secondary">
                    模式: {modeLabel(module.game_mode)}
                  </span>
                </div>
                <p className="mt-3 text-sm text-text-secondary">{module.description || '暂无描述'}</p>
                <p className="mt-2 text-xs text-text-muted">
                  作者: {module.author || 'Unknown'} · 版本: {module.version || 'N/A'}
                </p>

                <div className="mt-4 flex gap-2">
                  <button
                    type="button"
                    className="rounded bg-accent-blue/80 px-3 py-2 text-sm hover:bg-accent-blue disabled:opacity-50"
                    disabled={loading}
                    onClick={() => void onStart(module.id)}
                  >
                    快速开局
                  </button>

                  <button
                    type="button"
                    className="rounded bg-accent-purple/70 px-3 py-2 text-sm hover:bg-accent-purple disabled:opacity-50"
                    disabled={loading}
                    onClick={() => {
                      setActiveModule(module);
                      navigate('/character-create');
                    }}
                  >
                    🎭 角色开局
                  </button>

                  {save ? (
                    <div className="flex flex-col gap-1">
                      <button
                        type="button"
                        className="rounded bg-accent-green/80 px-3 py-2 text-sm hover:bg-accent-green disabled:opacity-50"
                        disabled={loading}
                        onClick={() => void onLoad(module.id)}
                        title={save.last_modified}
                      >
                        继续游戏
                      </button>
                      <span className="text-[11px] text-text-muted">{save.last_modified}</span>
                    </div>
                  ) : null}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* API 接入设置（不进游戏也能改） */}
      <SettingsModal open={settingsOpen} onClose={() => setSettingsOpen(false)} />
    </div>
  );
}
