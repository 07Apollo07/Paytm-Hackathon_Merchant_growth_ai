# Hackathon Project — Tasks & Workflow

## Phase 1: Design First (before any pages or code)

### 1a. Theme - use Taste and frontend design skills (no code, just design decisions)
- [ ] Define color palette (primary, secondary, accent, neutral, surface, error, success)
- [ ] Define typography (font families, heading scale, body scale, line heights)
- [ ] Define spacing scale (xs, sm, md, lg, xl, xxl)
- [ ] Define border-radius and shadow tokens
- [ ] Define dark-mode variants (if applicable)

### 1b. Design Principles (use google web principles)
- [ ] Accessibility first (contrast ratios, keyboard navigation, screen-reader friendly)
- [ ] Responsive/mobile-first (breakpoints: mobile, tablet, desktop)
- [ ] Consistency (reusable components, consistent spacing/type/color)
- [ ] Performance (lightweight components, minimal dependencies)
- [ ] Clarity (clear hierarchy, scannable layout, obvious actions)

### 1c. Best Practices (Define architecture based on the framework)
- [ ] Component-driven architecture (build once, reuse everywhere)
- [ ] Semantic HTML
- [ ] CSS variables / design tokens for theme values
- [ ] Accessible focus states and ARIA labels
- [ ] Error and loading states on every interactive page

---

## Phase 2: Skills Setup

### 2a. Taste Skill (design-taste-frontend)
**What it does:** Art-direction rules distilled from 247 curated gallery sites (One Page Love, Awwwards). Gives agents design references, imagery, layout rules, then checks the finished website at desktop & mobile sizes via browser snapshot.
- [ ] Install (pick one):
  - `epx add Leonxlnx/taste-skill/design-taste-frontend` — live symlink from GitHub (auto-updates on `git pull`)
  - `npx skills add Leonxlnx/taste-skill/design-taste-frontend` — from skills.sh registry (versioned, `npx skills update` to refresh)
  - Manual: `git clone https://github.com/Leonxlnx/taste-skill && cd taste-skill && ./install.sh`
- [ ] Verify: `ls ~/.claude/skills/design-taste-frontend` (symlink/dir exists)

### 2b. Frontend Design Skills (Anthropic official)
**What it does:** Aesthetic taste, component patterns, motion, accessibility guidelines from Anthropic's own design team. Covers premium UI generation, redesign audits, GSAP motion, Stitch design systems, minimalist & brutalist visual modes.
- [ ] Install: `claude plugin marketplace add anthropics/claude-code && claude plugin install frontend-design@anthropics`
  - Alt (works in Codex/Copilot): `npx skills add anthropics/claude-code/plugins/frontend-design/skills/frontend-design`
- [ ] Verify: `claude plugin list | grep frontend-design`

### 2c. Google Modern Web Guidance (MWG)
**What it does:** 102 up-to-date web platform guides (HTML `<dialog>`, `<popover>`, CSS container queries, cascade layers, `@starting-style`, View Transitions, Invoker Commands, a11y, perf, PWA). Steers agents away from legacy patterns toward modern browser-native solutions. Auto-updates with Chrome releases.
- [ ] Install (recommended CLI): `npx modern-web-guidance@latest install`
  - Agent-specific variants:
    - Claude Code: `claude plugin marketplace add GoogleChrome/modern-web-guidance && claude plugin install modern-web-guidance@googlechrome`
    - Codex: `codex plugin marketplace add GoogleChrome/modern-web-guidance && codex plugin add modern-web-guidance@googlechrome`
    - Copilot CLI: `/plugin marketplace add GoogleChrome/modern-web-guidance && /plugin install modern-web-guidance@googlechrome`
    - Generic: `npx skills add GoogleChrome/modern-web-guidance`
- [ ] Verify: `npx modern-web-guidance@latest search "animate dialog backdrop"` returns JSON guides

### 2d. Superpower Skills (obra/superpowers — original)
**What it does:** 15 methodology skills that formalise a prescriptive engineering workflow:  
`using-superpowers` → `brainstorming` → `writing-plans` → `subagent-driven-development` / `dispatching-parallel-agents` → `test-driven-development` → `systematic-debugging` → `verification-before-completion` → `requesting-code-review` → `finishing-a-development-branch` → `writing-skills` + `using-git-worktrees`, `executing-plans`, `receiving-code-review`, `diagnosing-superpowers`. Works with any agent that supports skills (Claude Code, Codex, Copilot, etc.).
- [ ] Install (pick one):
  - `npx skills add obra/superpowers` — installs all 15 skills from skills.sh registry
  - `npx skills add obra/superpowers/using-superpowers` — installs only the entry skill (loads others on demand)
  - Manual: `git clone https://github.com/obra/superpowers && npx skills add ./superpowers` (local path)
- [ ] Verify: `npx skills list | grep superpowers` shows 15 skills loaded

### 2e. Git Worktrees (Isolated Agent Workspaces)
**What it does:** Lets you run **multiple AI agents in parallel** — each gets its own working directory with a different branch, while sharing the same Git history. No more waiting for one agent to finish before starting the next.
- [ ] Core commands:
  - `git worktree add ../myapp-auth -b feat/auth main` — create worktree for feature
  - `git worktree list` — show all active worktrees
  - `git worktree remove ../myapp-auth` — cleanup when done
  - `git worktree prune` — clean stale metadata
- [ ] Hackathon layout (run 4 agents simultaneously):
  ```
  myapp/                    → You (coord/integrate)
  myapp-auth/               → Agent 1: OAuth flow
  myapp-api/                → Agent 2: Backend endpoints
  myapp-dashboard/          → Agent 3: Frontend components
  myapp-hotfix/             → Agent 4: Production bug
  ```
- [ ] Agent integration:
  - **Claude Code**: `isolate_session` or `create_session` with `worktree: true`
  - **Superpower skill**: `using-git-worktrees` skill auto-manages worktrees
  - **Copilot**: Native worktree isolation in Agent Host
  - **Automation**: `starttask` (agentyard-cli) or `parsec start` (git-parsec) launch agent + worktree in one command
- [ ] Best practices:
  - Name worktrees after branch: `../myapp-feat-auth` for `feat/auth`
  - Copy `.env` and install deps in each worktree
  - Lock active: `git worktree lock ../myapp-auth --reason "Agent working"`
  - Cleanup: `git worktree remove --force ../myapp-auth` after merge
- [ ] Verify: `git worktree list` shows all 4+ worktrees clean

### 2f. Skill Validation (run once after all installs)
- [ ] Run each skill's self-test / search command to confirm they're active
- [ ] Pin versions in `package.json` → `devDependencies` for reproducibility

---

## Phase 3: Page & Content Finalization

- [ ] Finalize list of pages (e.g. Landing, Login/Signup, Dashboard, Profile, Settings, etc.)
- [ ] Finalize contents of each page (copy, images, icons, data to display)
- [ ] Sign off on page contents before moving to Figma

---

## Phase 4: Figma Design (via MCP)

- [ ] Build screens in Figma using MCP
- [ ] Iterate on designs
- [ ] When you say "this looks good," update the design tokens and specs in this file
- [ ] Lock the final designs before implementation

---

## Phase 5: Implementation

- [ ] Build pages from finalized Figma designs
- [ ] Apply theme tokens consistently
- [ ] Verify accessibility, responsiveness, and performance on every page

---

## Notes

- Order matters: Theme → Design Principles → Best Practices → Skills → Page Finalization → Figma → Code.
- On every Figma iteration, once you approve ("this looks good"), record the approved specs here so the implementation matches exactly.
- This file is the single source of truth for what "done" looks like at each stage.
