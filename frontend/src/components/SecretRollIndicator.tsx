import { useEffect } from 'react';

import { useGameStore } from '../store/gameStore';

/** DM 暗骰提示：收到 secret_roll 消息后短暂显示，结果不可见。 */
export function SecretRollIndicator() {
  const secretRolls = useGameStore((s) => s.secretRolls);
  const clearSecretRolls = useGameStore((s) => s.clearSecretRolls);

  useEffect(() => {
    if (secretRolls.length === 0) return;
    const timer = window.setTimeout(() => {
      clearSecretRolls();
    }, 4000);
    return () => window.clearTimeout(timer);
  }, [secretRolls, clearSecretRolls]);

  if (secretRolls.length === 0) return null;
  const latest = secretRolls[secretRolls.length - 1];

  return (
    <div className="pointer-events-none fixed right-4 top-16 z-50 animate-pulse rounded-lg border border-accent-purple/40 bg-bg-secondary px-3 py-2 text-xs text-accent-purple shadow-lg">
      🎲 {latest.label}（结果对玩家隐藏）
    </div>
  );
}
