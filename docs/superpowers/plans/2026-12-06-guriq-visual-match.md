# GURIQ Visual Match Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the GURIQ landing page and all authenticated app pages so each renders pixel-faithful to its reference image in `frontend/reference-images/`, while preserving existing auth, API, and routing.

**Architecture:** Two layers. (1) **Shared app chrome** — a forest-green sidebar + landscape-banner header + mobile nav that every authenticated page composes; build it once, reuse everywhere. (2) **Per-page layout** — each route's content reconstructed to its reference. All illustration/landscape art is served as static image assets cropped from the reference PDF; the existing `LandscapeBackground` SVG is retired in favor of real assets so colors and composition match the source.

**Tech Stack:** Next.js 16 App Router, React 19, TypeScript, Tailwind (existing `tokens.css` design tokens: `--color-forest-green`, `--color-emerald`, `--color-deep-forest`, `--color-warm-ivory`), `lucide-react` icons, `framer-motion` (existing `Reveal`), Playwright + pixelmatch for verification.

**Spec:** The 5 reference images in `frontend/reference-images/` (authoritative, original). Map each to its route:
- `guriq-landing-reference.png` / `page_1.png` → `/` (Landing)
- `page_2.png` → top = `/progress` ("Your Progress"), bottom = `/nova`
- `page_3.png` → top = `/content/skills` ("Library"), bottom = `/missions`
- `page_4.png` → top = `/roadmap` ("My Roadmap"), bottom = `/dashboard` ("Good evening")

## Global Constraints

- Do NOT stop/modify Docker containers or the Supoclip project. Backend stays on port 8000, frontend dev server on 3004.
- Do NOT commit, push, or deploy. Each task ends with a local `git add`/`commit` on `master` only when the user later approves committing; default: leave changes in the working tree.
- Preserve all existing uncommitted changes. Never `git reset`/`clean`.
- Keep all existing API calls, auth (`useAuth`/`ProtectedRoute`), and routing intact — visual work is layout/presentation only. Data-driven values (XP, streak, skills %) may fall back to the reference's shown numbers when the backend returns no row (current user has no data).
- Reference colors: forest-green `#14211A` sidebar, emerald `#087A63` accents, warm-ivory `#F4F6F2` page bg. Headings use the display font (Space Grotesk, `.font-display`).
- The reference design uses **illustrated characters + fantasy landscapes**, not the current SVG landscape. Use the cropped PNG assets from Task 1 everywhere a landscape/character appears.

## Review Focus

1. **No data:** a fresh user has null progress/missions/roadmap. Every page must still render the full reference layout using the reference's sample numbers (68%, 1250 XP, 5 Day, skills 78/72/71/65/74) as fallbacks — a blank or error page is a failure. Owning task: each page task asserts the page contains its fallback stat values.
2. **Assets missing / slow:** if a cropped PNG 404s, the layout must not collapse (background image fails gracefully to a solid forest/ivory color, `min-h` preserved). Owning task: Task 1 asset test asserts each asset file exists and is >0 bytes; page tasks keep `min-height`/`aspect-ratio` so a missing image can't zero out a card.
3. **Responsive break:** at 375px and 768px the desktop sidebar/landscape header must be replaced by the mobile nav (bottom bar + drawer) and the hero must stack. Owning task: Task 2 asserts mobile nav renders and sidebar is hidden at 375px.
4. **Active-state nav:** the sidebar item and stepper for the current route must be visually highlighted (emerald pill / active node). Owning task: Task 2 asserts the active class is present on the current path.
5. **Auth regression:** a public route (`/`, `/login`, `/signup`) must render with public chrome (no sidebar), and an app route must still gate on `ProtectedRoute`. Owning task: Task 2 asserts app shell behavior unchanged.

---

### Task 1: Extract illustration assets from the reference PDF

**Files:**
- Create: `frontend/public/assets/hero-character.png`, `hero-landscape.png`, `challenge-climber.png`, `nova-portrait.png`, `section-landscape.png`, `journey-landscape.png`
- Create: `frontend/scripts/extract-assets.py` (one-off, run with `python`)

**Interfaces:**
- Produces: static image files under `frontend/public/assets/` referenced by later tasks as `/assets/<name>.png`. A task that renders an asset uses `<img src="/assets/hero-character.png" />` or `style={{ backgroundImage: "url(/assets/hero-landscape.png)" }}`.

- [ ] **Step 1: Write the extraction script**

`frontend/scripts/extract_assets.py` crops named regions out of `frontend/reference-images/page_1.png` (1275×1650) into `frontend/public/assets/`. Each crop is a named region; the script is the single source of truth for coordinates. Signature:

```python
# frontend/scripts/extract_assets.py  (run: python frontend/scripts/extract_assets.py)
CROPS = {
  "hero-landscape":    (500, 90, 1220, 480),    # right-side fantasy mountains + crystal
  "hero-character":    (650, 110, 1180, 560),   # elf character over the landscape
  "challenge-climber": (560, 640, 820, 830),    # small climber on a peak
  "section-landscape": (820, 650, 1180, 830),   # wide forest band for solution/CTA
  "nova-portrait":     (560, 1080, 840, 1360),  # Nova character portrait (Meet Nova)
  "journey-landscape": (520, 1380, 1200, 1620)  # final CTA mountains
}
# for name,(x0,y0,x1,y1) in CROPS.items(): save img.crop((x0,y0,x1,y1)) resized to a
# clean output width (hero/character -> 1200px wide; landscapes -> 1600px wide) as
# frontend/public/assets/<name>.png
```

Coordinates are starting estimates; **verify by opening each saved crop** and adjust the tuple until the crop tightly frames the intended art (the script prints the saved size so a mis-crop is obvious). This step's "done" = all 6 PNGs exist and each visually contains its target.

- [ ] **Step 2: Run it and verify**

Run: `python frontend/scripts/extract_assets.py` then `ls -la frontend/public/assets/`
Expected: 6 PNG files, each non-trivial size; spot-check each opens and shows the right art.

- [ ] **Step 3: Add a self-check that the assets exist**

Create `frontend/tests/assets.test.mjs`:
```js
import { readFileSync } from "fs";
import * as path from "path";
const names = ["hero-character","hero-landscape","challenge-climber","nova-portrait","section-landscape","journey-landscape"];
for (const n of names) {
  const p = path.join(process.cwd(), "public/assets", `${n}.png`);
  const buf = readFileSync(p);
  console.assert(buf.length > 5000, `${n}.png too small`);
}
console.log("asset check ok");
```
Run: `cd frontend && node tests/assets.test.mjs`
Expected: `asset check ok`.

- [ ] **Step 4: Commit**

```bash
git add frontend/public/assets frontend/scripts/extract-assets.py frontend/tests/assets.test.mjs
git commit -m "feat(landing): extract GURIQ illustration assets from reference PDF"
```

---

### Task 2: Rebuild shared app chrome (sidebar + header + mobile nav)

The chrome appears in every app reference and is reused by all app pages. Build it once.

**Files:**
- Modify: `frontend/src/components/layout/sidebar.tsx` (full rewrite of presentation, keep `useAuth`/`logout` wiring)
- Modify: `frontend/src/components/layout/header.tsx` (add landscape-banner header, search, bell+badge, avatar)
- Modify: `frontend/src/components/brand.tsx` (mountain GURIQ logo + optional "Grow. Learn. Achieve." tagline)
- Modify: `frontend/src/components/layout/app-shell.tsx` (compose the new chrome; keep `PUBLIC_ROUTES` logic)
- Modify: `frontend/src/components/layout/mobile-nav.tsx` (bottom tab bar + drawer, forest theme)

**Interfaces:**
- `Sidebar` exposes the forest nav: item list `[{href,label,icon}]` = Dashboard `/dashboard` (LayoutDashboard), My Roadmap `/roadmap` (Compass), Missions `/missions` (ListTodo), Library `/content/skills` (BookOpen), Nova `/nova` (Sparkles), Progress `/progress` (BarChart3), Settings `/settings` (Settings), Help & Support `/help` (HelpCircle). Active item gets an emerald pill (`bg-primary/15 text-emerald`) + a right-edge accent. Bottom: a rounded card with a mountain background (`/assets/hero-landscape.png` tinted dark) + a quote line; quote is fixed copy "Small steps. Big changes."
- `Header` renders: left = GURIQ mountain mark + page title; a search input (placeholder "Search your progress, skills, or achievements..."); right = bell with a red count badge, user avatar circle (`getInitials(user?.email)`) + chevron opening the existing user menu. Background = a light landscape banner (`/assets/section-landscape.png` at low opacity behind a `bg-white/80` glass bar).
- `AppShell` unchanged in public-route behavior: `/`, `/login`, `/signup` render `<>{children}</>` with no sidebar.

- [ ] **Step 1: Rewrite `brand.tsx` GuriqLogo to match the reference mark**

Signature stays `GuriqLogo({ className, showWordmark = true })`. Replace the lucide Compass tile with an inline mountain-range SVG (overlapping peaks, forest-green fill + emerald crest line) sized `h-9 w-9`, and the wordmark in `.font-display text-lg font-bold tracking-tight text-deep-forest` "GURIQ". Add an optional `showTagline?: boolean` prop that renders "Grow. Learn. Achieve." in `text-[11px] text-secondary` under the wordmark.

- [ ] **Step 2: Rewrite `sidebar.tsx` presentation**

Keep the `useAuth`/`logout` structure but restyle to the reference: `lg:w-[260px]`, `bg-forest-green` (not `bg-background-dark`), brand block with `GuriqLogo` + "GURIQ" + tagline. Flatten to a single list (drop the "Your Journey"/"You" group labels; the reference shows one continuous rail). Active item: `bg-primary/15 text-emerald rounded-xl` with a 3px emerald left accent. After the list, the mountain quote card: `<div className="mt-6 rounded-2xl overflow-hidden relative p-4">` with `style={{backgroundImage:"url(/assets/hero-landscape.png)"}}` + dark gradient overlay + the fixed quote "Small steps. Big changes." Log-out button below.

- [ ] **Step 3: Rewrite `header.tsx` with the landscape banner**

Replace the flat forest header with a light header: `sticky top-0 z-30`, inner bar `bg-white/80 backdrop-blur` with a decorative landscape strip behind the title row (`<div className="absolute inset-0 -z-10" style={{backgroundImage:"url(/assets/section-landscape.png)", opacity:0.5}}/>`). Layout: [mobile menu btn] [GuriqLogo (hidden sm:flex) + page title] [search input, flex-1, max-w-md] [bell+badge] [avatar+menu]. Search input: `rounded-full border border-slate-200 bg-white/90 pl-10` with a `Search` icon. Keep the existing notifications + user-menu dropdown state and links (`/profile`, `/settings`, logout) — only re-style to light theme.

- [ ] **Step 4: Theme `mobile-nav.tsx` to forest and add landscape**

Bottom bar: `bg-forest-green` with emerald active icons. Drawer: `bg-background-dark`. No new links — keep the existing 4-tab bottom bar + drawer.

- [ ] **Step 5: Verify with Playwright (desktop + mobile)**

Run: `cd frontend && PLAYWRIGHT_BASE_URL=http://localhost:3004 npx playwright test tests/visual/visual-capture.spec.ts --project=chromium-auth -g "Viewport: desktop-1440.*dashboard" "Viewport: mobile-375.*dashboard"`
Assert in the captured screenshots (use a short script):
```python
from PIL import Image; import numpy as np
d = np.array(Image.open("frontend/visual-test-results/desktop-1440/dashboard-viewport.png"))
assert abs(int(d[450,120][0]) - 0x14) < 40, "sidebar not forest-green"
m = np.array(Image.open("frontend/visual-test-results/mobile-375/dashboard-viewport.png"))
print("mobile h,w =", m.shape)  # bottom bar region must differ from page background
```
Expected: forest sidebar confirmed at desktop; bottom bar confirmed at mobile.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/layout frontend/src/components/brand.tsx
git commit -m "feat(chrome): rebuild forest sidebar + landscape header to match reference"
```

---

### Task 3: Landing page — hero + full section stack

**Files:**
- Modify: `frontend/src/app/page.tsx` (section order to match reference)
- Modify: `frontend/src/components/landing/public-nav.tsx` (transparent-over-hero variant)
- Rewrite: `frontend/src/components/landing/hero.tsx`
- Rewrite: `frontend/src/components/landing/challenge-section.tsx`
- Rewrite: `frontend/src/components/landing/solution-section.tsx`
- Rewrite: `frontend/src/components/landing/how-it-works.tsx`
- Rewrite: `frontend/src/components/landing/nova-section.tsx`
- Rewrite: `frontend/src/components/landing/product-section.tsx`
- Rewrite: `frontend/src/components/landing/final-cta.tsx`
- Modify: `frontend/src/components/landing/site-footer.tsx`

**Interfaces:**
- Section order in `page.tsx`: `Hero → ChallengeSection → SolutionSection → HowItWorks → NovaSection → ProductSection → FinalCta → SiteFooter` (reference shows exactly this flow).
- All section art uses Task 1 assets. Hero right column layers `/assets/hero-landscape.png` (background) + `/assets/hero-character.png` (front). "Watch Intro" button gets a `Play` icon in a circle.

Reference copy (verbatim, use exactly):
- Hero eyebrow: "YOUR PERSONAL GROWTH OPERATING SYSTEM —"
- Hero H1: "No matter where you are — GURIQ knows the way." (GURIQ in emerald)
- Hero sub: "Turn your dreams into a clear plan, build real skills, and make measurable progress — with the power of AI."
- Hero buttons: "Get Started Free" (→, to /signup), "Watch Intro" (play icon)
- Hero chips: "Find Your Direction", "Build Your Plan", "Take Action", "Grow & Thrive"
- Challenge: label "THE CHALLENGE", H2 "Feeling lost?", body "You're not alone. Many young people feel confused, overwhelmed, or stuck at some point.", bullets: "Not sure what career or skill to pursue", "Have goals but no clear plan", "Struggle with consistency and motivation"
- Solution: label "THE GURIQ SOLUTION", H2 "Your complete growth system.", body "GURIQ combines AI guidance, structured roadmaps, and actionable missions — all in one place.", chips: "AI Companion (Nova)", "Personalized Roadmaps", "Learning Library", "Missions", "Progress & Achievements", "Weekly Reviews"; button "Discover GURIQ"
- How it works: label "HOW IT WORKS", H2 "A simple cycle. A powerful journey.", steps: "1. Discover — Understand your current situation", "2. Plan — Get a personalized roadmap", "3. Act — Complete missions and learn", "4. Grow — Track progress and reach your goals"
- Nova: label "MEET NOVA", H2 "Your AI Growth Partner", body "Nova understands your goals, asks the right questions, and helps you stay on track — every step of the way.", bullets: "Get personalized advice", "Break down big goals", "Stay motivated", "Never feel alone"; button "Chat with Nova"
- Product: label "POWERFUL FEATURES", H2 "Everything you need to grow — in one place.", tiles: "Roadmaps", "Missions", "Library", "Progress", "Weekly Reviews"
- Final CTA: H2 "Your journey starts here.", sub "Build skills. Chase your goals. Become the best version of yourself.", button "Get Started Free"
- Footer: GURIQ + "Grow. Learn. Achieve." + "Quiet Momentum. Lasting Change."

- [ ] **Step 1: Rewrite `hero.tsx`**

Two-column `lg:grid-cols-[1.1fr_1fr]` on a `bg-forest-green` full-bleed hero. Left: eyebrow, H1 (emerald "GURIQ"), sub, button row, 4-chip row. Right: `relative aspect-[4/5]` container — `hero-landscape` as background, `hero-character` layered in front, soft drop shadow. `LandscapeBackground` SVG is removed. Keep the `useAuth` "authenticated → Open Dashboard" behavior on the primary CTA.

- [ ] **Step 2: Rewrite `public-nav.tsx`**

Transparent variant only (nav sits over the dark hero): left `GuriqLogo` (white mark + white "GURIQ"), center links Home/Features(#product)/How It Works(#how-it-works)/About, right "Sign In" (ghost) + "Get Started →" (emerald pill). `text-on-dark` for link colors.

- [ ] **Step 3: Rewrite the five section components**

Each is a `<section className="px-4 py-16 sm:px-6">` with a centered `max-w-5xl`. Follow the verbatim copy above. Challenge = 2-col (text + `challenge-climber` thumb). Solution = text + 2×3 chip grid + `Discover GURIQ` button + `section-landscape` thumb. HowItWorks = 4 inline step cards with `ArrowRight` connectors. Nova = `nova-portrait` left + copy/checklist/button right. Product = 5 icon tiles in a row. Use `Reveal` for entrance animation (existing component).

- [ ] **Step 4: Rewrite `final-cta.tsx` + `site-footer.tsx`**

Final CTA: full-bleed `journey-landscape` background + centered H2/sub/button. Footer: `bg-forest-green`, `GuriqLogo` + "Grow. Learn. Achieve." left, "Quiet Momentum. Lasting Change." right.

- [ ] **Step 5: Set `page.tsx` section order**

As in Interfaces. No data fetch on landing (public page).

- [ ] **Step 6: Verify against the original reference (not regenerated)**

```bash
cd frontend && PLAYWRIGHT_BASE_URL=http://localhost:3004 npx playwright test tests/visual/visual-capture.spec.ts --project=visual-chromium -g "Viewport: desktop-1440.*landing"
cd /c/Users/bhave/GURIQ && python - <<'PY'
from PIL import Image; import numpy as np
cur = np.array(Image.open("frontend/visual-test-results/desktop-1440/landing-viewport.png"))
ref = np.array(Image.open("frontend/reference-images/page_1.png").resize((cur.shape[1], cur.shape[0]), Image.LANCZOS))
diff = np.mean(np.abs(cur.astype(int)-ref.astype(int)))
print(f"landing hero mean abs diff: {diff:.1f}")
PY
```
Assert: hero-region mean abs diff < 40. Then visually diff side-by-side; iterate on spacing/typography until the hero matches. Confirm sections render in reference order and every asset loaded (no 404s in console).

- [ ] **Step 7: Responsive check**

Capture landing at `tablet-768` and `mobile-375`; assert hero stacks to single column and nav collapses to a menu button.

- [ ] **Step 8: Commit**

```bash
git add frontend/src/app/page.tsx frontend/src/components/landing
git commit -m "feat(landing): reconstruct hero and section stack to match reference"
```

---

### Task 4: Dashboard page

**Files:**
- Rewrite: `frontend/src/app/dashboard/page.tsx`

**Interfaces:**
- Composes the Task 2 chrome (app route in `AppShell`). Keep the existing `Promise.all` data fetch (`getProfile`, `getRoadmap`, `getTodaysMissions`, `getUserProgress`, `getUserAchievements`) and the `ProtectedRoute` wrapper — only the JSX/markup changes.
- Fallback data model (used when a field is null): `score=68, xp=1250, level=1, streak=5, achievements=12, mission="Master Your Focus"`, subtitle "Learn the focus techniques and complete the practice exercise."
- Uses `RoadmapStepper` from `frontend/src/components/roadmap/stepper.tsx` (Task 8 defines it; if dashboard is executed first, create it here).

Reference layout (page_4 bottom):
- Top: "Good evening, {name}." + "You're making great progress. Keep going!" + a `You're 68% through your current roadmap!` pill on the right.
- "Your Growth Roadmap" card: 5-node `RoadmapStepper` (Starting Point / Core Skills / Milestones / Projects / Mastery), active = Milestones, plus a "Next Milestone: Advanced Learner →" link.
- "Today's Mission" card: "Master Your Focus", meta "~15 min · Focus Skill", "Start Mission" button, landscape thumbnail.
- Row: "Your Skills" (bars: Critical Thinking 78%, Communication 62%, Problem Solving 49%), "Recent Achievements" (Quick Learner, "Complete 3 missions in a row", +100 XP), "Weekly Reflection" ("Take a moment to reflect on your growth this week." + "3/5 Missions Completed").
- Right rail: Nova card (avatar, "You're on the right track, {name}..." + quick actions "Show my roadmap", "What can I learn next?", "Track my progress").

- [ ] **Step 1: Rebuild `dashboard/page.tsx` JSX**

Replace the current card stack with the reference composition. Keep all `useState`/`load()` data logic. Define `const fb = {score:68,xp:1250,level:1,streak:5,achievements:12}` and read `progress?.xp ?? fb.xp` etc. Add a "Today's Mission" card and the 3-card bottom row.

- [ ] **Step 2: Add the right-rail Nova card + use RoadmapStepper**

Local `NovaRail({name})` using `NovaMascot` + the fixed quick-action rows. Import `RoadmapStepper` for the growth-roadmap card. No new API.

- [ ] **Step 3: Verify**

```bash
cd frontend && PLAYWRIGHT_BASE_URL=http://localhost:3004 npx playwright test tests/visual/visual-capture.spec.ts --project=chromium-auth -g "Viewport: desktop-1440.*dashboard"
```
Assert the viewport screenshot contains "Your Growth Roadmap", "Today's Mission", and a 68% ring; side-by-side against `page_4.png` bottom half to tune spacing.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/app/dashboard/page.tsx frontend/src/components/roadmap/stepper.tsx
git commit -m "feat(dashboard): reconstruct to match reference layout with data fallbacks"
```

---

### Task 5: Progress page

**Files:**
- Rewrite: `frontend/src/app/progress/page.tsx`

**Interfaces:**
- Keeps existing fetch (`getUserProgress`, `getUserAchievements`, `getWeeklyReviews`). Fallbacks: `score=68, xp=1250, level=1, streak=5`.
- Layout (page_2 top): H1 "Your Progress" + subtitle; 4 stat cards (68% ring "Overall Progress", 1,250 XP, 12 Achievements, 5 Day Streak); 3-col row (Learning Progress line chart 0–100% over 5 weeks, Skills Overview bars 78/72/71/65/74, Recent Achievements "Quick Learner"); 3-col row (Weekly Reflection card, Upcoming Milestones list, Your Journey landscape card).

- [ ] **Step 1: Rebuild the header + stat row**

Reuse existing `GrowthScoreRing`, `MetricTile`, `AreaChart`. Add the "Your Progress" H1 + subtitle. Add a local `SkillBar({name, value})` using `ProgressBar` with the reference values (78/72/71/65/74) as fallback.

- [ ] **Step 2: Build the two lower rows**

Weekly Reflection (quote card + journal thumbnail), Upcoming Milestones (3 rows: "Advanced Learning: Critical Thinking — Complete by Oct 31", "Build a Personal Project — Nov 7", "Master Advanced Topics — Nov 14"), Your Journey (`journey-landscape` card + "View Roadmap →").

- [ ] **Step 3: Verify** — capture `progress` desktop-1440, confirm "Your Progress", the 68% ring, and the 5 skill bars render; side-by-side against `page_2.png` top.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/app/progress/page.tsx
git commit -m "feat(progress): reconstruct progress dashboard to match reference"
```

---

### Task 6: Library (skills) page

**Files:**
- Rewrite: `frontend/src/app/content/skills/page.tsx`

**Interfaces:**
- Keeps existing fetch (`listSkills`, `listLessons`, `listExercises`). When lists are empty (the current state), render the reference's static content so the page is not blank.
- Layout (page_3 top): header "Library" + "Learn. Practice. Grow." + tabs (All Content, Courses, Lessons, Exercises, Resources) + "My Library" button; "Featured for You" (large "Problem Solving for Real Life" card + two small "Productivity Mastery", "Mindset for Growth" cards, each with level badge, time, XP); "Browse by Category" (5 tiles: Skills 12, Tools & Productivity 10, Mindset & Habits 8, Problem Solving 9, Personal Growth 11 — with illustrative thumbnails); right rail Nova card ("A great library await!" + quick actions + "Your Progress 68% +320 XP · 3 Courses Completed").

- [ ] **Step 1: Add a static catalog fallback**

When `skills.length === 0`, render a hard-coded `FEATURED`/`CATEGORIES` array matching the reference (3 featured cards + 5 categories with the exact counts above) instead of the current "Coming Soon" empty state. Keep the dynamic path when data exists.

- [ ] **Step 2: Rebuild the tab bar + featured layout**

Tabs: All Content / Courses / Lessons / Exercises / Resources (existing `Tabs` component, new label set). Featured section: 1 large card + 2 small in a responsive grid. Category tiles: 5-col grid with thumbnail image + count.

- [ ] **Step 3: Verify** — capture `library` desktop-1440; confirm the tab bar, featured cards, 5 category tiles, and Nova rail render even with no backend data; side-by-side `page_3.png` top.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/app/content/skills/page.tsx
git commit -m "feat(library): reconstruct library layout with reference fallback content"
```

---

### Task 7: Missions page

**Files:**
- Rewrite: `frontend/src/app/missions/page.tsx`

**Interfaces:**
- Keeps `getTodaysMissions`/`createMission`/`completeMission`/`reflectOnMission` + existing mission state. When no missions, render the reference's static "Daily Mission".
- Layout (page_3 bottom): header "Missions" + "Take action. Grow faster." + tabs (Active, Available, Completed); a "Daily Mission" featured card ("Master the Fundamentals", thumbnail, "~15 min · Critical · +100 XP", "Continue Mission →", 60% progress bar, 4-step indicator Learn→Practice→Submit→Get Feedback); "Other Missions" row of 3 cards (Build Better Habits 10 min +75 XP, Plan Your Growth 20 min +150 XP, Think Deeper 15 min +100 XP); right rail Nova ("You're doing great! Complete today's mission to stay on track." + "7 Day Streak", "1,250 XP").

- [ ] **Step 1: Rebuild featured daily-mission card + step indicator**

Local `DailyMissionCard({mission})` with the 4-step pill row. When `missions` is empty, render the static "Master the Fundamentals" card (60% complete).

- [ ] **Step 2: Add "Other Missions" grid + Nova rail**

3-card grid + right-rail Nova card with streak/XP chips.

- [ ] **Step 3: Verify** — capture `missions` desktop-1440; confirm tabs, featured card, 4-step row, 3 other-mission cards, Nova rail; side-by-side `page_3.png` bottom.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/app/missions/page.tsx
git commit -m "feat(missions): reconstruct missions page to match reference"
```

---

### Task 8: Roadmap page + shared RoadmapStepper

**Files:**
- Create: `frontend/src/components/roadmap/stepper.tsx` (new shared `RoadmapStepper`)
- Rewrite: `frontend/src/app/roadmap/page.tsx`

**Interfaces:**
- `RoadmapStepper({ phases: {title, subtitle, status}[], activeIndex: number, compact?: boolean })` renders 5 nodes with icons, connecting lines, active node in emerald. Exported for reuse by Task 4 (dashboard).
- Keeps `getRoadmap`/`generateRoadmap`/`rebuildRoadmap` + existing handlers. Fallback phases = the 5 reference milestones.
- Layout (page_4 top): header "My Roadmap" + "Your journey to mastery, one milestone at a time." + "You're 68% through your current roadmap!" pill; `RoadmapStepper` (Starting Point / Core Skills / Milestones[active] / Projects / Mastery); "Current Milestone" card ("Advanced Learning: Critical Thinking" + Why it matters / Requirements / What's next? + "Continue Mission →" + "View Details") with a 65% ring; "Roadmap Overview" + "Upcoming Milestones" + "Your Skills" (bars 78/72/71); Nova quote "Small steps every day lead to big changes. — Nova".

- [ ] **Step 1: Create `RoadmapStepper`**

`frontend/src/components/roadmap/stepper.tsx` exporting the component above. Node icons: Starting Point (Compass), Core Skills (BookOpen), Milestones (Star), Projects (Target), Mastery (Trophy). Active node = filled emerald; completed = check; upcoming = muted.

- [ ] **Step 2: Rebuild roadmap page body**

Current-milestone card (3 info rows + ring), Roadmap Overview (compact `RoadmapStepper` + View Full Roadmap), Upcoming Milestones list, Your Skills bars, Nova quote.

- [ ] **Step 3: Verify** — capture `roadmap` desktop-1440; confirm stepper, current-milestone card, bars, quote; side-by-side `page_4.png` top.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/app/roadmap/page.tsx frontend/src/components/roadmap
git commit -m "feat(roadmap): reconstruct roadmap page with shared stepper to match reference"
```

---

### Task 9: Nova page

**Files:**
- Rewrite: `frontend/src/app/nova/page.tsx`

**Interfaces:**
- Keeps the existing Nova chat logic (`chatWithNova`, conversation list). Visual rebuild only.
- Layout (page_2 bottom): header "Nova — Your Growth Companion" + "Online" badge + settings gear; chat transcript with a "Good evening, Factory." message bubble; action chips (Continue my roadmap, Show me my roadmap, Give me a study tip, Check my progress); "Your Next Mission" card ("Master the Fundamentals", "Start Mission →", "+15 min · Critical · +100 XP"); a Nova quote bubble; right rail: "Your Growth Snapshot" (68% ring, 1250 XP, 5 Day streak, 12 achievements), "Nova Remembers" list, "Quick Actions", and a "Progress is not about being perfect, but about never giving up. — Nova" quote card; an "Ask Nova anything..." input at the bottom.

- [ ] **Step 1: Rebuild the chat + right-rail layout**

Two-column: left = transcript/chips/mission card/input, right = snapshot + remembers + quick actions. Keep `chatWithNova` wired to the input; when no conversation, seed the static "Good evening" greeting.

- [ ] **Step 2: Verify** — capture `nova` desktop-1440; confirm transcript, action chips, next-mission card, growth-snapshot ring; side-by-side `page_2.png` bottom.

- [ ] **Step 3: Commit**

```bash
git add frontend/src/app/nova/page.tsx
git commit -m "feat(nova): reconstruct Nova companion page to match reference"
```

---

### Task 10: Full-app verification + app-readiness

**Files:**
- Modify: `frontend/verification-screenshots/**` (regenerate ONLY as verification output; originals in `frontend/reference-images/` are never touched)

**Interfaces:**
- Produces: a final pass over all routes (landing, dashboard, progress, library, missions, roadmap, nova, + mobile/tablet) confirming each matches its reference and that build + types are clean.

- [ ] **Step 1: Production build + types**

Run: `cd frontend && npm run build && npx tsc --noEmit`
Expected: build succeeds (18/18 routes), zero TS errors.

- [ ] **Step 2: Recapture all pages at all viewports**

Run: `cd frontend && PLAYWRIGHT_BASE_URL=http://localhost:3004 npx playwright test tests/visual/visual-capture.spec.ts --project=chromium-auth`
Confirm 34 captures pass and open each `visual-test-results/**` screenshot against its `reference-images/page_N.png` region.

- [ ] **Step 3: Regression guard — auth + public routes**

Run: `npx playwright test tests/visual/visual-capture.spec.ts --project=chromium-no-auth` (landing renders without sidebar) and `--project=setup` (auth state still saves). Confirm no console 404s on assets.

- [ ] **Step 4: Document any residual gaps**

Note in this file which reference details are approximate (illustration crops, exact shadow values) so a human knows what to eyeball last.

- [ ] **Step 5: (User-approved only) Commit**

```bash
git add frontend/verification-screenshots
git commit -m "test: regenerate visual verification baselines"
```

---

## Execution note for the implementer
Tasks 4→9 are independent **once Task 1 (assets) and Task 2 (chrome) land**, because every page reuses the chrome and assets. Task 4 and Task 8 share `RoadmapStepper` — resolve ownership at the start of whichever runs first (define it in `frontend/src/components/roadmap/stepper.tsx` and import in both). Do not parallelize edits to the same file.
