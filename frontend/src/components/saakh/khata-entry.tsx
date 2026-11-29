"use client"

import { useActionState, useRef, useState } from "react"
import { MicIcon } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field"
import { addKhataEntry, type ActionResult } from "@/lib/actions"
import { useI18n } from "@/i18n/client"

/* Minimal typing for the Web Speech recognition API (not in lib.dom). */
type Recognition = {
  lang: string
  interimResults: boolean
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null
  onerror: (() => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
}
type RecognitionCtor = new () => Recognition

const VOICE_LANG = { en: "en-IN", mr: "mr-IN", hi: "hi-IN", kn: "kn-IN", ta: "ta-IN" } as const

/** "Rahul, 450 udhaar" → { name: "Rahul", amount: 450 }. Shown back in the fields to confirm. */
function parseUtterance(text: string): { name: string; amount: number } | null {
  const amount = text.match(/(\d[\d,]*)/)?.[1]?.replace(/,/g, "")
  const name = text.split(/[,₹\d]/)[0]?.trim()
  return amount && name ? { name, amount: Number(amount) } : null
}

/**
 * Add udhaar by voice or tap (DESIGN.md §1.7, §5 KhataEntry). Voice fills the fields so the
 * merchant sees the text back before saving.
 *
 * Voice uses the browser's SpeechRecognition only when present (progressive enhancement;
 * it is NOT Baseline, see AGENTS.md). The production path is Sarvam STT through the API.
 */
export function KhataEntry() {
  const { t, locale } = useI18n()
  const [name, setName] = useState("")
  const [amount, setAmount] = useState("")
  const [listening, setListening] = useState(false)
  const [voiceNote, setVoiceNote] = useState<string | null>(null)
  const [byVoice, setByVoice] = useState(false)
  const recognition = useRef<Recognition | null>(null)
  const [, formAction, pending] = useActionState<ActionResult | null, FormData>(async (prev, formData) => {
    const result = await addKhataEntry(prev, formData)
    if (result.ok) {
      // The saved entry shows in the "Heard" card and the list after refresh.
      setName("")
      setAmount("")
      setVoiceNote(null)
      setByVoice(false)
    } else {
      toast.error(result.error === "invalid" ? t("errors.invalid") : t("errors.action"))
    }
    return result
  }, null)

  function listen() {
    const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor }
    const Ctor = w.SpeechRecognition ?? w.webkitSpeechRecognition
    if (!Ctor) {
      setVoiceNote(t("khata.voiceUnavailable"))
      return
    }
    const rec = new Ctor()
    rec.lang = VOICE_LANG[locale]
    rec.interimResults = false
    rec.onresult = (e) => {
      const parsed = parseUtterance(e.results[0]?.[0]?.transcript ?? "")
      if (parsed) {
        setName(parsed.name)
        setAmount(String(parsed.amount))
        setByVoice(true)
        setVoiceNote(null)
      } else {
        setVoiceNote(t("khata.voiceUnclear"))
      }
    }
    rec.onerror = () => setVoiceNote(t("khata.voiceUnclear"))
    rec.onend = () => setListening(false)
    recognition.current = rec
    setListening(true)
    setVoiceNote(null)
    rec.start()
  }

  return (
    <section aria-labelledby="khata-add" className="rounded-lg border bg-card p-4 shadow-card">
      <h2 id="khata-add" className="text-h2 text-primary">
        {t("khata.add")}
      </h2>
      <p className="mt-1 text-small text-muted-foreground">{t("khata.addHint")}</p>

      <Button
        type="button"
        variant="secondary"
        className="mt-3 w-full"
        aria-pressed={listening}
        onClick={() => (listening ? recognition.current?.stop() : listen())}
      >
        <MicIcon aria-hidden="true" />
        {listening ? t("khata.listening") : t("khata.speak")}
      </Button>
      <p aria-live="polite" className="mt-2 min-h-5 text-small text-saakh-warning">
        {voiceNote}
      </p>

      <form action={formAction} className="mt-1">
        <input type="hidden" name="source" value={byVoice ? "voice" : "tap"} />
        <FieldGroup className="gap-3">
          <Field>
            <FieldLabel htmlFor="khata-name">{t("khata.customer")}</FieldLabel>
            <Input
              id="khata-name"
              name="customerName"
              autoComplete="off"
              required
              maxLength={60}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="khata-amount">{t("khata.amount")}</FieldLabel>
            <Input
              id="khata-amount"
              name="amount"
              type="number"
              inputMode="numeric"
              min={1}
              max={100000}
              step={1}
              required
              className="tabular"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
            />
          </Field>
          <Button type="submit" variant="outline" disabled={pending} aria-busy={pending || undefined}>
            {t("khata.saveEntry")}
          </Button>
        </FieldGroup>
      </form>
    </section>
  )
}
