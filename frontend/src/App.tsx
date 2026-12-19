import { useEffect, useRef, useState } from 'react'
import { Activity, Check, Mic, MicOff, Plus, Send, ShieldCheck, Sparkles, Square, Volume2 } from 'lucide-react'
import { ArcReactorHUD } from './components/ArcReactorHUD'
import { StatusCards } from './components/StatusCards'
import { TranscriptStream } from './components/TranscriptStream'
import { ResponseVisual } from './components/ResponseVisual'
import { useJarvisSocket } from './hooks/useJarvisSocket'
import { useAudioCapture } from './hooks/useAudioCapture'
import { useAudioPlayer } from './hooks/useAudioPlayer'
import type { Task } from './hooks/useJarvisSocket'

const PRIORITY_LABEL: Record<number, string> = { 1: 'CRITICAL', 2: 'HIGH', 3: 'NORMAL', 4: 'LOW', 5: 'LOW' }
const PRIORITY_TONE: Record<number, string> = {
  1: 'border-rose-400/30 bg-rose-400/10 text-rose-300',
  2: 'border-amber-400/30 bg-amber-400/10 text-amber-300',
  3: 'border-cyan-400/25 bg-cyan-400/10 text-cyan-300',
  4: 'border-slate-400/20 bg-slate-400/5 text-slate-300',
  5: 'border-slate-400/20 bg-slate-400/5 text-slate-300',
}

function LiveClock() {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), 1000)
    return () => window.clearInterval(id)
  }, [])
  const time = now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })
  const date = now.toLocaleDateString([], { weekday: 'short', day: '2-digit', month: 'short' }).toUpperCase()
  return (
    <div className="hidden text-right sm:block">
      <p className="font-mono text-[15px] leading-none tracking-[0.18em] text-cyan-100/90">{time}</p>
      <p className="mt-1 font-mono text-[8px] tracking-[0.3em] text-cyan-500/40">{date}</p>
    </div>
  )
}

function PriorityList({ tasks, onAdd, onComplete }: { tasks: Task[]; onAdd: (t: string) => void; onComplete: (id: number) => void }) {
  const [draft, setDraft] = useState('')
  return (
    <div className="panel scanlines relative flex h-full min-h-[280px] flex-col p-4">
      <div className="mb-3 flex items-center justify-between border-b border-cyan-400/10 pb-3">
        <span className="panel-title">DAILY PRIORITIES</span>
        <span className="rounded border border-cyan-400/20 bg-cyan-400/5 px-2 py-0.5 font-mono text-[9px] tracking-widest text-cyan-300/70">
          {tasks.length.toString().padStart(2, '0')} OPEN
        </span>
      </div>

      <div className="flex-1 space-y-2 overflow-y-auto pr-1">
        {tasks.length === 0 && (
          <div className="flex h-full min-h-[120px] flex-col items-center justify-center gap-1 text-center">
            <ShieldCheck size={18} className="text-cyan-400/30" />
            <p className="font-mono text-[10px] text-cyan-100/25">NO ACTIVE PRIORITIES</p>
          </div>
        )}
        {tasks.map(task => (
          <div key={task.id} className="group flex items-start gap-2.5 rounded-lg border border-cyan-400/10 bg-cyan-400/[0.025] p-2.5 transition hover:border-cyan-400/30 hover:bg-cyan-400/[0.055]">
            <button
              onClick={() => onComplete(task.id)}
              className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded border border-cyan-400/30 text-cyan-400/60 transition hover:border-emerald-400 hover:bg-emerald-400/10 hover:text-emerald-300"
              title="Mark complete"
            ><Check size={11} /></button>
            <div className="min-w-0 flex-1">
              <p className="truncate font-mono text-[11px] text-slate-200">{task.title}</p>
              <div className="mt-1.5 flex items-center gap-2">
                <span className={`rounded border px-1.5 py-0.5 font-mono text-[8px] tracking-wider ${PRIORITY_TONE[task.priority] ?? PRIORITY_TONE[3]}`}>
                  {PRIORITY_LABEL[task.priority] ?? 'NORMAL'}
                </span>
                {task.due_date && <span className="font-mono text-[9px] text-cyan-500/40">{task.due_date}</span>}
              </div>
            </div>
          </div>
        ))}
      </div>

      <form
        className="mt-3 flex gap-2"
        onSubmit={e => { e.preventDefault(); if (draft.trim()) { onAdd(draft.trim()); setDraft('') } }}
      >
        <input
          value={draft}
          onChange={e => setDraft(e.target.value)}
          placeholder="New directive..."
          className="min-w-0 flex-1 rounded-lg border border-cyan-400/15 bg-black/40 px-3 py-2 font-mono text-[11px] text-cyan-100 placeholder:text-cyan-100/20 focus:border-cyan-400/50 focus:outline-none"
        />
        <button type="submit" className="hud-btn px-3" title="Add priority"><Plus size={13} /></button>
      </form>
    </div>
  )
}

export default function App() {
  const jarvis = useJarvisSocket()
  const [input, setInput] = useState('')
  const audio = useAudioCapture(jarvis.sendPcm)
  const player = useAudioPlayer(jarvis.onAudio, jarvis.onClear)
  const audioOnRef = useRef(false)
  audioOnRef.current = player.audioEnabled
  const lastUser = [...jarvis.transcript].reverse().find(line => line.role === 'user')?.text ?? ''
  const lastAnswer = [...jarvis.transcript].reverse().find(line => line.role === 'assistant')?.text ?? ''
  const visualAnswer = jarvis.streamingText || lastAnswer

  return (
    <div className="relative mx-auto flex min-h-screen max-w-7xl flex-col px-4 py-5 sm:px-6">
      <div className="hud-grid" aria-hidden />
      <div className="hud-sweep" aria-hidden />
      <div className="vignette" aria-hidden />

      <header className="relative z-10 mb-5 flex items-center justify-between gap-4 border-b border-cyan-400/10 pb-4">
        <div className="flex items-center gap-3">
          <div className="relative h-10 w-10 shrink-0">
            <div className="absolute inset-0 rounded-full border border-dashed border-cyan-400/45 animate-spin-slow" />
            <div className="absolute inset-1.5 rounded-full border border-cyan-300/30 bg-cyan-400/10 shadow-[0_0_18px_rgba(34,211,238,0.35)]" />
            <span className="absolute inset-0 flex items-center justify-center font-mono text-xs text-cyan-100">J</span>
          </div>
          <div>
            <h1 className="font-mono text-sm tracking-[0.4em] text-cyan-100">
              JARVIS <span className="text-cyan-500/50">LOCAL</span>
            </h1>
            <p className="mt-1 font-mono text-[8px] tracking-[0.3em] text-cyan-500/40">ARC REACTOR INTERFACE // V1.0</p>
          </div>
        </div>

        <div className="flex items-center gap-2 sm:gap-3">
          <LiveClock />
          <button onClick={jarvis.requestBriefing} className="hud-btn" title="Request briefing">
            <Sparkles size={13} /><span className="hidden sm:inline">BRIEFING</span>
          </button>
          <button
            onClick={() => void player.enableAudio()}
            className={`hud-btn ${audioOnRef.current ? '!border-emerald-400/40 !text-emerald-200' : ''}`}
            title="Enable spoken replies"
          ><Volume2 size={13} /><span className="hidden md:inline">{audioOnRef.current ? 'AUDIO ON' : 'ENABLE AUDIO'}</span></button>
          <button onClick={jarvis.interrupt} className="hud-btn !border-rose-400/25 !text-rose-300 hover:!border-rose-400/60" title="HALT">
            <Square size={12} /><span className="hidden sm:inline">HALT</span>
          </button>
        </div>
      </header>

      <main className="relative z-10 grid flex-1 gap-4 lg:grid-cols-[minmax(260px,0.85fr)_minmax(360px,1.35fr)_minmax(300px,1fr)]">
        <section className="order-2 space-y-4 lg:order-1">
          <StatusCards telemetry={jarvis.telemetry} status={jarvis.status} model={jarvis.model} />
          <PriorityList tasks={jarvis.tasks} onAdd={jarvis.addTask} onComplete={jarvis.completeTask} />
        </section>

        <section className="order-1 flex flex-col items-center justify-center lg:order-2">
          <div className="panel scanlines relative flex w-full flex-col items-center px-4 py-5">
            <span className="panel-title absolute left-4 top-4">CORE INTERFACE</span>
            <span className="absolute right-4 top-4 flex items-center gap-1.5 font-mono text-[9px] tracking-widest text-emerald-300/60">
              <span className={`live-dot h-1.5 w-1.5 rounded-full ${jarvis.status === 'connected' ? 'bg-emerald-400' : 'bg-amber-400'}`} />
              {jarvis.status.toUpperCase()}
            </span>
            <div className="mt-4"><ArcReactorHUD state={jarvis.jarvisState} power={jarvis.telemetry.cpu_percent} /></div>
          </div>

          <form
            className="command-bar mt-4 flex w-full max-w-xl items-center gap-2 rounded-xl p-2"
            onSubmit={e => { e.preventDefault(); jarvis.sendText(input); setInput('') }}
          >
            <button
              type="button"
              onClick={audio.toggle}
              className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border transition-all ${
                audio.micEnabled
                  ? 'mic-live border-emerald-400/60 bg-emerald-400/15 text-emerald-200'
                  : 'border-cyan-400/25 bg-cyan-400/5 text-cyan-300/80 hover:bg-cyan-400/15'
              }`}
              title={audio.micEnabled ? 'Mute microphone' : 'Enable microphone'}
            >{audio.micEnabled ? <Mic size={16} /> : <MicOff size={16} />}</button>
            <input
              value={input}
              onChange={e => setInput(e.target.value)}
              placeholder="Type a command or speak..."
              className="min-w-0 flex-1 bg-transparent px-2 font-mono text-[12px] text-cyan-50 placeholder:text-cyan-100/25 focus:outline-none"
            />
            <button type="submit" className="hud-btn shrink-0 px-3" title="Send"><Send size={14} /></button>
          </form>

          <div className="mt-4 w-full max-w-xl">
            <ResponseVisual prompt={lastUser} answer={visualAnswer} telemetry={jarvis.telemetry} />
          </div>

          {(audio.micError || jarvis.error) && (
            <div className="mt-3 w-full max-w-xl rounded-lg border border-amber-400/20 bg-amber-400/[0.06] px-3 py-2 text-center font-mono text-[10px] leading-relaxed text-amber-200/85">
              {audio.micError && <p>{audio.micError}</p>}
              {jarvis.error && (
                <p>
                  {jarvis.error} Type your command instead, or check that onnx-asr is installed with{' '}
                  <code>pip install -r requirements.txt</code>.
                </p>
              )}
            </div>
          )}
        </section>

        <section className="order-3 min-h-[320px]">
          <TranscriptStream lines={jarvis.transcript} streaming={jarvis.streamingText} />
        </section>
      </main>

      <footer className="relative z-10 mt-5 flex items-center justify-between border-t border-cyan-400/10 pt-3 font-mono text-[9px] tracking-[0.25em] text-cyan-500/30">
        <span className="flex items-center gap-2"><Activity size={10} /> LOCAL-FIRST · ZERO PAID APIs · OPEN SOURCE</span>
        <span>127.0.0.1:8765 // LOOPBACK SECURE</span>
      </footer>
    </div>
  )
}
