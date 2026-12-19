import { useEffect, useRef } from 'react'
import { Bot, User } from 'lucide-react'
import type { TranscriptLine } from '../hooks/useJarvisSocket'

function time(ts: number) {
  return new Date(ts).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })
}

export function TranscriptStream({ lines, streaming }: { lines: TranscriptLine[]; streaming: string }) {
  const endRef = useRef<HTMLDivElement>(null)
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [lines, streaming])

  return (
    <div className="panel scanlines relative flex h-full min-h-[320px] flex-col overflow-hidden p-4">
      <div className="mb-4 flex items-center justify-between border-b border-cyan-400/10 pb-3">
        <span className="panel-title flex items-center gap-2">
          <span className="live-dot h-1.5 w-1.5 rounded-full bg-cyan-300 shadow-[0_0_10px_#22d3ee]" />
          LIVE TRANSCRIPT
        </span>
        <span className="font-mono text-[9px] tracking-[0.25em] text-cyan-500/45">
          {lines.length.toString().padStart(2, '0')} // REC
        </span>
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto pr-1 font-mono text-[12px] leading-relaxed">
        {lines.length === 0 && !streaming && (
          <div className="flex h-full min-h-[180px] flex-col items-center justify-center gap-2 text-center">
            <div className="flex h-10 w-10 items-center justify-center rounded-full border border-cyan-400/20 bg-cyan-400/5 text-cyan-300/50">
              <Bot size={17} />
            </div>
            <p className="text-cyan-100/30">Awaiting input.</p>
            <p className="text-[10px] tracking-widest text-cyan-500/25">SPEAK OR TYPE TO ENGAGE</p>
          </div>
        )}

        {lines.map(line => {
          const user = line.role === 'user'
          return (
            <div key={line.id} className={`flex gap-2.5 ${user ? 'justify-end' : 'justify-start'}`}>
              {!user && (
                <span className="mt-1 flex h-6 w-6 shrink-0 items-center justify-center rounded-md border border-cyan-400/25 bg-cyan-400/10 text-cyan-300">
                  <Bot size={12} />
                </span>
              )}
              <div className={`max-w-[82%] ${user ? 'text-right' : ''}`}>
                <div className={`mb-1 flex items-center gap-2 text-[8px] tracking-[0.25em] ${user ? 'justify-end text-emerald-400/60' : 'text-cyan-400/60'}`}>
                  <span>{user ? 'YOU' : 'JARVIS'}</span>
                  <span className="text-cyan-500/25">{time(line.ts)}</span>
                </div>
                <div className={`msg-bubble inline-block px-3 py-2 text-left ${user ? 'user' : ''}`}>
                  <p className={user ? 'text-slate-200' : 'text-cyan-50/90'}>{line.text}</p>
                </div>
              </div>
              {user && (
                <span className="mt-1 flex h-6 w-6 shrink-0 items-center justify-center rounded-md border border-emerald-400/25 bg-emerald-400/10 text-emerald-300">
                  <User size={12} />
                </span>
              )}
            </div>
          )
        })}

        {streaming && (
          <div className="flex justify-start gap-2.5">
            <span className="mt-1 flex h-6 w-6 shrink-0 items-center justify-center rounded-md border border-cyan-400/25 bg-cyan-400/10 text-cyan-300">
              <Bot size={12} />
            </span>
            <div className="max-w-[82%]">
              <div className="mb-1 flex items-center gap-2 text-[8px] tracking-[0.25em] text-cyan-400/60">
                <span>JARVIS</span><span className="text-cyan-500/25">STREAMING</span>
              </div>
              <div className="msg-bubble inline-block px-3 py-2 text-left">
                <p className="animate-flicker text-cyan-50/90">
                  {streaming}
                  <span className="ml-0.5 inline-block h-3 w-1.5 animate-pulse bg-cyan-300 align-middle shadow-[0_0_8px_#22d3ee]" />
                </p>
              </div>
            </div>
          </div>
        )}
        <div ref={endRef} />
      </div>
    </div>
  )
}
