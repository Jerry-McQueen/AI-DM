import { create } from 'zustand';

import type {
  ChatMessage,
  DiceLogEntry,
  GameState,
  GatesStatus,
  Language,
  LevelUpPlan,
  ModuleInfo,
  SecretRollNotice,
  StartGameResponse,
} from '../types/game';
import { LANGUAGE_STORAGE_KEY } from '../types/game';

interface GameStore {
  connected: boolean;
  loading: boolean;
  error: string | null;

  modules: ModuleInfo[];
  activeModule: ModuleInfo | null;
  language: Language;
  characterName: string | null;

  gameState: GameState | null;
  gatesStatus: GatesStatus | null;
  chapterInfo: Record<string, unknown> | null;

  messages: ChatMessage[];

  // D&D 5e
  diceLog: DiceLogEntry[];
  secretRolls: SecretRollNotice[];
  levelUpPending: { queue: LevelUpPlan[] } | null;

  setModules: (modules: ModuleInfo[]) => void;
  setActiveModule: (module: ModuleInfo | null) => void;
  setLanguage: (language: Language) => void;
  setCharacterName: (name: string | null) => void;
  setGameData: (data: StartGameResponse) => void;
  setGameState: (state: GameState | null) => void;
  setGatesStatus: (status: GatesStatus | null) => void;
  setChapterInfo: (info: Record<string, unknown> | null) => void;
  addMessage: (message: ChatMessage) => void;
  clearMessages: () => void;
  setConnected: (connected: boolean) => void;
  setLoading: (loading: boolean) => void;
  setError: (error: string | null) => void;
  setDiceLog: (entries: DiceLogEntry[]) => void;
  pushSecretRoll: (notice: SecretRollNotice) => void;
  clearSecretRolls: () => void;
  setLevelUpPending: (pending: { queue: LevelUpPlan[] } | null) => void;
  reset: () => void;
}

function readStoredLanguage(): Language {
  try {
    const value = window.localStorage.getItem(LANGUAGE_STORAGE_KEY) as Language | null;
    return value === 'zh-Hant' || value === 'en-US' ? value : 'zh-Hans';
  } catch {
    return 'zh-Hans';
  }
}

const initialState = {
  connected: false,
  loading: false,
  error: null,
  modules: [] as ModuleInfo[],
  activeModule: null as ModuleInfo | null,
  language: 'zh-Hans' as Language,
  characterName: null as string | null,
  gameState: null as GameState | null,
  gatesStatus: null as GatesStatus | null,
  chapterInfo: null as Record<string, unknown> | null,
  messages: [] as ChatMessage[],
  diceLog: [] as DiceLogEntry[],
  secretRolls: [] as SecretRollNotice[],
  levelUpPending: null as { queue: LevelUpPlan[] } | null,
};

export const useGameStore = create<GameStore>((set) => ({
  ...initialState,
  language: readStoredLanguage(),

  setModules: (modules) => set({ modules }),
  setActiveModule: (activeModule) => set({ activeModule }),
  setLanguage: (language) => set({ language }),
  setCharacterName: (characterName) => set({ characterName }),
  setGameData: (data) =>
    set({
      gameState: data.game_state,
      gatesStatus: data.gates_status,
      chapterInfo: data.chapter_info,
      activeModule: data.module_info,
      error: null,
    }),
  setGameState: (gameState) => set({ gameState }),
  setGatesStatus: (gatesStatus) => set({ gatesStatus }),
  setChapterInfo: (chapterInfo) => set({ chapterInfo }),
  addMessage: (message) => set((state) => ({ messages: [...state.messages, message] })),
  clearMessages: () => set({ messages: [] }),
  setConnected: (connected) => set({ connected }),
  setLoading: (loading) => set({ loading }),
  setError: (error) => set({ error }),
  setDiceLog: (diceLog) => set({ diceLog }),
  pushSecretRoll: (notice) =>
    set((state) => ({ secretRolls: [...state.secretRolls, notice] })),
  clearSecretRolls: () => set({ secretRolls: [] }),
  setLevelUpPending: (levelUpPending) => set({ levelUpPending }),
  reset: () => set({ ...initialState }),
}));
