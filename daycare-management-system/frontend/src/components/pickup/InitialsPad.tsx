import React, { useRef, useState } from 'react';
import type { Strokes } from '@/services/pickupService';

const W = 300;
const H = 100;
const path = (s: Strokes[number]) => s.map(([x, y], i) => `${i ? 'L' : 'M'}${x * W} ${y * H}`).join(' ');

export type InitialsValue = { method: 'drawn'; strokes: Strokes } | { method: 'typed'; text: string };

/** Pickup initials: draw by default, or type 1 to 6 letters. Never prefilled. */
export const InitialsPad: React.FC<{ onChange: (value: InitialsValue | null) => void }> = ({ onChange }) => {
  const box = useRef<SVGSVGElement>(null);
  const drawing = useRef(false);
  const latest = useRef<Strokes>([]);
  const [strokes, setStrokes] = useState<Strokes>([]);
  const [typing, setTyping] = useState(false);
  const [typed, setTyped] = useState('');

  const ink = (s: Strokes) => { latest.current = s; setStrokes(s); };
  const point = (e: React.PointerEvent): [number, number] => {
    const r = box.current!.getBoundingClientRect();
    const clamp = (n: number) => Math.round(Math.min(1, Math.max(0, n)) * 1000) / 1000;
    return [clamp((e.clientX - r.left) / r.width), clamp((e.clientY - r.top) / r.height)];
  };
  const start = (e: React.PointerEvent) => {
    e.preventDefault();
    box.current!.setPointerCapture(e.pointerId);
    drawing.current = true;
    ink([...latest.current, [point(e)]]);
  };
  const move = (e: React.PointerEvent) => {
    if (!drawing.current) return;
    const s = latest.current;
    ink([...s.slice(0, -1), [...s[s.length - 1], point(e)]]);
  };
  const end = () => {
    if (!drawing.current) return;
    drawing.current = false;
    const drawn = latest.current;
    const usable = drawn.some(s => s.length >= 2);
    onChange(usable ? { method: 'drawn', strokes: drawn } : null);
  };
  const clear = () => { ink([]); setTyped(''); onChange(null); };

  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-sm font-medium text-ink">Your initials</span>
        <button type="button" onClick={() => { clear(); setTyping(t => !t); }} className="py-1 text-sm font-bold text-action underline">
          {typing ? 'Draw your initials instead' : 'Type your initials instead'}
        </button>
      </div>
      {typing ? (
        <input aria-label="Type your initials" value={typed} autoComplete="off" maxLength={12}
          onChange={e => {
            setTyped(e.target.value);
            const text = e.target.value.trim();
            onChange(text ? { method: 'typed', text } : null);
          }}
          className="ui-input mt-1" />
      ) : (
        <div className="relative mt-1">
          <svg ref={box} viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Initials box. Draw with your finger."
            onPointerDown={start} onPointerMove={move} onPointerUp={end} onPointerCancel={end}
            className="aspect-[3/1] w-full touch-none rounded-control border-2 border-line bg-white text-ink">
            {strokes.map((s, i) => (
              <path key={i} d={path(s)} fill="none" stroke="currentColor" strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round" />
            ))}
          </svg>
          {strokes.length === 0
            ? <p className="pointer-events-none absolute inset-x-0 top-1/3 text-center text-sm text-muted">Draw your initials</p>
            : <button type="button" onClick={clear} className="absolute right-1 top-1 rounded bg-white/90 px-2 py-1 text-sm text-muted">Clear</button>}
        </div>
      )}
    </div>
  );
};
