import type { Telemetry } from '../hooks/useJarvisSocket'

type Scene = 'system' | 'weather' | 'time' | 'tasks' | 'web' | 'core'

function detectScene(text: string): Scene {
  const t = text.toLowerCase()
  if (/cpu|memory|ram|disk|battery|system|status|telemetry|performance/.test(t)) return 'system'
  if (/weather|temperature|forecast|rain|cloud|sunny|humid/.test(t)) return 'weather'
  if (/time|date|clock|today|tomorrow/.test(t)) return 'time'
  if (/task|priority|remind|reminder|schedule|agenda|briefing/.test(t)) return 'tasks'
  if (/search|web|browser|news|website|google|open /.test(t)) return 'web'
  return 'core'
}

function Illustration({ scene, telemetry }: { scene: Scene; telemetry: Telemetry }) {
  const color = scene === 'core' ? '#fb923c' : '#22d3ee'
  const cpu = Math.round(telemetry.cpu_percent ?? 0)
  const mem = Math.round(telemetry.memory?.used_percent ?? 0)

  return (
    <svg viewBox="0 0 100 100" className="h-full w-full" style={{ color }}>
      <circle cx="50" cy="50" r="46" fill="none" stroke="currentColor" strokeOpacity="0.18" strokeDasharray="3 5" />
      <circle cx="50" cy="50" r="38" fill="none" stroke="currentColor" strokeOpacity="0.12" />

      {scene === 'system' && (
        <g className="visual-pulse">
          <circle cx="50" cy="50" r="26" fill="none" stroke="currentColor" strokeWidth="2" strokeDasharray={`${Math.max(4, cpu)} 100`} transform="rotate(-90 50 50)" />
          <circle cx="50" cy="50" r="19" fill="none" stroke="currentColor" strokeOpacity="0.55" strokeWidth="2" strokeDasharray={`${Math.max(4, mem)} 100`} transform="rotate(-90 50 50)" />
          <text x="50" y="54" textAnchor="middle" fontSize="13" fill="currentColor" fontFamily="monospace">{cpu}</text>
        </g>
      )}

      {scene === 'weather' && (
        <g className="visual-pulse">
          <circle cx="40" cy="40" r="12" fill="#fbbf24" opacity="0.85" />
          {Array.from({ length: 8 }, (_, i) => {
            const a = (i * Math.PI) / 4
            return <line key={i} x1={40 + Math.cos(a) * 16} y1={40 + Math.sin(a) * 16} x2={40 + Math.cos(a) * 21} y2={40 + Math.sin(a) * 21} stroke="#fbbf24" strokeWidth="2" strokeLinecap="round" />
          })}
          <path d="M32 68 a12 12 0 0 1 12-12 a14 14 0 0 1 26 5 a10 10 0 0 1-2 19 H38 a9 9 0 0 1-6-12Z" fill="currentColor" opacity="0.25" stroke="currentColor" strokeWidth="1.5" />
        </g>
      )}

      {scene === 'time' && (
        <g className="visual-pulse">
          <circle cx="50" cy="50" r="24" fill="none" stroke="currentColor" strokeWidth="2" />
          {Array.from({ length: 12 }, (_, i) => {
            const a = (i * Math.PI) / 6
            return <line key={i} x1={50 + Math.cos(a) * 20} y1={50 + Math.sin(a) * 20} x2={50 + Math.cos(a) * 24} y2={50 + Math.sin(a) * 24} stroke="currentColor" strokeWidth={i % 3 === 0 ? 2 : 1} />
          })}
          <line x1="50" y1="50" x2="50" y2="34" stroke="#fff" strokeWidth="2" strokeLinecap="round" />
          <line x1="50" y1="50" x2="61" y2="56" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
        </g>
      )}

      {scene === 'tasks' && (
        <g>
          {[0, 1, 2].map(i => (
            <g key={i} className="visual-pulse" style={{ animationDelay: `${i * 0.2}s` }}>
              <rect x="29" y={30 + i * 15} width="9" height="9" rx="2" fill="none" stroke="currentColor" strokeWidth="1.5" />
              {i < 2 && <path d={`M31 ${34 + i * 15} l2 2 l4 -5`} fill="none" stroke="#34d399" strokeWidth="2" strokeLinecap="round" />}
              <line x1="44" y1={34 + i * 15} x2={i === 2 ? 62 : 70} y2={34 + i * 15} stroke="currentColor" strokeOpacity="0.6" strokeWidth="2" strokeLinecap="round" />
            </g>
          ))}
        </g>
      )}

      {scene === 'web' && (
        <g className="visual-pulse">
          <circle cx="50" cy="50" r="24" fill="none" stroke="currentColor" strokeWidth="2" />
          <ellipse cx="50" cy="50" rx="10" ry="24" fill="none" stroke="currentColor" strokeOpacity="0.6" />
          <line x1="26" y1="50" x2="74" y2="50" stroke="currentColor" strokeOpacity="0.6" />
          <path d="M30 38 Q50 46 70 38 M30 62 Q50 54 70 62" fill="none" stroke="currentColor" strokeOpacity="0.45" />
        </g>
      )}

      {scene === 'core' && (
        <g className="visual-pulse">
          <circle cx="50" cy="50" r="26" fill={color} opacity="0.16" />
          <circle cx="50" cy="50" r="17" fill={color} opacity="0.55" />
          <circle cx="45" cy="44" r="5" fill="#fff" opacity="0.6" />
        </g>
      )}
    </svg>
  )
}

export function ResponseVisual({ prompt, answer, telemetry }: { prompt: string; answer: string; telemetry: Telemetry }) {
  const scene = detectScene(`${prompt} ${answer}`)
  const hasResponse = Boolean(answer.trim())

  return (
    <div className="panel scanlines p-3.5">
      <div className="mb-2 flex items-center justify-between border-b border-cyan-400/10 pb-2">
        <span className="panel-title">VISUAL RESPONSE</span>
        <span className="font-mono text-[9px] tracking-[0.25em] text-cyan-500/40">{scene.toUpperCase()}</span>
      </div>
      <div className="visual-scene flex items-center gap-3">
        <div className="relative h-[74px] w-[74px] shrink-0">
          <Illustration scene={scene} telemetry={telemetry} />
        </div>
        <div className="min-w-0">
          <p className="truncate font-mono text-[8px] tracking-[0.25em] text-cyan-500/45">
            {prompt ? `QUERY // ${prompt.toUpperCase()}` : 'AWAITING QUERY'}
          </p>
          <p className="mt-1 max-h-[3.4em] overflow-hidden font-mono text-[11px] leading-relaxed text-cyan-50/85">
            {hasResponse ? answer : 'Ask JARVIS a question to see an illustrated response here.'}
          </p>
        </div>
      </div>
    </div>
  )
}
