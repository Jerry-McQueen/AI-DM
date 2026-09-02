import { useState } from 'react';

interface InputBarProps {
  loading: boolean;
  onSend: (text: string) => void;
  suggestions?: string[];
}

export default function InputBar({ loading, onSend, suggestions }: InputBarProps): JSX.Element {
  const [text, setText] = useState('');

  const submit = (): void => {
    const value = text.trim();
    if (!value || loading) {
      return;
    }
    onSend(value);
    setText('');
  };

  const applySuggestion = (suggestion: string): void => {
    setText(suggestion);
  };

  return (
    <div className="border-t border-bg-tertiary p-3 bg-bg-secondary/60">
      {suggestions && suggestions.length > 0 ? (
        <div className="mb-2 flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] text-text-muted">下一步?</span>
          {suggestions.map((s) => (
            <button
              key={s}
              type="button"
              disabled={loading}
              onClick={() => applySuggestion(s)}
              className="rounded-full border border-bg-tertiary bg-bg-tertiary/40 px-2.5 py-0.5 text-[11px] text-text-secondary transition hover:border-accent-blue/60 hover:text-text-primary disabled:opacity-50"
            >
              {s}
            </button>
          ))}
        </div>
      ) : null}
      <div className="flex items-end gap-2">
        <textarea
          className="flex-1 min-h-[48px] max-h-44 rounded-md border border-bg-tertiary bg-bg-tertiary/40 px-3 py-2 text-sm outline-none focus:border-accent-blue"
          placeholder="输入你的问题..."
          disabled={loading}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
        />
        <button
          type="button"
          className="rounded-md px-4 py-2 bg-accent-blue/80 hover:bg-accent-blue disabled:opacity-50"
          disabled={loading}
          onClick={submit}
        >
          发送
        </button>
      </div>
      {loading ? (
        <div className="mt-2 flex items-center gap-2 text-sm text-text-secondary">
          <span>思考中...</span>
          <span className="inline-flex gap-1">
            <span className="h-1.5 w-1.5 rounded-full bg-text-secondary animate-bounce" />
            <span className="h-1.5 w-1.5 rounded-full bg-text-secondary animate-bounce [animation-delay:120ms]" />
            <span className="h-1.5 w-1.5 rounded-full bg-text-secondary animate-bounce [animation-delay:240ms]" />
          </span>
        </div>
      ) : null}
    </div>
  );
}
