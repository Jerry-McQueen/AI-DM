import { useEffect, useState } from 'react';

import { useGameApi } from '../hooks/useGameApi';
import type { LlmSettings } from '../types/game';

interface SettingsModalProps {
  open: boolean;
  onClose: () => void;
}

/** API 接入设置弹窗：修改 DeepSeek/OpenAI 兼容接口的接入配置。 */
export default function SettingsModal({ open, onClose }: SettingsModalProps): JSX.Element | null {
  const api = useGameApi();

  const [settings, setSettings] = useState<LlmSettings | null>(null);
  const [provider, setProvider] = useState('deepseek');
  const [model, setModel] = useState('deepseek-chat');
  const [baseUrl, setBaseUrl] = useState('https://api.deepseek.com');
  const [apiKey, setApiKey] = useState('');
  const [keyDirty, setKeyDirty] = useState(false);
  const [statusText, setStatusText] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    let alive = true;
    void (async () => {
      try {
        const data = await api.fetchLlmSettings();
        if (!alive) return;
        setSettings(data);
        setProvider(data.provider);
        setModel(data.model);
        setBaseUrl(data.base_url);
        setApiKey(data.api_key_masked);
        setKeyDirty(false);
      } catch {
        // 错误由 useGameApi 写入 store
      }
    })();
    return () => {
      alive = false;
    };
  }, [open, api]);

  if (!open) return null;

  const onSave = async (): Promise<void> => {
    try {
      await api.updateLlmSettings({
        provider,
        model,
        base_url: baseUrl,
        api_key: keyDirty ? apiKey : '', // 空串 = 保持原 key
      });
      setKeyDirty(false);
      setStatusText('已保存，立即生效');
      window.setTimeout(() => setStatusText(null), 3000);
      const refreshed = await api.fetchLlmSettings();
      setSettings(refreshed);
      setApiKey(refreshed.api_key_masked);
    } catch {
      // 错误由 useGameApi 写入 store
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
      <div className="w-full max-w-md rounded-xl border border-bg-tertiary bg-bg-secondary p-5">
        <h2 className="mb-1 text-lg font-bold text-text-primary">⚙️ API 接入设置</h2>
        <p className="mb-4 text-xs text-text-muted">
          修改 LLM 接口地址、模型或密钥。保存后立即生效，无需重启。密钥只会脱敏显示。
        </p>

        <label className="mb-1 block text-xs text-text-muted">服务商</label>
        <input
          className="mb-3 w-full rounded-md border border-bg-tertiary bg-bg-tertiary/40 px-3 py-2 text-sm outline-none focus:border-accent-blue"
          value={provider}
          onChange={(e) => setProvider(e.target.value)}
          placeholder="deepseek"
        />

        <label className="mb-1 block text-xs text-text-muted">接口地址 Base URL</label>
        <input
          className="mb-3 w-full rounded-md border border-bg-tertiary bg-bg-tertiary/40 px-3 py-2 text-sm outline-none focus:border-accent-blue"
          value={baseUrl}
          onChange={(e) => setBaseUrl(e.target.value)}
          placeholder="https://api.deepseek.com"
        />

        <label className="mb-1 block text-xs text-text-muted">模型</label>
        <input
          className="mb-3 w-full rounded-md border border-bg-tertiary bg-bg-tertiary/40 px-3 py-2 text-sm outline-none focus:border-accent-blue"
          value={model}
          onChange={(e) => setModel(e.target.value)}
          placeholder="deepseek-chat"
        />

        <label className="mb-1 block text-xs text-text-muted">
          API Key
          {settings?.has_key && (
            <span className="ml-2 text-accent-green">已配置（{settings.api_key_masked}）</span>
          )}
        </label>
        <input
          type="password"
          className="mb-4 w-full rounded-md border border-bg-tertiary bg-bg-tertiary/40 px-3 py-2 text-sm outline-none focus:border-accent-blue"
          value={apiKey}
          onChange={(e) => {
            setApiKey(e.target.value);
            setKeyDirty(true);
          }}
          placeholder={settings?.has_key ? '留空保持原密钥' : 'sk-...'}
        />

        <div className="flex items-center justify-between">
          <span className="text-xs text-accent-green">{statusText ?? ''}</span>
          <div className="flex gap-2">
            <button
              type="button"
              className="rounded border border-bg-tertiary px-4 py-2 text-sm text-text-secondary hover:text-text-primary"
              onClick={onClose}
            >
              关闭
            </button>
            <button
              type="button"
              className="rounded bg-accent-blue/80 px-4 py-2 text-sm font-medium hover:bg-accent-blue"
              onClick={() => void onSave()}
            >
              保存
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
