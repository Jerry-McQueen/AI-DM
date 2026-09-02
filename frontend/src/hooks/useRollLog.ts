import { useCallback, useState } from 'react';

import type { DiceLogEntry } from '../types/game';

/** DM 视图：拉取全量骰值记录（含暗骰真值，区别于 WS 下发的脱敏版本）。 */
export function useRollLog() {
  const [rolls, setRolls] = useState<DiceLogEntry[]>([]);
  const [loading, setLoading] = useState(false);

  const fetchRollLog = useCallback(async (): Promise<DiceLogEntry[]> => {
    setLoading(true);
    try {
      const resp = await fetch('/api/game/roll_log');
      if (!resp.ok) {
        throw new Error(`roll_log failed: ${resp.status}`);
      }
      const data = (await resp.json()) as { rolls: DiceLogEntry[] };
      setRolls(data.rolls ?? []);
      return data.rolls ?? [];
    } finally {
      setLoading(false);
    }
  }, []);

  return { rolls, loading, fetchRollLog };
}
