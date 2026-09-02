import type { SaveInfo } from '../types/game';

interface SaveManagerProps {
  open: boolean;
  saves: SaveInfo[];
  moduleId: string;
  loading: boolean;
  onClose: () => void;
  onLoad: (save: SaveInfo) => void;
  onLoadBackup?: (save: SaveInfo) => void;
}

export default function SaveManager({
  open,
  saves,
  moduleId,
  loading,
  onClose,
  onLoad,
  onLoadBackup,
}: SaveManagerProps): JSX.Element | null {
  if (!open) {
    return null;
  }

  const current = saves.filter((s) => s.module_id === moduleId);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
      <div className="w-full max-w-lg rounded-lg border border-bg-tertiary bg-bg-secondary p-4">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-lg font-semibold">存档管理</h3>
          <button type="button" className="text-text-secondary hover:text-text-primary" onClick={onClose}>
            关闭
          </button>
        </div>

        {current.length === 0 ? (
          <div className="text-sm text-text-secondary">当前模块暂无存档。</div>
        ) : (
          <div className="space-y-2">
            {current.map((save) => (
              <div key={save.save_path} className="rounded border border-bg-tertiary p-3 text-sm">
                <div className="text-text-secondary">{save.last_modified || 'unknown time'}</div>
                <div className="mt-2 flex gap-2">
                  <button
                    type="button"
                    className="rounded bg-accent-blue/80 px-3 py-1 text-xs hover:bg-accent-blue disabled:opacity-50"
                    disabled={loading}
                    onClick={() => onLoad(save)}
                  >
                    加载存档
                  </button>
                  {save.has_backup ? (
                    <button
                      type="button"
                      className="rounded bg-accent-amber/80 px-3 py-1 text-xs hover:bg-accent-amber disabled:opacity-50"
                      disabled={loading}
                      onClick={() => onLoadBackup?.(save)}
                    >
                      加载备份
                    </button>
                  ) : null}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
