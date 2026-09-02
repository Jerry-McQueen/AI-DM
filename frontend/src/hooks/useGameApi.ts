import { useMemo } from 'react';

import type {
  CharacterCreateRequest,
  CharacterCreateResponse,
  CharacterListItem,
  CharacterMeta,
  GameState,
  GatesStatus,
  LlmSettings,
  ModuleInfo,
  SaveInfo,
  StartGameResponse,
} from '../types/game';
import { useGameStore } from '../store/gameStore';

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  });

  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const body = (await resp.json()) as { detail?: string; message?: string };
      detail = body.detail || body.message || detail;
    } catch {
      // noop
    }
    throw new Error(detail);
  }

  return (await resp.json()) as T;
}

export function useGameApi() {
  const setError = useGameStore((s) => s.setError);
  const setLoading = useGameStore((s) => s.setLoading);

  return useMemo(() => {
    const wrap = async <T>(fn: () => Promise<T>): Promise<T> => {
      setLoading(true);
      setError(null);
      try {
        return await fn();
      } catch (error) {
        const message = error instanceof Error ? error.message : String(error);
        setError(message);
        throw error;
      } finally {
        setLoading(false);
      }
    };

    const fetchModules = () =>
      wrap(async () => {
        const data = await requestJson<{ modules: ModuleInfo[] }>('/api/modules/');
        return data.modules;
      });

    const fetchLlmSettings = () =>
      wrap(() => requestJson<LlmSettings>('/api/settings/llm'));

    const updateLlmSettings = (req: {
      provider?: string;
      model?: string;
      base_url?: string;
      api_key?: string;
    }) =>
      wrap(() =>
        requestJson<LlmSettings>('/api/settings/llm', {
          method: 'POST',
          body: JSON.stringify(req),
        }),
      );

    const startGame = (moduleId: string, language = 'zh-Hans', characterName?: string) =>
      wrap(() =>
        requestJson<StartGameResponse>(`/api/modules/${encodeURIComponent(moduleId)}/start`, {
          method: 'POST',
          body: JSON.stringify({ language, character_name: characterName ?? null }),
        }),
      );

    const loadGame = (moduleId: string, useBackup = false) =>
      wrap(() =>
        requestJson<StartGameResponse>('/api/game/load', {
          method: 'POST',
          body: JSON.stringify({ module_id: moduleId, use_backup: useBackup }),
        }),
      );

    const saveGame = () =>
      wrap(async () => {
        await requestJson<{ ok: boolean }>('/api/game/save', { method: 'POST' });
      });

    const fetchSaves = () =>
      wrap(async () => {
        const data = await requestJson<{ saves: SaveInfo[] }>('/api/game/saves');
        return data.saves;
      });

    const fetchGameState = () =>
      wrap(async () => {
        const data = await requestJson<{ game_state: GameState }>('/api/game/state');
        return data.game_state;
      });

    const fetchGatesStatus = () =>
      wrap(async () => {
        const data = await requestJson<GatesStatus>('/api/game/gates');
        return data;
      });

    const fetchCharacterMeta = () =>
      wrap(() => requestJson<CharacterMeta>('/api/characters/meta'));

    const listCharacters = () =>
      wrap(async () => {
        const data = await requestJson<{ characters: CharacterListItem[] }>('/api/characters/');
        return data.characters;
      });

    const createCharacter = (req: CharacterCreateRequest) =>
      wrap(() =>
        requestJson<CharacterCreateResponse>('/api/characters/', {
          method: 'POST',
          body: JSON.stringify(req),
        }),
      );

    return {
      fetchModules,
      startGame,
      loadGame,
      saveGame,
      fetchSaves,
      fetchGameState,
      fetchGatesStatus,
      fetchCharacterMeta,
      listCharacters,
      createCharacter,
      fetchLlmSettings,
      updateLlmSettings,
    };
  }, [setError, setLoading]);
}
