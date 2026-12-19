import { useMemo, type CSSProperties } from 'react'
import type { JarvisState } from '../hooks/useJarvisSocket'

const STATE_META: Record<JarvisState, { label: string; code: string; color: string; ring: string; orbClass: string }> = {
  idle: { label: 'STANDBY', code: 'SYS // 00', color: '#f59e0b', ring: 'rgba(245,158,11,0.42)', orbClass: 'orb-idle' },
  listening: { label: 'LISTENING', code: 'MIC // 01', color: '#fb923c', ring: 'rgba(251,146,60,0.55)', orbClass: 'orb-vibrate' },
  thinking: { label: 'PROCESSING', code: 'CPU // 02', color: '#38bdf8', ring: 'rgba(56,189,248,0.5)', orbClass: 'orb-think' },
  speaking: { label: 'SPEAKING', code: 'OUT // 03', color: '#22d3ee', ring: 'rgba(34,211,238,0.55)', orbClass: 'orb-speak' },
}

export function ArcReactorHUD({ state, power }: { state: JarvisState; power?: number }) {
  const meta = STATE_META[state]
  const vars = useMemo(() => ({ '--arc': meta.color, '--ring': meta.ring } as CSSProperties), [meta])

  const ticks = useMemo(() => Array.from({ length: 72 }, (_, i) => {
    const angle = (i * 5 * Math.PI) / 180
    const major = i % 6 === 0
    const r1 = major ? 166 : 173
    const r2 = 184
    return {
      x1: 200 + Math.cos(angle) * r1,
      y1: 200 + Math.sin(angle) * r1,
      x2: 200 + Math.cos(angle) * r2,
      y2: 200 + Math.sin(angle) * r2,
      major,
    }
  }), [])

  const hex = useMemo(() => Array.from({ length: 6 }, (_, i) => {
    const angle = Math.PI / 6 + (i * Math.PI) / 3
    return `${200 + Math.cos(angle) * 98},${200 + Math.sin(angle) * 98}`
  }).join(' '), [])

  // Golden-angle distribution gives a dense, organic particle field.
  const particleFields = useMemo(() => [0, 1, 2].map(field =>
    Array.from({ length: 64 }, (_, i) => {
      const n = field * 64 + i
      const angle = (n * 137.508 * Math.PI) / 180
      const radius = 86 + (n % 11) * 10
      return {
        x: 200 + Math.cos(angle) * radius,
        y: 200 + Math.sin(angle) * radius,
        r: n % 9 === 0 ? 1.8 : 0.9,
        delay: (n % 17) * 0.17,
      }
    }),
  ), [])

  const active = state !== 'idle'

  return (
    <div className="relative flex select-none flex-col items-center" style={vars}>
      <div className="relative h-[310px] w-[310px] sm:h-[360px] sm:w-[360px]">
        <svg viewBox="0 0 400 400" className="absolute inset-0 h-full w-full overflow-visible">
          <defs>
            <radialGradient id="coreGrad" cx="38%" cy="30%" r="72%">
              <stop offset="0%" stopColor="#ffffff" stopOpacity="0.98" />
              <stop offset="22%" stopColor={meta.color} />
              <stop offset="62%" stopColor="#0e7490" stopOpacity="0.72" />
              <stop offset="100%" stopColor="#04141c" />
            </radialGradient>
            <radialGradient id="orbGrad" cx="35%" cy="28%" r="70%">
              <stop offset="0%" stopColor="#ffffff" stopOpacity="1" />
              <stop offset="18%" stopColor={meta.color} />
              <stop offset="55%" stopColor={meta.color} stopOpacity="0.75" />
              <stop offset="100%" stopColor="#02080d" stopOpacity="0.9" />
            </radialGradient>
            <radialGradient id="sphereGrad" cx="50%" cy="45%" r="55%">
              <stop offset="60%" stopColor={meta.color} stopOpacity="0" />
              <stop offset="88%" stopColor={meta.color} stopOpacity="0.05" />
              <stop offset="100%" stopColor={meta.color} stopOpacity="0.13" />
            </radialGradient>
            <filter id="reactorGlow" x="-60%" y="-60%" width="220%" height="220%">
              <feGaussianBlur stdDeviation="7" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {/* Semi-transparent outer sphere with measurement frame. */}
          <circle cx="200" cy="200" r="188" fill="url(#sphereGrad)" stroke={meta.color} strokeOpacity="0.2" strokeWidth="1" />
          <ellipse cx="200" cy="200" rx="70" ry="188" fill="none" stroke={meta.color} strokeOpacity="0.08" />
          <ellipse cx="200" cy="200" rx="132" ry="188" fill="none" stroke={meta.color} strokeOpacity="0.05" />
          <rect x="7" y="7" width="386" height="386" rx="4" fill="none" stroke={meta.color} strokeOpacity="0.14" />
          <path d="M7 36 V7 H36 M364 7 H393 V36 M393 364 V393 H364 M36 393 H7 V364" fill="none" stroke={meta.color} strokeOpacity="0.5" strokeWidth="1.5" />
          <text x="16" y="22" fontSize="7" fill={meta.color} fillOpacity="0.55" fontFamily="monospace" letterSpacing="2">AI-CORE // 01</text>
          <text x="384" y="22" textAnchor="end" fontSize="7" fill={meta.color} fillOpacity="0.55" fontFamily="monospace" letterSpacing="2">NRG 98.2</text>
          <text x="16" y="388" fontSize="7" fill={meta.color} fillOpacity="0.4" fontFamily="monospace" letterSpacing="2">PARTICLE LINK ACTIVE</text>

          {ticks.map((t, i) => (
            <line
              key={i}
              x1={t.x1} y1={t.y1} x2={t.x2} y2={t.y2}
              stroke={t.major ? 'rgba(103,232,249,0.55)' : 'rgba(103,232,249,0.18)'}
              strokeWidth={t.major ? 2 : 1}
            />
          ))}

          <circle cx="200" cy="200" r="158" fill="none" stroke="rgba(34,211,238,0.10)" strokeWidth="1" />
          <circle
            className={active ? 'arc-spin' : ''}
            cx="200" cy="200" r="158" fill="none"
            stroke={meta.color} strokeOpacity={active ? 0.75 : 0.3}
            strokeWidth="3" strokeLinecap="round"
            strokeDasharray="108 30 46 30 18 82"
          />
          <circle
            className="arc-spin-reverse"
            cx="200" cy="200" r="139" fill="none"
            stroke="rgba(103,232,249,0.35)" strokeWidth="1.5" strokeLinecap="round"
            strokeDasharray="66 26 12 26"
          />
          <circle cx="200" cy="200" r="120" fill="none" stroke="rgba(34,211,238,0.14)" strokeWidth="6" strokeDasharray="2 9" />
          <polygon points={hex} fill="none" stroke="rgba(103,232,249,0.22)" strokeWidth="1" />

          {/* Amber/gold data particles flowing around the core. */}
          {particleFields.map((field, fieldIndex) => (
            <g key={fieldIndex} className={['arc-spin', 'arc-spin-reverse', 'arc-orbit'][fieldIndex]}>
              {field.map((p, i) => (
                <circle
                  key={i}
                  cx={p.x} cy={p.y} r={p.r}
                  fill={meta.color}
                  opacity={i % 7 === 0 ? 0.9 : 0.45}
                  className="particle-twinkle"
                  style={{ animationDelay: `${p.delay}s`, animationDuration: `${1.4 + (i % 5) * 0.35}s` }}
                />
              ))}
            </g>
          ))}

          <g className={active ? 'arc-orbit' : 'arc-spin'}>
            <circle cx="200" cy="42" r="4.5" fill={meta.color} filter="url(#reactorGlow)" />
          </g>

          <circle
            cx="200" cy="200" r="72"
            fill="url(#coreGrad)"
            filter="url(#reactorGlow)"
            style={{ opacity: active ? 1 : 0.85, transition: 'opacity 0.4s' }}
          />
          <circle cx="200" cy="200" r="72" fill="none" stroke="rgba(255,255,255,0.24)" strokeWidth="1" />
          <circle
            cx="200" cy="200" r="84" fill="none"
            stroke={meta.ring} strokeWidth="1" strokeDasharray="4 6"
            className={active ? 'arc-spin-reverse' : ''}
          />

          {/* Plasma orb: orange ember at rest, vibrates on mic, turns blue and drifts on reply. */}
          <g className={meta.orbClass}>
            <circle cx="200" cy="200" r="48" fill={meta.color} opacity="0.12" className="visual-pulse" />
            <circle cx="200" cy="200" r="34" fill="url(#orbGrad)" filter="url(#reactorGlow)" />
            <circle cx="190" cy="188" r="7" fill="#ffffff" opacity="0.5" />
          </g>
        </svg>

        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="font-mono text-[10px] tracking-[0.45em] text-cyan-50/80 drop-shadow">JARVIS</span>
          <span className="mt-1 font-mono text-[9px] tracking-[0.3em]" style={{ color: meta.color }}>MARK VII</span>
          <span className="mt-2 font-mono text-[8px] tracking-[0.2em] text-cyan-100/40">{meta.code}</span>
        </div>
      </div>

      <div
        className="mt-1 flex items-center gap-2 rounded-full border px-4 py-1.5 font-mono text-[10px] tracking-[0.3em] backdrop-blur-md"
        style={{ color: meta.color, borderColor: meta.ring, background: 'rgba(2,10,16,0.65)' }}
      >
        <span className="live-dot h-1.5 w-1.5 rounded-full" style={{ background: meta.color, boxShadow: `0 0 12px ${meta.color}` }} />
        {meta.label}
      </div>

      <div className="mt-4 flex h-6 items-end gap-[3px]">
        {Array.from({ length: 30 }, (_, i) => {
          const base = 5 + Math.abs(Math.sin(i * 0.83)) * (active ? 19 : 8)
          return (
            <span
              key={i}
              className="wave-bar w-[3px] rounded-full"
              style={{
                height: base,
                background: i % 5 === 0 ? meta.color : 'rgba(103,232,249,0.35)',
                animationDelay: `${(i % 10) * 0.09}s`,
                animationDuration: active ? '0.65s' : '1.8s',
                opacity: active ? 0.9 : 0.35,
              }}
            />
          )
        })}
      </div>

      {power !== undefined && (
        <span className="mt-2 font-mono text-[9px] tracking-[0.25em] text-cyan-500/50">
          REACTOR OUTPUT {power.toFixed(1)}%
        </span>
      )}
    </div>
  )
}
