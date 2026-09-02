import { useState } from 'react';

import { useGameSocket } from '../hooks/useGameSocket';
import { useGameStore } from '../store/gameStore';
import type { LevelUpPlan, LevelUpStep } from '../types/game';

/** 升级向导：分步收集选择（生命值/法术/ASI/传奇恩惠），一次提交。 */
export function LevelUpWizard() {
  const levelUpPending = useGameStore((s) => s.levelUpPending);
  const { sendLevelUpChoice } = useGameSocket();

  const [hitPoints, setHitPoints] = useState<'roll' | 'fixed'>('fixed');
  const [selectedSpells, setSelectedSpells] = useState<string[]>([]);
  const [asiChoice, setAsiChoice] = useState<string>('');
  const [featChoice, setFeatChoice] = useState<string>('');
  const [submitting, setSubmitting] = useState(false);

  if (!levelUpPending || levelUpPending.queue.length === 0) {
    return null;
  }

  const plan: LevelUpPlan = levelUpPending.queue[0];

  const hpStep = plan.steps.find((s) => s.step === 'hit_points');
  const spellSteps = plan.steps.filter((s) => s.step === 'spells');
  const asiStep = plan.steps.find((s) => s.step === 'asi');
  const featSteps = plan.steps.filter((s) => s.step === 'feat');

  const toggleSpell = (name: string, maxChoice: number) => {
    setSelectedSpells((prev) => {
      if (prev.includes(name)) return prev.filter((n) => n !== name);
      if (prev.length >= maxChoice) return prev;
      return [...prev, name];
    });
  };

  const canSubmit = !submitting;

  const handleSubmit = () => {
    const firstFeat = featSteps.length > 0 ? featSteps[0].candidates?.[0] : null;
    const featValue =
      featSteps.length > 0
        ? featChoice || (typeof firstFeat === 'string' ? firstFeat : null)
        : null;
    setSubmitting(true);
    sendLevelUpChoice({
      hit_points: hitPoints,
      spells: selectedSpells,
      asi: asiStep ? asiChoice || '属性值提升' : null,
      feat: featValue,
    });
    setSelectedSpells([]);
    setSubmitting(false);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
      <div className="max-h-[80vh] w-full max-w-md overflow-y-auto rounded-xl border border-bg-tertiary bg-bg-secondary p-5">
        <h2 className="mb-1 text-lg font-bold text-text-primary">
          🎉 升级到 {plan.target_level} 级！
        </h2>
        <p className="mb-4 text-xs text-text-muted">
          按 2024 XPHB 规则完成以下选择（候选列表已由规则引擎预筛选）。
        </p>

        {/* 生命值 */}
        {hpStep && (
          <div className="mb-4 rounded-lg bg-bg-tertiary/30 p-3">
            <div className="mb-2 text-sm font-semibold text-text-primary">生命值提升</div>
            <label className="mb-1 flex items-center gap-2 text-xs text-text-primary">
              <input
                type="radio"
                checked={hitPoints === 'fixed'}
                onChange={() => setHitPoints('fixed')}
              />
              固定值：+{hpStep.fixed} HP（{hpStep.hit_die} 均值 + 体质修正）
            </label>
            {hpStep.roll_allowed && (
              <label className="flex items-center gap-2 text-xs text-text-primary">
                <input
                  type="radio"
                  checked={hitPoints === 'roll'}
                  onChange={() => setHitPoints('roll')}
                />
                掷骰：{hpStep.hit_die} + 体质修正（有风险！）
              </label>
            )}
          </div>
        )}

        {/* 法术 */}
        {spellSteps.map((step: LevelUpStep, i: number) => (
          <div key={i} className="mb-4 rounded-lg bg-bg-tertiary/30 p-3">
            <div className="mb-1 text-sm font-semibold text-text-primary">
              学习法术 <span className="text-xs font-normal text-text-muted">{step.note}</span>
            </div>
            <div className="max-h-40 space-y-1 overflow-y-auto">
              {(step.candidates ?? []).map((c) => {
                if (typeof c === 'string') return null;
                return (
                  <label
                    key={c.name}
                    className="flex items-center gap-2 rounded px-1 text-xs text-text-primary hover:bg-bg-tertiary"
                  >
                    <input
                      type="checkbox"
                      checked={selectedSpells.includes(c.name)}
                      onChange={() => toggleSpell(c.name, step.max_choice ?? 1)}
                    />
                    {c.level === 0 ? '戏法' : `${c.level}环`} · {c.name}
                    <span className="text-text-muted">{c.school_cn}</span>
                  </label>
                );
              })}
            </div>
            {step.replace_allowed && (
              <div className="mt-1 text-xs text-text-muted">
                （升级时还可替换 1 个旧法术，由 DM 在结算时处理）
              </div>
            )}
          </div>
        ))}

        {/* ASI / 专长 / 传奇恩惠 */}
        {(asiStep || featSteps.length > 0) && (
          <div className="mb-4 rounded-lg bg-bg-tertiary/30 p-3">
            {asiStep && (
              <div className="mb-2">
                <div className="mb-1 text-sm font-semibold text-text-primary">
                  属性值提升（ASI）
                </div>
                <label className="flex items-center gap-2 text-xs text-text-primary">
                  <input
                    type="radio"
                    checked={asiChoice === '' || asiChoice === '属性值提升'}
                    onChange={() => setAsiChoice('属性值提升')}
                  />
                  属性值提升：+2 一项 或 +1 两项（由 DM 分配）
                </label>
              </div>
            )}
            {featSteps.map((step: LevelUpStep, i: number) => (
              <div key={i} className="mb-2">
                <div className="mb-1 text-sm font-semibold text-text-primary">
                  {step.feat_name ?? '专长'}
                </div>
                <select
                  className="w-full rounded bg-bg-tertiary p-1.5 text-xs text-text-primary"
                  value={featChoice}
                  onChange={(e) => setFeatChoice(e.target.value)}
                >
                  {(step.candidates ?? []).map((name) =>
                    typeof name === 'string' ? (
                      <option key={name} value={name}>
                        {name}
                      </option>
                    ) : null,
                  )}
                </select>
              </div>
            ))}
          </div>
        )}

        <div className="flex justify-end gap-2">
          <button
            onClick={handleSubmit}
            disabled={!canSubmit}
            className="rounded-lg bg-accent-green px-4 py-2 text-sm font-semibold text-bg-primary hover:opacity-90 disabled:opacity-50"
          >
            确认升级
          </button>
        </div>
      </div>
    </div>
  );
}
