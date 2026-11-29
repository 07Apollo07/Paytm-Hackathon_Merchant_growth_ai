# AGENTS.md — Paytm Saakh

Project instructions live in `CLAUDE.md`; design rules live in `DESIGN.md`. Read both before changing code.

## Web platform target

- Baseline target: **Baseline Widely available** (features interoperable across major browsers for at least 30 months).
- Use Google's Modern Web Guidance skill (`npx modern-web-guidance@latest install`). Before building images, forms, dialogs, lists or anything performance-sensitive, `search` and `retrieve` the relevant guide and follow it.
- Do not use a web feature outside this Baseline target unless this file is updated first, with the reason.

## Quality bar

- Core Web Vitals (mobile): LCP ≤ 2.5 s, INP ≤ 200 ms, CLS ≤ 0.1. Lighthouse mobile performance ≥ 90 on `/app`.
- WCAG 2.2 AA on every screen.
