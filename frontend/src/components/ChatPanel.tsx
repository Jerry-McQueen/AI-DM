import MessageList from './MessageList';
import InputBar from './InputBar';
import type { ChatMessage } from '../types/game';

interface ChatPanelProps {
  messages: ChatMessage[];
  loading: boolean;
  onSend: (text: string) => void;
  suggestions?: string[];
}

export default function ChatPanel({ messages, loading, onSend, suggestions }: ChatPanelProps): JSX.Element {
  return (
    <div className="flex h-full flex-col border-r border-bg-tertiary bg-bg-primary">
      <MessageList messages={messages} />
      <InputBar loading={loading} onSend={onSend} suggestions={suggestions} />
    </div>
  );
}
