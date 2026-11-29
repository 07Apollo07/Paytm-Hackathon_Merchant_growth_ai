# DESIGN.md — Paytm Saakh design rules

Paytm Saakh is an AI business partner for Paytm merchants: running the shop, growing sales, money and credit (including the loan module), safety and support, and device health. This file keeps every screen consistent: the merchant app, the Soundbox emulator, the WhatsApp simulator and the Paytm ops console. Read it before building or changing any UI. If something here conflicts with a quick idea, this file wins; change the file first, then the code.

---

## 1. Principles

1. **Speak like a shopkeeper.** Short, spoken sentences in the merchant's language. No banking jargon on merchant screens.
2. **One decision per screen.** Each merchant screen asks for at most one action (usually "Confirm", "Send" or "See offers").
3. **Money is never ambiguous.** Every rupee figure on screen comes from the server (sales, stock, khata, forecasts, eligibility or a lending partner's offer), is formatted the same way everywhere, and is never animated on the offers screens.
4. **Saakh suggests; the merchant decides.** Anything Saakh drafts (a reorder, a khata reminder, a customer offer) is sent only after the merchant approves it. Loan offers are shown neutrally and never pushed.
5. **Motion explains, it doesn't decorate.** Animate to show change (a limit rising, a card arriving), never just to look busy.
6. **Works on a budget phone on patchy 4G.** Assume a low-end Android, a small screen and a slow network. Fast first load beats visual effects.
7. **Voice and tap are equal.** Anything a merchant can say, they can also tap, and the other way round.

---

## 2. Colour

### Tokens

| Token | Hex | Use |
| --- | --- | --- |
| `--saakh-navy` | `#002E6E` | Paytm navy. Headers, primary buttons, headings, title slides |
| `--saakh-cyan` | `#00B9F1` | Paytm cyan. Accent fills: progress bars, the saakh meter, highlights, focus glow, chart series 1 |
| `--saakh-cyan-tint` | `#E6F7FD` | Soft backgrounds for nudges and selected states |
| `--saakh-link` | `#0070A8` | Text links and focus rings (readable on white) |
| `--saakh-bg` | `#F4F7FB` | App background |
| `--saakh-surface` | `#FFFFFF` | Cards, sheets, tables |
| `--saakh-ink` | `#0B1A33` | Body text |
| `--saakh-muted` | `#4A5B75` | Secondary text, captions |
| `--saakh-border` | `#E3E8F0` | Dividers, card borders |
| `--saakh-success` | `#137A4B` | Repaid, on track, good |
| `--saakh-warning` | `#A15C00` | Needs attention, estimates |
| `--saakh-danger` | `#B42318` | Errors, overdue |

The navy and cyan follow Paytm's public brand palette. Use Paytm's logo only in the form the hackathon organisers supply.

### Contrast rules (checked against WCAG 2.2 AA)

| Pair | Ratio | Allowed? |
| --- | --- | --- |
| White on navy `#002E6E` | 13.0 : 1 | Yes, any size |
| Navy on cyan `#00B9F1` | 5.7 : 1 | Yes, any size |
| White on cyan | 2.3 : 1 | **Never** for text |
| Cyan text on white | 2.3 : 1 | **Never**; use `--saakh-link` instead |
| Link `#0070A8` on white | 5.4 : 1 | Yes |
| Success, warning, danger on white | 5.2–6.6 : 1 | Yes |
| Muted `#4A5B75` on white | 6.9 : 1 | Yes |

Never use colour alone to carry meaning: every status badge also has a word ("On track", "Needs attention").

### shadcn/ui theme (Tailwind v4, `app/globals.css`)

```css
:root {
  --background: #F4F7FB;
  --foreground: #0B1A33;
  --card: #FFFFFF;
  --card-foreground: #0B1A33;
  --popover: #FFFFFF;
  --popover-foreground: #0B1A33;
  --primary: #002E6E;
  --primary-foreground: #FFFFFF;
  --secondary: #E6F7FD;
  --secondary-foreground: #002E6E;
  --accent: #00B9F1;
  --accent-foreground: #002E6E;
  --muted: #EEF2F7;
  --muted-foreground: #4A5B75;
  --destructive: #B42318;
  --border: #E3E8F0;
  --input: #C2CCDA;
  --ring: #0070A8;
  --radius: 0.75rem;
  --chart-1: #00B9F1;
  --chart-2: #002E6E;
  --chart-3: #137A4B;
  --chart-4: #A15C00;
}
```

Dark mode: not needed for the merchant app. The ops console may add it later; if so, add a `.dark` block here first.

---

## 3. Typography

- **Latin:** Inter (400, 500, 600, 700).
- **Devanagari (Marathi, Hindi):** Noto Sans Devanagari (400, 600). Inter has no Devanagari, so always load both and list Inter first.
- Load with `next/font` (self-hosted, `display: swap`, subset to Latin and Devanagari).

| Role | Size / line height | Weight |
| --- | --- | --- |
| Display (limit, offer amount) | 32 / 38 | 700 |
| H1 (screen title) | 22 / 28 | 700 |
| H2 (card title) | 17 / 24 | 600 |
| Body | 15 / 22 | 400 |
| Small | 13 / 18 | 400–500 |
| Caption (minimum) | 12 / 16 | 500 |

Rules:
- Nothing under 12 px on merchant screens. Text must still work at 200% browser zoom.
- Rupees: always `Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 })` → ₹1,20,000. One shared `formatINR()` helper; never format by hand.
- Use Western digits in every language so amounts read the same for the merchant, the customer and Paytm staff.
- Use tabular numbers (`font-variant-numeric: tabular-nums`) in tables and offer comparisons.

---

## 4. Layout and spacing

- 4 px base grid. Use Tailwind's spacing scale only (no arbitrary pixel values).
- Merchant app: single column, `max-w-[480px]`, 16 px side padding, cards 12–16 px apart.
- Merchant app navigation: a bottom bar with four tabs: Home, Stock, Khata, Money. Device health and settings sit under the shop name in the header.
- Ops console: fluid, `max-w-[1280px]`, a side menu that stacks above content on phones, wide tables scroll inside their own box.
- Radius: 12 px for cards and buttons, 16 px for sheets, full for chips.
- Touch targets: at least 44 × 44 px; primary actions 48 px tall.
- The primary action sits in a sticky bottom bar on decision screens, within thumb reach.
- Elevation: one subtle shadow (`0 1px 2px rgb(11 26 51 / 0.08)`) for cards; no heavy shadows or gradients.

---

## 5. Components (shadcn/ui)

Use shadcn/ui for every standard control. Never hand-build something shadcn already has. Components live in `components/ui/` and are ours to edit; keep edits small and documented in a comment at the top of the file.

| Need | shadcn component | Rule |
| --- | --- | --- |
| Actions | `Button` | Variants: `default` (navy), `outline`, `secondary` (cyan tint), `accent` (cyan with navy text, add this variant), `destructive`, `ghost`. One `default` button per screen |
| Containers | `Card` | Title + one idea. No nested cards |
| Offer details, consent | `Sheet` (bottom) | Opens from the bottom on mobile; closes with swipe or a visible "Close" |
| Hand-off notice | `AlertDialog` | Only when leaving Saakh for a lending partner's journey: "You're continuing with [lender]. Saakh doesn't take part in the loan." |
| Progress, meters | `Progress` | Cyan fill on `--muted` track |
| Status | `Badge` | Text + colour, never colour alone |
| Feedback | `Sonner` toast | Short; announced to screen readers; never the only record of a money event |
| Loading | `Skeleton` | Match the final layout's shape; no spinners for content |
| Forms | `Form`, `Input`, `Label`, `Select` | Every input has a visible label |
| Console data | `Table`, `Tabs`, `Tooltip` | Tooltips only on the console, never on merchant screens |

### Saakh components (build once, reuse everywhere)

| Component | What it shows | Notes |
| --- | --- | --- |
| `SaakhMeter` | Semicircle meter, limit today, next level | Limit number uses CountUp on first view only |
| `LimitReasons` | 3 plain reasons with Strong / Estimate labels | Reasons come from the model's SHAP output, worded by templates |
| `GrowNudge` | "Take ₹X more a day → limit ₹Y" + progress | Always labelled "Estimate" |
| `EligibilityStatus` | "Eligible for up to ₹X" or "Not eligible yet", with the reason | Never the word "rejected" |
| `OfferCard` | Lender, amount, term, APR, repayment obligation, penal charges, Key Fact Statement link | All seven fields, always, in this order, for every lender |
| `OfferComparison` | Every matching offer as `OfferCard`s, then "Didn't match" lenders with the reason | One neutral order for everyone (lowest APR first); no "recommended" badge |
| `MorningBrief` | Today's 3–5 points as cards: yesterday's sales, low stock, money owed, festival ahead | Mirrors exactly what the Soundbox says |
| `BillReview` | Bill photo thumbnail, extracted line items to confirm, price-rise and missed-scheme flags | Unclear lines highlighted; nothing saves until "Confirm" |
| `StockList` | Items, quantity on hand, low-stock badges | Tabular numbers |
| `KhataEntry` | Customer, amount, date; by voice or tap | Shows the text back to confirm |
| `KhataReminder` | Preview of the WhatsApp reminder with a Paytm payment link | Sent only after "Send reminder" |
| `ReorderDraft` | Items, quantities in pack sizes, distributor, estimated total | "Send to distributor" only after review |
| `CashFlowCard` | Next 7 days: expected sales, known bills, tight days marked | Labelled "Forecast" |
| `FakePaymentAlert` | "No payment received for ₹X" with time and amount | Danger colour + icon + words; `aria-live="assertive"` |
| `CreditHealthCard` | Credit standing in words, and 2–3 things that improve it | No bureau jargon |
| `BorrowingCheck` | Warning when a new offer's repayment would take too much of daily income | Warning colour, plain words; shown on the offer card |
| `DeviceHealthCard` | Device status, last payment announced, fix steps | Voice steps first, then "Call me" |
| `ValueReport` | Digital sales through the device this month and its effect on eligibility | Monthly card |
| `HisaabCard`, `BenchmarkCard`, `WinBackCard`, `LoyaltyCard`, `CatalogItem`, `InsuranceNudge` | Roadmap features | Same card pattern: title, one fact, one action |
| `ConsentSheet` | What we read, why, how to revoke | Voice playback button for each line |
| `VoicePrompt` | Mic state: listening, heard your question, answering | `aria-live="polite"` |
| `SoundboxDisplay` | Emulated Soundbox screen and speaker state | Driven by the event store |
| `DemoChip` | Small "demo" label | On every value that came from fixtures |

---

## 6. Motion (React Bits + Motion)

React Bits components are installed through the shadcn CLI, so their source lands in our repo:

```bash
npx shadcn@latest add @react-bits/<ComponentName>-TS-TW
```

Check exact component names on reactbits.dev before installing. Approved uses:

| Effect | React Bits component (or Motion) | Where | Why |
| --- | --- | --- | --- |
| Number rises to its value | CountUp | Eligibility on the Money tab, money recovered from khata, console KPIs | Shows progress |
| Stock updates after a bill | AnimatedContent on the changed rows | Stock list after "Confirm" | Shows what the photo changed |
| Cards arrive in order | AnimatedContent / FadeContent | Home cards, console panels | Guides the eye top to bottom |
| One headline reveal | BlurText or SplitText | Console header or a pitch landing page only | One moment of polish; never on merchant decision screens |
| Sheet and dialog transitions | shadcn defaults | Everywhere | Consistent |
| New tier reached | Motion: a short badge scale (≤ 300 ms) | Home, when eligibility moves up | Celebrates progress |

Rules:
- Durations 150–300 ms, ease-out. Nothing loops on merchant screens.
- **Never animate offer amounts, APRs or repayment figures** on the offers screens or the hand-off notice. Those numbers are static.
- No WebGL or heavy backgrounds (Aurora, particles, 3D) in the merchant app; they cost battery and load time.
- Respect `prefers-reduced-motion`: every animated component gets a static fallback (Motion's `useReducedMotion`, or a CSS media query).
- Animation never delays an action: buttons work before an entrance animation finishes.

---

## 7. State management (Zustand)

The server is the source of truth for anything involving money. Zustand holds what the server returned and UI state; it never calculates amounts.

| Store | Holds | Notes |
| --- | --- | --- |
| `useSessionStore` | merchant id, language, consent status, demo mode | Language and demo mode persisted with `persist` middleware |
| `useShopStore` | stock, bills awaiting review, khata entries and reminders, reorder drafts, today's hisaab | Filled from the API; drafts change state only after the server confirms a send |
| `useMoneyStore` | cash-flow forecast, eligibility, reasons, nudge, credit health, borrowing check | Read-only in components |
| `useAlertsStore` | fake-payment alerts, device health, nudges | Fake-payment alerts are never dismissed automatically |
| `useOffersStore` | matching offers, unmatched lenders with reasons, selected offer, hand-off status (`idle` → `viewing` → `handed_off`) | Offer data is read-only; filled from `GET /offers` |
| `useEventStore` | live Soundbox and WhatsApp events from server-sent events | Keeps the last 50 events; drives `SoundboxDisplay` |
| `useConsoleStore` | console filters, selected merchant | Console only |

Rules:
- One store per domain, in `stores/`. Actions are verbs (`acceptOffer`, `snoozeOffer`).
- Select narrowly: `useMoneyStore((s) => s.eligibility)`, never the whole store, to avoid re-renders.
- Never put amounts, account details or tokens in `persist` or `localStorage`.
- No optimistic updates for eligibility or offers; show a skeleton until the server answers.
- Reset all stores from `/status` → Reset demo data.

---

## 8. Copy and voice

- Second person, present tense, spoken style. Merchant screens: sentences of 12 words or fewer.
- Lead with where they stand, then the next step: "You're eligible for up to ₹35,000. Take ₹200 more a day on Paytm to reach ₹60,000."
- Say: khata, udhaar, hisaab, stock, scheme, saakh, eligible, not eligible yet, offer, lending partner, higher offers.
- Don't say on merchant screens: rejected, underwriting, exposure, pre-approved (unless the lender says so), "best offer".
- Every offer shows the same seven facts (see `OfferCard`), including the APR and the lender's name. Never hide costs below the fold.
- Estimates are labelled "Estimate" (leakage, the grow nudge).
- Errors say what happened and what to do next: "We couldn't load your offers. Try again in a minute."
- Button labels: "Confirm", "Send reminder", "Send to distributor", "See offers", "Continue with [lender]", "Not now", "How do I reach higher offers?".
- All strings live in `i18n/{mr,hi,en,kn,ta}.json`. No hard-coded text in components.
- Write the English first, then have the Marathi and Hindi checked by a native speaker; machine translation is a draft only.

---

## 9. Accessibility

- Target WCAG 2.2 AA on every screen.
- Use semantic HTML: real `<button>`, `<a href>`, `<label>`, headings in order. shadcn's Radix base handles focus trapping and keyboard support; keep it intact.
- Focus ring: 2 px `--saakh-link` with a 2 px offset, always visible on keyboard focus.
- Live updates (Soundbox speech, accepted offers, toasts) use `aria-live="polite"`.
- Every icon-only button has an `aria-label`. Decorative SVGs get `aria-hidden="true"`.
- Voice output always has an on-screen text equivalent, and the other way round.

---

## 10. Modern Web Guidance and performance

We use Google's **Modern Web Guidance** skill so our coding agent writes current, browser-compatible web code.

```bash
npx modern-web-guidance@latest install      # accept the defaults
```

- Our Baseline target is **Baseline Widely available** (features interoperable across browsers for at least 30 months). It is set in `AGENTS.md`; don't use a newer feature unless `AGENTS.md` is updated.
- Ask the agent to `search` and `retrieve` the relevant guide before building images, forms, dialogs or anything performance-sensitive.

### Core Web Vitals budget (mobile, Lighthouse and field data)

| Metric | Budget |
| --- | --- |
| Largest Contentful Paint (LCP) | ≤ 2.5 s |
| Interaction to Next Paint (INP) | ≤ 200 ms |
| Cumulative Layout Shift (CLS) | ≤ 0.1 |
| Lighthouse mobile performance | ≥ 90 |
| JavaScript per merchant route | ≤ 170 KB gzipped |

Practices:
- The LCP element (usually the saakh meter or header) renders from the server; give an LCP image `fetchpriority="high"` and never `loading="lazy"`.
- Reserve space for everything that loads late (skeletons, fixed image sizes) so nothing shifts.
- Split long tasks and yield to the main thread (`scheduler.yield()` where supported) so taps stay responsive.
- Use `content-visibility: auto` with `contain-intrinsic-size` only for long, offscreen console sections.
- Prefer native platform features (`<dialog>`, popover, CSS container queries) when shadcn doesn't already cover the need.
- Load React Bits and Motion components only on the routes that use them (dynamic import).

---

## 11. Screen specs

| Screen | Order of content | Primary action |
| --- | --- | --- |
| Home | Greeting + shop → `FakePaymentAlert` (if any) → `MorningBrief` → today's top cards (bill to review, money owed, reorder draft, tight week) → loan module card ("Eligible for up to ₹X · N offers") | Open the top card |
| Bill review | `BillReview` → changed stock rows | Confirm |
| Stock | `StockList`, low-stock first → "Add a bill" | Add a bill (camera) |
| Khata | Total owed → customers, oldest first → `KhataEntry` (mic) → `KhataReminder` | Send reminder |
| Reorder | `ReorderDraft` for the next festival → distributor | Send to distributor |
| Money | `CashFlowCard` → `SaakhMeter` (eligibility) → `LimitReasons` → `GrowNudge` → `CreditHealthCard` | See offers |
| Device | `DeviceHealthCard` → `ValueReport` | Fix now |
| Offers | `EligibilityStatus` → `OfferComparison` (matching offers with `BorrowingCheck` where it applies, then lenders that didn't match) → `GrowNudge` | Open an offer |
| Offer detail | `OfferCard` in full + KFS link → sticky bar | Continue with [lender] |
| Hand-off | `AlertDialog`: "You're continuing with [lender]'s own journey" | Continue |
| Not eligible yet | Reason in plain words → what to do → when Saakh checks again | Turn on alerts |
| Consent | `ConsentSheet` with voice playback | I agree |
| Soundbox | `SoundboxDisplay`, transcript, event log | (spoken) |
| WhatsApp sim | Chat thread, voice notes with transcripts, eligibility reply, offers link | See offers |
| Ops console | KPI row (merchant health, khata money recovered, bill alerts, devices revived, offers handed off) → by segment table → needs-a-person list (device win-back, fake-payment reports, questions) → AI safety panel (LiteLLM guardrail blocks, eval pass rate) | Open case |

---

## 12. Before you merge a UI change

- [ ] Uses tokens from section 2 and shadcn components from section 5; no new colours or one-off components.
- [ ] Every rupee value uses `formatINR()` and comes from the API.
- [ ] Contrast pairs follow section 2; status never relies on colour alone.
- [ ] Works at 360 px wide and at 200% zoom.
- [ ] Animations respect reduced motion and don't touch Offer-screen numbers.
- [ ] Strings are in `i18n/`, with Marathi and Hindi present.
- [ ] Lighthouse mobile ≥ 90 and no new CLS.
- [ ] Zustand: narrow selectors, no amounts persisted.
