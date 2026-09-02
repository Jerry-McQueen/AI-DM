interface ToolbarProps {
  moduleName: string;
  chapterName: string;
  loading: boolean;
  statusText: string | null;
  onSave: () => void;
  onLoad: () => void;
  onNewGame: () => void;
  onSettings: () => void;
  onBack: () => void;
}

export default function Toolbar({
  moduleName,
  chapterName,
  loading,
  statusText,
  onSave,
  onLoad,
  onNewGame,
  onSettings,
  onBack,
}: ToolbarProps): JSX.Element {
  return (
    <div className="h-14 border-b border-bg-tertiary bg-bg-secondary px-4 flex items-center justify-between">
      <div className="flex items-center gap-4 text-sm">
        <div className="font-semibold">🎲 AI DM</div>
        <div className="text-text-secondary">模块: {moduleName}</div>
        <div className="text-text-secondary">章节: {chapterName}</div>
      </div>

      <div className="flex items-center gap-2">
        {statusText ? <span className="text-xs text-text-secondary mr-2">{statusText}</span> : null}
        <button type="button" className="rounded border border-bg-tertiary px-3 py-1 text-xs" onClick={onSave} disabled={loading}>
          💾 存档
        </button>
        <button type="button" className="rounded border border-bg-tertiary px-3 py-1 text-xs" onClick={onLoad} disabled={loading}>
          📂 读档
        </button>
        <button type="button" className="rounded border border-bg-tertiary px-3 py-1 text-xs" onClick={onNewGame} disabled={loading}>
          🆕 新游戏
        </button>
        <button type="button" className="rounded border border-bg-tertiary px-3 py-1 text-xs" onClick={onSettings}>
          ⚙️ API 设置
        </button>
        <button type="button" className="rounded border border-bg-tertiary px-3 py-1 text-xs" onClick={onBack}>
          🔙 返回
        </button>
      </div>
    </div>
  );
}
