import { useCallback, useEffect, useRef } from 'react';

import { useGameStore } from '../store/gameStore';
import type { ChatMessage, WSServerMessage } from '../types/game';

const MAX_RETRIES = 3;

function buildWsUrl(): string {
  const { protocol, host } = window.location;
  const wsProtocol = protocol === 'https:' ? 'wss:' : 'ws:';
  return `${wsProtocol}//${host}/ws/game`;
}

export function useGameSocket() {
  const wsRef = useRef<WebSocket | null>(null);
  const retriesRef = useRef(0);
  const reconnectTimerRef = useRef<number | null>(null);
  const shouldReconnectRef = useRef(true);

  const setConnected = useGameStore((s) => s.setConnected);
  const setLoading = useGameStore((s) => s.setLoading);
  const setError = useGameStore((s) => s.setError);
  const addMessage = useGameStore((s) => s.addMessage);
  const setGameState = useGameStore((s) => s.setGameState);
  const setGatesStatus = useGameStore((s) => s.setGatesStatus);
  const setChapterInfo = useGameStore((s) => s.setChapterInfo);
  const setDiceLog = useGameStore((s) => s.setDiceLog);
  const pushSecretRoll = useGameStore((s) => s.pushSecretRoll);
  const setLevelUpPending = useGameStore((s) => s.setLevelUpPending);

  const clearReconnectTimer = useCallback(() => {
    if (reconnectTimerRef.current !== null) {
      window.clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
  }, []);

  const disconnect = useCallback(() => {
    shouldReconnectRef.current = false;
    clearReconnectTimer();
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    setConnected(false);
  }, [clearReconnectTimer, setConnected]);

  const connect = useCallback(() => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      return;
    }
    shouldReconnectRef.current = true;

    const ws = new WebSocket(buildWsUrl());
    wsRef.current = ws;

    ws.onopen = () => {
      retriesRef.current = 0;
      setConnected(true);
      setError(null);
    };

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data) as WSServerMessage;

        if (msg.type === 'game_response') {
          const dmMessage: ChatMessage = {
            id: `dm-${Date.now()}`,
            type: 'dm',
            content: msg.answer_text,
            answer_code: msg.answer_code,
            narration: msg.narration,
            gate_triggered: msg.gate_triggered,
            hint: msg.hint,
            agentTrace: msg.agent_trace ?? undefined,
            timestamp: Date.now(),
          };
          addMessage(dmMessage);
          setGameState(msg.game_state);
          setGatesStatus(msg.gates_status);
          if (msg.dice_log) {
            setDiceLog(msg.dice_log);
          }
          setLoading(false);
          return;
        }

        if (msg.type === 'secret_roll') {
          // DM 暗骰：只显示提示，结果不可见
          pushSecretRoll({
            id: `secret-${Date.now()}`,
            label: msg.label,
            count: msg.count,
            timestamp: Date.now(),
          });
          setLoading(false);
          return;
        }

        if (msg.type === 'level_up_available') {
          setLevelUpPending(msg.pending);
          setLoading(false);
          return;
        }

        if (msg.type === 'chapter_advance') {
          setChapterInfo(msg.new_chapter_info);
          setGameState(msg.game_state);
          setGatesStatus(msg.gates_status);
          const newName = (msg.new_chapter_info as { name?: unknown })?.name ?? msg.next_chapter;
          addMessage({
            id: `sys-${Date.now()}`,
            type: 'dm',
            content: msg.transition_text,
            chapterAdvance: {
              title: String(newName),
              text: msg.transition_text,
            },
            timestamp: Date.now(),
          });
          setLoading(false);
          return;
        }

        if (msg.type === 'error') {
          setError(msg.message);
          setLoading(false);
          return;
        }

        if (msg.type === 'state_update') {
          setGameState(msg.game_state);
          setGatesStatus(msg.gates_status);
          // 升级选择提交后：刷新待办队列
          const pending = (msg.game_state.player as { level_up_pending?: unknown })
            ?.level_up_pending as { queue?: unknown } | undefined;
          setLevelUpPending(
            pending && (pending.queue as unknown[] | undefined)?.length
              ? (pending as { queue: never[] })
              : null,
          );
          setLoading(false);
        }
      } catch {
        setError('WebSocket message parse failed');
        setLoading(false);
      }
    };

    ws.onerror = () => {
      setError('WebSocket connection error');
      setLoading(false);
    };

    ws.onclose = () => {
      setConnected(false);
      if (shouldReconnectRef.current && retriesRef.current < MAX_RETRIES) {
        const delay = 1000 * (retriesRef.current + 1);
        retriesRef.current += 1;
        reconnectTimerRef.current = window.setTimeout(() => {
          connect();
        }, delay);
      }
    };
  }, [addMessage, setChapterInfo, setConnected, setError, setGameState, setGatesStatus, setLoading]);

  const sendQuestion = useCallback(
    (question: string) => {
      const ws = wsRef.current;
      if (!ws || ws.readyState !== WebSocket.OPEN) {
        setError('WebSocket is not connected');
        return;
      }

      const content = question.trim();
      if (!content) {
        return;
      }

      addMessage({
        id: `player-${Date.now()}`,
        type: 'player',
        content,
        timestamp: Date.now(),
      });

      setLoading(true);
      ws.send(JSON.stringify({ type: 'player_input', content }));
    },
    [addMessage, setError, setLoading],
  );

  const sendAdvanceChapter = useCallback(() => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      setError('WebSocket is not connected');
      return;
    }
    setLoading(true);
    ws.send(JSON.stringify({ type: 'command', content: 'advance_chapter' }));
  }, [setError, setLoading]);

  const sendCommand = useCallback(
    (command: string) => {
      const ws = wsRef.current;
      if (!ws || ws.readyState !== WebSocket.OPEN) {
        setError('WebSocket is not connected');
        return;
      }
      ws.send(JSON.stringify({ type: 'command', content: command }));
    },
    [setError],
  );

  // D&D 5e：装备/卸下/使用物品
  const sendItemAction = useCallback(
    (action: 'equip' | 'unequip' | 'use', item: string, slot?: string) => {
      const ws = wsRef.current;
      if (!ws || ws.readyState !== WebSocket.OPEN) {
        setError('WebSocket is not connected');
        return;
      }
      setLoading(true);
      ws.send(
        JSON.stringify({
          type: 'item_action',
          content: JSON.stringify({ action, item, slot: slot ?? null }),
        }),
      );
    },
    [setError, setLoading],
  );

  // D&D 5e：提交升级向导选择
  const sendLevelUpChoice = useCallback(
    (choice: {
      hit_points?: 'roll' | 'fixed';
      spells?: string[];
      asi?: string | null;
      feat?: string | null;
      replace_spell?: string | null;
    }) => {
      const ws = wsRef.current;
      if (!ws || ws.readyState !== WebSocket.OPEN) {
        setError('WebSocket is not connected');
        return;
      }
      setLoading(true);
      ws.send(JSON.stringify({ type: 'level_up', content: JSON.stringify(choice) }));
    },
    [setError, setLoading],
  );

  useEffect(() => {
    return () => {
      disconnect();
    };
  }, [disconnect]);

  return {
    connect,
    disconnect,
    sendQuestion,
    sendAdvanceChapter,
    sendCommand,
    sendItemAction,
    sendLevelUpChoice,
  };
}
