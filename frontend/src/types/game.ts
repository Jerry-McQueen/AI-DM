export interface ModuleInfo {
  id: string;
  name: string;
  description: string;
  game_mode: 'rpg' | 'lateral_thinking';
  author: string;
  version: string;
}

export interface QALogEntry {
  question: string;
  answer: string;
  answer_code: 'YES' | 'NO' | 'BLOCK';
  day: string;
  rule: string | null;
}

export interface GameState {
  player: Record<string, unknown>;
  inventory: Record<string, unknown>;
  world: Record<string, unknown>;
  relationships: Record<string, unknown>;
  progress: {
    current_chapter: string;
    turn_count: number;
    gates_unlocked: Record<string, Record<string, boolean>>;
    qa_log: QALogEntry[];
    [key: string]: unknown;
  };
}

export interface GateInfo {
  id: string;
  semantic_target: string;
  required: boolean;
  unlocked: boolean;
}

export interface GatesStatus {
  chapter_id: string;
  gates: GateInfo[];
  total_required: number;
  unlocked_required: number;
  all_required_cleared: boolean;
}

export interface SaveInfo {
  module_id: string;
  save_path: string;
  has_backup: boolean;
  last_modified: string;
}

export type Language = 'zh-Hans' | 'zh-Hant' | 'en-US';

export const LANGUAGE_OPTIONS: { value: Language; label: string }[] = [
  { value: 'zh-Hans', label: '简体中文' },
  { value: 'zh-Hant', label: '繁體中文' },
  { value: 'en-US', label: 'English' },
];

export const LANGUAGE_STORAGE_KEY = 'ai-dm-language';

export interface AgentTraceEntry {
  agent: string;
  status: 'ok' | 'error' | 'skipped';
  input_excerpt?: string;
  output?: string;
  llm_calls?: number;
  llm_ms?: number;
  total_ms?: number;
  error?: string;
}

export interface ChatMessage {
  id: string;
  type: 'player' | 'dm';
  content: string;
  answer_code?: 'YES' | 'NO' | 'BLOCK' | string;
  narration?: string;
  gate_triggered?: string | null;
  hint?: string | null;
  agentTrace?: AgentTraceEntry[];
  chapterAdvance?: { title: string; text: string };
  timestamp: number;
}

export interface WSGameResponse {
  type: 'game_response';
  answer_code: 'YES' | 'NO' | 'BLOCK' | string;
  answer_text: string;
  narration: string;
  matched_rule_id: string | null;
  gate_triggered: string | null;
  hint: string | null;
  game_state: GameState;
  gates_status: GatesStatus;
  chapter_clearable?: boolean;
  agent_trace?: AgentTraceEntry[];
  dice_log?: DiceLogEntry[];
}

export interface WSChapterAdvance {
  type: 'chapter_advance';
  next_chapter: string;
  transition_text: string;
  new_chapter_info: Record<string, unknown>;
  game_state: GameState;
  gates_status: GatesStatus;
}

export interface WSError {
  type: 'error';
  message: string;
}

export interface WSStateUpdate {
  type: 'state_update';
  game_state: GameState;
  gates_status: GatesStatus;
  item_action?: { ok: boolean; reason?: string; slot?: string };
  level_up?: Record<string, unknown>;
}

// --- D&D 5e：骰值 / 暗骰 / 升级 ---
export interface RollResultData {
  expr: string;
  rolls: number[];
  modifier: number;
  total: number;
  advantage?: 'adv' | 'dis' | null;
  dropped?: number[] | null;
}

export interface DiceLogEntry {
  id: number;
  turn: number;
  actor: string;
  label: string;
  expr: string;
  visibility: 'public' | 'secret';
  result: RollResultData | null; // secret 时玩家视图为 null
  reason?: string;
}

export interface WSSecretRoll {
  type: 'secret_roll';
  label: string;
  count: number;
}

export interface SpellCandidate {
  name: string;
  level: number;
  school_cn?: string;
  summary?: string;
}

export interface LevelUpStep {
  step: 'hit_points' | 'spells' | 'asi' | 'feat';
  roll_allowed?: boolean;
  fixed?: number;
  hit_die?: string;
  gained?: number;
  /** 法术步骤为对象候选；专长/传奇恩惠步骤为字符串候选 */
  candidates?: (SpellCandidate | string)[];
  max_choice?: number;
  replace_allowed?: boolean;
  note?: string;
  feat_name?: string;
}

export interface LevelUpPlan {
  target_level: number;
  steps: LevelUpStep[];
}

export interface WSLevelUpAvailable {
  type: 'level_up_available';
  pending: { queue: LevelUpPlan[] };
}

export interface SecretRollNotice {
  id: string;
  label: string;
  count: number;
  timestamp: number;
}

// --- 设置：LLM API 接入 ---
export interface LlmSettings {
  provider: string;
  model: string;
  base_url: string;
  api_key_masked: string;
  has_key: boolean;
}

export type WSServerMessage =
  | WSGameResponse
  | WSChapterAdvance
  | WSError
  | WSStateUpdate
  | WSSecretRoll
  | WSLevelUpAvailable;

export interface StartGameResponse {
  game_state: GameState;
  chapter_info: Record<string, unknown>;
  gates_status: GatesStatus;
  module_info: ModuleInfo;
}

// --- 角色创建（DnD 5e）---
export interface CharacterMeta {
  races: string[];
  classes: string[];
  backgrounds: string[];
}

export interface CharacterListItem {
  player_name: string;
  race: string;
  class_name: string;
  level: number;
}

export interface CharacterCreateRequest {
  player_name: string;
  race: string;
  class_name: string;
  background: string;
  level?: number;
  method?: 'roll' | 'point_buy' | 'custom';
  custom_scores?: number[] | null;
}

export interface CharacterCreateResponse {
  ok: boolean;
  message: string;
  character: Record<string, unknown>;
}
