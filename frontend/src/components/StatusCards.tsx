import type { CSSProperties, ElementType } from 'react'
import { Battery, Cpu, HardDrive, MemoryStick, Radio, Wifi } from 'lucide-react'
import type { SocketStatus, Telemetry } from '../hooks/useJarvisSocket'

function Gauge({ label, value, icon: Icon }: { label: string; value?: number; icon: ElementType }) {
  const v = value ?? 0
  const color = v > 80 ? '#fb7185' : v > 55 ? '#fbbf24' : '#22d3ee'
  const lit = Math.round((Math.min(100, Math.max(0, v)) / 100) * 18)

  return (
    <div className="panel scanlines p-3.5 transition hover:border-cyan-400/30">
      <div className="flex items-start justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <span
            className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md border border-cyan-400/20 bg-cyan-400/[0.06]"
            style={{ color }}
          >
            <Icon size={13} />
          </span>
          <span className="panel-title truncate">{label}</span>
        </div>
        <span className="font-mono text-lg leading-none" style={{ color }}>
          {value === undefined ? '--' : Math.round(v)}
          <span className="ml-0.5 text-[9px] opacity-60">%</span>
        </span>
      </div>
      <div className="mt-3 flex gap-[3px]">
        {Array.from({ length: 18 }, (_, i) => (
          <span
            key={i}
            className={`meter-segment ${i < lit ? 'on' : ''}`}
            style={{ '--seg': color } as CSSProperties}
          />
        ))}
      </div>
    </div>
  )
}

export function StatusCards({ telemetry, status, model }: { telemetry: Telemetry; status: SocketStatus; model: string }) {
  const batt = telemetry.battery
  const online = status === 'connected'

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-3">
        <Gauge label="CPU" value={telemetry.cpu_percent} icon={Cpu} />
        <Gauge label="MEMORY" value={telemetry.memory?.used_percent} icon={MemoryStick} />
        <Gauge label="DISK" value={telemetry.disk?.used_percent} icon={HardDrive} />
        <Gauge label="BATTERY" value={batt?.percent} icon={Battery} />
      </div>

      <div className="panel p-3.5">
        <div className="flex items-center justify-between">
          <span className="panel-title flex items-center gap-1.5"><Radio size={12} />SYSTEM LINK</span>
          <span className={`flex items-center gap-1.5 font-mono text-[10px] ${online ? 'text-emerald-300' : 'text-amber-300'}`}>
            <span className="live-dot h-1.5 w-1.5 rounded-full" style={{ background: online ? '#34d399' : '#fbbf24' }} />
            {status.toUpperCase()}
          </span>
        </div>
        <div className="mt-3 flex items-center justify-between gap-3 border-t border-cyan-400/10 pt-3">
          <div className="min-w-0">
            <p className="font-mono text-[8px] tracking-[0.25em] text-cyan-500/50">MODEL</p>
            <p className="truncate font-mono text-[11px] text-cyan-100/85" title={model}>{model}</p>
          </div>
          <span className="flex shrink-0 items-center gap-1 rounded border border-cyan-400/20 px-2 py-1 font-mono text-[9px] tracking-widest text-cyan-300/70">
            <Wifi size={10} /> LOCAL
          </span>
        </div>
      </div>
    </div>
  )
}
