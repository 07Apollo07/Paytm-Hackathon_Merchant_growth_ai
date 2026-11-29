"use client"

import { useCallback, useEffect, useRef, useState } from "react"
import { useBrowserValue } from "@/hooks/use-hydrated"
import type { Locale } from "@/i18n/config"

/**
 * Text-to-speech for the morning brief and device fix steps, using the browser's
 * speechSynthesis (Baseline widely available). Stand-in for Sarvam TTS: when the API serves
 * audio, swap the body of `speak` for an <audio> element. The same text is always on screen.
 */
const VOICE_LANG: Record<Locale, string> = { en: "en-IN", mr: "mr-IN", hi: "hi-IN", kn: "kn-IN", ta: "ta-IN" }

export function useSpeech(locale: Locale) {
  // Assume support on the server render so the button doesn't pop in (CLS); hide it after
  // hydration only on the rare browser without speechSynthesis.
  const supported = useBrowserValue(() => "speechSynthesis" in window, true)
  const [speaking, setSpeaking] = useState(false)
  const queue = useRef(0)

  useEffect(() => {
    return () => {
      if ("speechSynthesis" in window) window.speechSynthesis.cancel()
    }
  }, [])

  const stop = useCallback(() => {
    window.speechSynthesis?.cancel()
    setSpeaking(false)
  }, [])

  const speak = useCallback(
    (lines: string[]) => {
      if (!("speechSynthesis" in window) || lines.length === 0) return
      window.speechSynthesis.cancel()
      const run = ++queue.current
      setSpeaking(true)
      lines.forEach((line, i) => {
        const utterance = new SpeechSynthesisUtterance(line)
        utterance.lang = VOICE_LANG[locale]
        utterance.rate = 0.95
        if (i === lines.length - 1) {
          utterance.onend = utterance.onerror = () => {
            if (queue.current === run) setSpeaking(false)
          }
        }
        window.speechSynthesis.speak(utterance)
      })
    },
    [locale]
  )

  return { supported, speaking, speak, stop }
}
