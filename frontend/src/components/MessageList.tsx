import { useEffect, useRef } from 'react';

import AgentTrace from './AgentTrace';
import type { ChatMessage } from '../types/game';

interface MessageListProps {
  messages: ChatMessage[];
}

function answerClass(code?: string): string {
  if (code === 'YES') return 'answer-yes';
  if (code === 'NO') return 'answer-no';
  if (code === 'BLOCK') return 'answer-block';
  return 'text-text-secondary';
}

export default function MessageList({ messages }: MessageListProps): JSX.Element {
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages]);

  return (
    <div className="flex-1 overflow-y-auto p-4 space-y-4">
      {messages.map((msg) => {
        const isPlayer = msg.type === 'player';
        return (
          <div key={msg.id} className={`flex ${isPlayer ? 'justify-end' : 'justify-start'}`}>
            <div
              className={`max-w-[78%] rounded-lg border px-4 py-3 shadow-md ${
                isPlayer
                  ? 'bg-accent-blue/15 border-accent-blue/40 text-text-primary'
                  : 'bg-bg-secondary border-bg-tertiary text-text-primary'
              }`}
            >
              {!isPlayer && msg.answer_code ? (
                <div className={`text-xs font-semibold tracking-wide mb-1 ${answerClass(msg.answer_code)}`}>
                  {msg.answer_code}
                </div>
              ) : null}

              <div className="whitespace-pre-wrap leading-relaxed">{msg.content}</div>

              {!isPlayer && msg.narration ? (
                <div className="mt-2 text-sm italic text-text-secondary whitespace-pre-wrap">{msg.narration}</div>
              ) : null}

              {!isPlayer && msg.gate_triggered ? (
                <div className="mt-2 rounded border border-accent-purple/40 bg-accent-purple/10 px-2 py-1 text-xs text-accent-purple">
                  Gate Triggered: {msg.gate_triggered}
                </div>
              ) : null}

              {!isPlayer && msg.hint ? (
                <div className="mt-2 rounded border border-accent-amber/40 bg-accent-amber/10 px-2 py-1 text-xs text-accent-amber whitespace-pre-wrap">
                  {msg.hint}
                </div>
              ) : null}

              {!isPlayer ? <AgentTrace trace={msg.agentTrace} /> : null}
            </div>
          </div>
        );
      })}
      {messages.some((m) => m.chapterAdvance) ? (
        <div className="py-1">
          {messages
            .filter((m) => m.chapterAdvance)
            .map((m) => (
              <div
                key={`adv-${m.id}`}
                className="mx-auto max-w-md rounded-xl border border-accent-purple/50 bg-accent-purple/10 px-4 py-3 text-center shadow-lg shadow-accent-purple/10"
              >
                <div className="text-xs font-bold tracking-wide text-accent-purple">📖 章节推进</div>
                <div className="mt-1 text-lg font-semibold text-text-primary">{m.chapterAdvance?.title}</div>
                <div className="mt-1 text-sm text-text-secondary whitespace-pre-wrap">{m.chapterAdvance?.text}</div>
              </div>
            ))}
        </div>
      ) : null}
      <div ref={endRef} />
    </div>
  );
}
