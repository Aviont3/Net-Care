import React, { useEffect, useState } from 'react';
import {
  activityService,
  presetService,
  type ActivityPreset,
  type ActivityPresetInput,
} from '@/services/activityService';
import type { Child } from '@/types';

const TYPE_STYLE: Record<string, string> = {
  meal: 'bg-orange-50 border-orange-200 text-orange-800 hover:bg-orange-100',
  nap: 'bg-indigo-50 border-indigo-200 text-indigo-800 hover:bg-indigo-100',
  diaper: 'bg-pink-50 border-pink-200 text-pink-800 hover:bg-pink-100',
  play: 'bg-green-50 border-green-200 text-green-800 hover:bg-green-100',
  learning: 'bg-blue-50 border-blue-200 text-blue-800 hover:bg-blue-100',
  outdoor: 'bg-teal-50 border-teal-200 text-teal-800 hover:bg-teal-100',
};
const TYPES = Object.keys(TYPE_STYLE);

interface Props {
  children: Child[];
  selectedChildId: string;
  onSelectChild: (id: string) => void;
  onLogged: () => void;
  isAdmin: boolean;
}

const EMPTY_PRESET: ActivityPresetInput = { label: '', activity_type: 'diaper', activity_name: '', description: '' };

/**
 * One-tap quick-log (issue #35): pick a child, then tap a preset to log it
 * with the current time. Admins can add or hide the center's presets.
 */
export const QuickLogBar: React.FC<Props> = ({ children, selectedChildId, onSelectChild, onLogged, isAdmin }) => {
  const [presets, setPresets] = useState<ActivityPreset[]>([]);
  const [hidden, setHidden] = useState<ActivityPreset[]>([]);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [toast, setToast] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null);
  const [managing, setManaging] = useState(false);
  const [draft, setDraft] = useState<ActivityPresetInput>(EMPTY_PRESET);

  const load = async () => {
    try {
      const all = await presetService.list(isAdmin);
      setPresets(all.filter(p => p.is_active));
      setHidden(all.filter(p => !p.is_active));
    } catch {
      setToast({ kind: 'err', text: 'Could not load quick-log buttons.' });
    }
  };

  useEffect(() => { load(); }, [isAdmin]);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 2500);
    return () => clearTimeout(t);
  }, [toast]);

  const child = children.find(c => c.id === selectedChildId);

  const log = async (p: ActivityPreset) => {
    if (!child) return;
    setBusyId(p.id);
    try {
      await activityService.createActivity({
        child_id: child.id,
        activity_type: p.activity_type,
        activity_name: p.activity_name,
        description: p.description || undefined,
        duration_minutes: p.duration_minutes ?? undefined,
      });
      setToast({ kind: 'ok', text: `Logged ${p.label} for ${child.first_name}` });
      onLogged();
    } catch {
      setToast({ kind: 'err', text: `Could not log ${p.label}. Try again.` });
    } finally {
      setBusyId(null);
    }
  };

  const addPreset = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!draft.label.trim()) return;
    await presetService.create({
      ...draft,
      activity_name: draft.activity_name.trim() || draft.label.trim(),
      description: draft.description || undefined,
      sort_order: presets.length,
    });
    setDraft(EMPTY_PRESET);
    load();
  };

  return (
    <section className="bg-white rounded-xl shadow-sm border border-gray-100 p-6 mb-6" aria-label="Quick log">
      <div className="flex items-center justify-between mb-3">
        <h2 className="text-lg font-semibold text-gray-900">Quick Log</h2>
        {isAdmin && (
          <button type="button" onClick={() => setManaging(m => !m)} className="text-sm text-primary-600 hover:underline">
            {managing ? 'Done' : 'Manage buttons'}
          </button>
        )}
      </div>

      {/* Step 1: child */}
      <p className="text-xs font-medium uppercase tracking-wide text-gray-500 mb-2">1. Child</p>
      <div className="flex gap-2 overflow-x-auto pb-2 mb-4">
        {children.map(c => (
          <button key={c.id} type="button" onClick={() => onSelectChild(c.id)} aria-pressed={c.id === selectedChildId}
            className={`shrink-0 px-4 py-2.5 rounded-full border text-sm font-medium transition-colors ${
              c.id === selectedChildId
                ? 'bg-primary-600 border-primary-600 text-white'
                : 'bg-white border-gray-300 text-gray-700 hover:bg-gray-50'
            }`}>
            {c.first_name} {c.last_name.charAt(0)}.
          </button>
        ))}
        {children.length === 0 && <span className="text-sm text-gray-500">No active children.</span>}
      </div>

      {/* Step 2: preset */}
      <p className="text-xs font-medium uppercase tracking-wide text-gray-500 mb-2">2. Tap to log</p>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-6">
        {presets.map(p => (
          <div key={p.id} className="relative">
            <button type="button" onClick={() => log(p)} disabled={!child || busyId !== null}
              className={`w-full min-h-[56px] px-3 py-3 rounded-lg border text-sm font-medium transition-colors disabled:opacity-40 disabled:cursor-not-allowed ${TYPE_STYLE[p.activity_type] ?? TYPE_STYLE.play}`}>
              {busyId === p.id ? 'Logging…' : p.label}
            </button>
            {managing && (
              <button type="button" aria-label={`Hide ${p.label}`}
                onClick={async () => { await presetService.hide(p.id); load(); }}
                className="absolute -top-2 -right-2 w-6 h-6 rounded-full bg-gray-700 text-white text-xs leading-6">×</button>
            )}
          </div>
        ))}
      </div>
      {!child && <p className="mt-2 text-sm text-gray-500">Select a child first.</p>}

      {toast && (
        <div role="status" className={`mt-3 p-2.5 rounded-lg text-sm ${toast.kind === 'ok' ? 'bg-green-50 text-green-700' : 'bg-red-50 text-red-700'}`}>
          {toast.text}
        </div>
      )}

      {managing && (
        <div className="mt-5 pt-5 border-t border-gray-100">
          <form onSubmit={addPreset} className="grid grid-cols-1 gap-2 sm:grid-cols-4">
            <input aria-label="Button label" placeholder="Button label, e.g. Sunscreen" value={draft.label}
              onChange={e => setDraft(d => ({ ...d, label: e.target.value }))}
              className="border border-gray-300 rounded-lg px-3 py-2 text-sm" />
            <select aria-label="Activity type" value={draft.activity_type}
              onChange={e => setDraft(d => ({ ...d, activity_type: e.target.value }))}
              className="border border-gray-300 rounded-lg px-3 py-2 text-sm">
              {TYPES.map(t => <option key={t} value={t}>{t}</option>)}
            </select>
            <input aria-label="Details" placeholder="Details (optional)" value={draft.description ?? ''}
              onChange={e => setDraft(d => ({ ...d, description: e.target.value }))}
              className="border border-gray-300 rounded-lg px-3 py-2 text-sm" />
            <button type="submit" disabled={!draft.label.trim()}
              className="px-4 py-2 rounded-lg bg-primary-600 text-white text-sm font-medium disabled:opacity-50">Add button</button>
          </form>
          {hidden.length > 0 && (
            <div className="mt-4 text-sm text-gray-600">
              Hidden:{' '}
              {hidden.map(p => (
                <button key={p.id} type="button" onClick={async () => { await presetService.update(p.id, { is_active: true }); load(); }}
                  className="mr-2 underline hover:text-gray-900">{p.label} (restore)</button>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  );
};
