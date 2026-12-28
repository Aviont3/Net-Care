import React, { useRef, useState } from 'react';
import type { SignatureInput, Strokes } from '@/services/pickupService';

// Signatures are kept as pen strokes in a 3:1 box and drawn as SVG.
const W = 300;
const H = 100;

const path = (s: Strokes[number]) => s.map(([x, y], i) => `${i ? 'L' : 'M'}${x * W} ${y * H}`).join(' ');

const Ink: React.FC<{ strokes: Strokes }> = ({ strokes }) => (
  <>
    {strokes.map((s, i) => (
      <path key={i} d={path(s)} fill="none" stroke="currentColor" strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round" />
    ))}
  </>
);

/** A saved signature: the drawing, or the typed name in italics. */
export const SignatureView: React.FC<{ strokes: Strokes | null; name: string | null }> = ({ strokes, name }) =>
  strokes ? (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-16 w-48 text-gray-900" role="img" aria-label={`Signature of ${name}`}><Ink strokes={strokes} /></svg>
  ) : (
    <p className="font-serif text-xl italic text-gray-900">{name}</p>
  );

/** Sign with a finger or mouse, or type a name. Reports null until there is something to send. */
export const SignaturePad: React.FC<{ name: string; onChange: (s: SignatureInput | null) => void }> = ({ name, onChange }) => {
  const box = useRef<SVGSVGElement>(null);
  const drawing = useRef(false);
  const latest = useRef<Strokes>([]); // state can lag behind fast pointer events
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
    const p = point(e);
    ink([...latest.current, [p]]);
  };
  const move = (e: React.PointerEvent) => {
    if (!drawing.current) return;
    const p = point(e);
    const s = latest.current;
    ink([...s.slice(0, -1), [...s[s.length - 1], p]]);
  };
  const end = () => {
    if (!drawing.current) return;
    drawing.current = false;
    onChange({ strokes: latest.current });
  };
  const clear = () => { ink([]); setTyped(''); onChange(null); };

  return (
    <div>
      <div className="flex items-baseline justify-between">
        <span className="text-sm font-medium text-gray-700">Your signature</span>
        <button type="button" onClick={() => { clear(); setTyping(t => !t); }} className="py-1 text-sm text-primary-700 underline">
          {typing ? 'Draw it instead' : 'Type it instead'}
        </button>
      </div>
      {typing ? (
        <input aria-label="Type your full name to sign" placeholder={name} value={typed} autoComplete="off"
          onChange={e => { setTyped(e.target.value); onChange(e.target.value.trim() ? { typed_name: e.target.value.trim() } : null); }}
          className="mt-1 w-full rounded-lg border border-gray-300 px-3 py-3 font-serif text-xl italic" />
      ) : (
        <div className="relative mt-1">
          <svg ref={box} viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Signature box. Draw with your finger."
            onPointerDown={start} onPointerMove={move} onPointerUp={end} onPointerCancel={end}
            className="aspect-[3/1] w-full touch-none rounded-lg border border-gray-300 bg-white text-gray-900">
            <line x1="16" x2={W - 16} y1="78" y2="78" stroke="#d1d5db" />
            <Ink strokes={strokes} />
          </svg>
          {strokes.length === 0
            ? <p className="pointer-events-none absolute inset-x-0 top-1/3 text-center text-sm text-gray-500">Sign here with your finger</p>
            : <button type="button" onClick={clear} className="absolute right-1 top-1 rounded bg-white/90 px-2 py-1 text-sm text-gray-600">Clear</button>}
        </div>
      )}
    </div>
  );
};
