import { useCallback, useRef, useState } from 'react'

const TARGET_RATE = 16000

/** Converts browser audio to 16 kHz mono PCM16, even if AudioContext uses 44.1/48 kHz. */
function toPcm16(input: Float32Array, sourceRate: number): Int16Array {
  const outLength = sourceRate === TARGET_RATE
    ? input.length
    : Math.max(1, Math.round((input.length * TARGET_RATE) / sourceRate))
  const out = new Int16Array(outLength)

  for (let i = 0; i < outLength; i++) {
    let sample: number
    if (sourceRate === TARGET_RATE) {
      sample = input[i]
    } else {
      const pos = (i * sourceRate) / TARGET_RATE
      const left = Math.floor(pos)
      const right = Math.min(left + 1, input.length - 1)
      const weight = pos - left
      sample = input[left] * (1 - weight) + input[right] * weight
    }
    const s = Math.max(-1, Math.min(1, sample))
    out[i] = s < 0 ? s * 0x8000 : s * 0x7fff
  }
  return out
}

export function useAudioCapture(onPcm: (pcm: Int16Array) => void) {
  const [micEnabled, setMicEnabled] = useState(false)
  const [micError, setMicError] = useState<string | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const ctxRef = useRef<AudioContext | null>(null)
  const sourceRef = useRef<MediaStreamAudioSourceNode | null>(null)
  const processorRef = useRef<ScriptProcessorNode | null>(null)
  const onPcmRef = useRef(onPcm)
  onPcmRef.current = onPcm

  const stop = useCallback(() => {
    processorRef.current?.disconnect()
    sourceRef.current?.disconnect()
    processorRef.current = null
    sourceRef.current = null
    streamRef.current?.getTracks().forEach(t => t.stop())
    streamRef.current = null
    ctxRef.current?.close().catch(() => {})
    ctxRef.current = null
    setMicEnabled(false)
  }, [])

  const start = useCallback(async () => {
    setMicError(null)
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, sampleRate: 16000, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      })
      streamRef.current = stream
      const ctx = new AudioContext({ sampleRate: 16000 })
      ctxRef.current = ctx
      await ctx.resume()
      const source = ctx.createMediaStreamSource(stream)
      sourceRef.current = source
      const processor = ctx.createScriptProcessor(4096, 1, 1)
      processorRef.current = processor
      processor.onaudioprocess = (e) => {
        const input = e.inputBuffer.getChannelData(0)
        onPcmRef.current(toPcm16(input, ctx.sampleRate))
      }
      source.connect(processor)
      processor.connect(ctx.destination)
      setMicEnabled(true)
    } catch (e) {
      setMicError(e instanceof Error ? e.message : 'Microphone access denied')
      setMicEnabled(false)
    }
  }, [])

  const toggle = useCallback(() => {
    if (micEnabled) stop(); else start()
  }, [micEnabled, start, stop])

  return { micEnabled, micError, toggle, stop, start }
}
