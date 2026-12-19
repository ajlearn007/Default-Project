import { useCallback, useEffect, useRef, useState } from 'react'

export type JarvisState = 'idle' | 'listening' | 'thinking' | 'speaking'
export type Telemetry = {
  cpu_percent?: number
  memory?: { total_gb?: number; used_percent?: number }
  disk?: { total_gb?: number; used_percent?: number }
  battery?: { percent?: number; plugged?: boolean; seconds_left?: number }
}
export type Task = { id: number; title: string; status: string; priority: number; due_date?: string | null }
export type TranscriptLine = { id: number; role: 'user' | 'assistant'; text: string; final: boolean; ts: number }

export type SocketStatus = 'connecting' | 'connected' | 'disconnected'

export function useJarvisSocket() {
  const [status, setStatus] = useState<SocketStatus>('connecting')
  const [jarvisState, setJarvisState] = useState<JarvisState>('idle')
  const [telemetry, setTelemetry] = useState<Telemetry>({})
  const [tasks, setTasks] = useState<Task[]>([])
  const [transcript, setTranscript] = useState<TranscriptLine[]>([])
  const [streamingText, setStreamingText] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [model, setModel] = useState('—')
  const wsRef = useRef<WebSocket | null>(null)
  const idRef = useRef(0)
  const audioHandlers = useRef<Set<(pcm: ArrayBuffer) => void>>(new Set())
  const clearHandlers = useRef<Set<() => void>>(new Set())

  const refreshTasks = useCallback(async () => {
    try {
      const res = await fetch('http://127.0.0.1:8765/api/tasks')
      if (!res.ok) return
      const data = (await res.json()) as { tasks: Task[] }
      setTasks(data.tasks)
    } catch { /* backend offline */ }
  }, [])

  useEffect(() => {
    let disposed = false
    let reconnectTimer: number | undefined

    const connect = () => {
      if (disposed) return
      setStatus('connecting')
      const ws = new WebSocket('ws://127.0.0.1:8765/ws/voice')
      ws.binaryType = 'arraybuffer'
      wsRef.current = ws

      ws.onopen = () => {
        setStatus('connected')
        fetch('http://127.0.0.1:8765/health')
          .then(r => r.json())
          .then(j => setModel(j.model ?? '—'))
          .catch(() => {})
        refreshTasks()
      }

      ws.onmessage = (ev) => {
        if (typeof ev.data === 'string' || ev.data instanceof Blob) {
          if (ev.data instanceof Blob) return
          try {
            const msg = JSON.parse(ev.data as string)
            switch (msg.type) {
              case 'state':
                setJarvisState(msg.data?.state ?? 'idle')
                if (msg.data?.state === 'listening') setError(null)
                break
              case 'error':
                setError(msg.data?.message ?? msg.data?.detail ?? 'JARVIS reported an error')
                break
              case 'telemetry':
                setTelemetry(msg.data ?? {})
                break
              case 'transcript':
                setTranscript(prev => [...prev, {
                  id: ++idRef.current,
                  role: (msg.data?.role === 'user' ? 'user' : 'assistant') as 'user' | 'assistant',
                  text: msg.data?.text ?? '', final: Boolean(msg.data?.final), ts: Date.now(),
                }].slice(-60))
                setStreamingText('')
                break
              case 'token':
                setStreamingText(prev => prev + (msg.data?.text ?? ''))
                break
              case 'assistant_done':
                setStreamingText('')
                setTranscript(prev => [...prev, {
                  id: ++idRef.current, role: 'assistant' as const, text: msg.data?.text ?? '', final: true, ts: Date.now(),
                }].slice(-60))
                break
              case 'tasks_updated':
                refreshTasks()
                break
              case 'clear_audio':
                clearHandlers.current.forEach(fn => fn())
                break
              case 'pong':
                break
              default:
                break
            }
          } catch { /* ignore malformed */ }
        } else if (ev.data instanceof ArrayBuffer) {
          audioHandlers.current.forEach(fn => fn(ev.data))
        }
      }

      ws.onclose = () => {
        setStatus('disconnected')
        if (!disposed) reconnectTimer = window.setTimeout(connect, 1500)
      }
      ws.onerror = () => ws.close()
    }

    connect()
    return () => {
      disposed = true
      if (reconnectTimer) window.clearTimeout(reconnectTimer)
      wsRef.current?.close()
    }
  }, [refreshTasks])

  const clearError = useCallback(() => setError(null), [])

  const sendText = useCallback((text: string) => {
    const ws = wsRef.current
    if (!text.trim() || !ws || ws.readyState !== WebSocket.OPEN) return
    setError(null)
    ws.send(JSON.stringify({ type: 'text', text }))
  }, [])

  const requestBriefing = useCallback(() => {
    const ws = wsRef.current
    if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'briefing' }))
  }, [])

  const interrupt = useCallback(() => {
    const ws = wsRef.current
    if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'interrupt' }))
  }, [])

  const sendPcm = useCallback((pcm: Int16Array) => {
    const ws = wsRef.current
    if (!ws || ws.readyState !== WebSocket.OPEN) return
    ws.send(pcm.buffer.slice(0) as ArrayBuffer)
  }, [])

  const onAudio = useCallback((fn: (pcm: ArrayBuffer) => void) => {
    audioHandlers.current.add(fn)
    return () => { audioHandlers.current.delete(fn) }
  }, [])

  const onClear = useCallback((fn: () => void) => {
    clearHandlers.current.add(fn)
    return () => { clearHandlers.current.delete(fn) }
  }, [])

  const addTask = useCallback(async (title: string, priority = 3) => {
    try {
      await fetch('http://127.0.0.1:8765/api/tasks', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title, priority }),
      })
      await refreshTasks()
    } catch { /* noop */ }
  }, [refreshTasks])

  const completeTask = useCallback(async (id: number) => {
    try {
      await fetch(`http://127.0.0.1:8765/api/tasks/${id}/complete`, { method: 'POST' })
      await refreshTasks()
    } catch { /* noop */ }
  }, [refreshTasks])

  return {
    status, jarvisState, telemetry, tasks, transcript, streamingText, model, error,
    sendText, sendPcm, onAudio, onClear, interrupt, requestBriefing, addTask, completeTask, refreshTasks, clearError,
  }
}
