import { useCallback, useEffect, useRef, useState } from 'react'

const TTS_SAMPLE_RATE = 24000

function pcm16ToFloat(buffer: ArrayBuffer, sourceRate: number, targetRate: number): Float32Array {
  const input = new Int16Array(buffer)
  if (input.length === 0) return new Float32Array(0)

  if (sourceRate === targetRate) {
    const out = new Float32Array(input.length)
    for (let i = 0; i < input.length; i++) out[i] = input[i] / 32768
    return out
  }

  // Linear interpolation for browsers that cannot open a 24 kHz AudioContext.
  const outLength = Math.max(1, Math.round((input.length * targetRate) / sourceRate))
  const out = new Float32Array(outLength)
  for (let i = 0; i < outLength; i++) {
    const pos = (i * sourceRate) / targetRate
    const left = Math.floor(pos)
    const right = Math.min(left + 1, input.length - 1)
    const weight = pos - left
    out[i] = (input[left] * (1 - weight) + input[right] * weight) / 32768
  }
  return out
}

/** Plays PCM16 audio frames streamed from the backend over the WebSocket. */
export function useAudioPlayer(
  onAudio: (fn: (pcm: ArrayBuffer) => void) => () => void,
  onClear: (fn: () => void) => () => void,
) {
  const ctxRef = useRef<AudioContext | null>(null)
  const queueRef = useRef<ArrayBuffer[]>([])
  const playingRef = useRef(false)
  const sourceRef = useRef<AudioBufferSourceNode | null>(null)
  const [audioEnabled, setAudioEnabled] = useState(false)

  /** Called on barge-in/HALT: drop queued frames and stop the current buffer. */
  const stopPlayback = useCallback(() => {
    queueRef.current = []
    const source = sourceRef.current
    if (source) {
      try { source.stop() } catch { /* already finished */ }
      source.disconnect()
      sourceRef.current = null
    }
  }, [])

  const ensureContext = useCallback(async (): Promise<AudioContext> => {
    if (!ctxRef.current) {
      try {
        ctxRef.current = new AudioContext({ sampleRate: TTS_SAMPLE_RATE })
      } catch {
        ctxRef.current = new AudioContext()
      }
    }
    const ctx = ctxRef.current
    if (ctx.state === 'suspended') await ctx.resume()
    setAudioEnabled(ctx.state === 'running')
    return ctx
  }, [])

  useEffect(() => {
    // Browsers require a user gesture before audio can start.
    const resume = () => { void ensureContext() }
    window.addEventListener('pointerdown', resume)
    window.addEventListener('keydown', resume)
    return () => {
      window.removeEventListener('pointerdown', resume)
      window.removeEventListener('keydown', resume)
      stopPlayback()
      void ctxRef.current?.close().catch(() => {})
      ctxRef.current = null
    }
  }, [ensureContext, stopPlayback])

  useEffect(() => onClear(stopPlayback), [onClear, stopPlayback])

  const playNext = useCallback(async () => {
    if (playingRef.current) return
    playingRef.current = true
    try {
      while (queueRef.current.length > 0) {
        const pcm = queueRef.current.shift()
        if (!pcm) continue
        const ctx = await ensureContext()
        const samples = pcm16ToFloat(pcm, TTS_SAMPLE_RATE, ctx.sampleRate)
        if (samples.length === 0) continue

        const buffer = ctx.createBuffer(1, samples.length, ctx.sampleRate)
        buffer.getChannelData(0).set(samples)

        const source = ctx.createBufferSource()
        source.buffer = buffer
        source.connect(ctx.destination)
        sourceRef.current = source
        await new Promise<void>(resolve => {
          let finished = false
          const finish = () => {
            if (finished) return
            finished = true
            window.clearTimeout(timer)
            if (sourceRef.current === source) sourceRef.current = null
            resolve()
          }
          const timer = window.setTimeout(finish, 15000)
          source.onended = finish
          source.start()
        })
      }
    } finally {
      playingRef.current = false
    }
  }, [ensureContext])

  useEffect(() => onAudio(pcm => {
    queueRef.current.push(pcm)
    void playNext()
  }), [onAudio, playNext])

  return { audioEnabled, enableAudio: ensureContext }
}
