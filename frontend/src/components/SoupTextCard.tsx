interface SoupTextCardProps {
  chapterName: string;
  soupText: string;
}

export default function SoupTextCard({ chapterName, soupText }: SoupTextCardProps): JSX.Element {
  return (
    <div className="rounded-lg border border-bg-tertiary bg-bg-secondary p-3">
      <div className="mb-2 text-sm font-semibold">🍲 汤面 · {chapterName || 'Unknown'}</div>
      <div className="max-h-72 overflow-y-auto whitespace-pre-wrap text-sm leading-relaxed text-text-secondary">
        {soupText || '暂无汤面文本'}
      </div>
    </div>
  );
}
