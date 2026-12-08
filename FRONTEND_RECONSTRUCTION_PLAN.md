# GURIQ Frontend Reconstruction Plan

## Reference Analysis (from GURIQ-UI Referance.pdf - 4 pages)

### Page 1: Landing Page
**Sections:**
1. **Hero** - Left: headline "No matter where you are — GURIQ knows the way", CTA buttons "Start Your Journey" + "Explore GURIQ", login link. Right: Cinematic landscape illustration (mountains, trees, sun).
2. **Challenge** - 3 pain points with icons (Compass, TrendingDown, Clock): "Unclear goals", "No visible progress", "Inconsistent habits"
3. **Solution** - 4 pillars with icons (Compass, ListTodo, BarChart3, BookOpen): "Personalized roadmaps", "Daily missions with feedback", "Progress you can feel", "A library of real skills" + trust badge
4. **Product** - 5 features with icons (Compass, ListTodo, BookOpen, BarChart3, Star): "Roadmaps", "Missions", "Library", "Progress", "Weekly Reviews" + Nova chat hint
5. **How It Works** - 4 steps (01 Discover, 02 Plan, 03 Act, 04 Grow) with icons (Compass, Route, ListChecks, TrendingUp)
6. **Nova** - Left: traits list (Wise/honest, Strategic/friendly, Disciplined). Right: Nova chat preview with mascot
7. **Final CTA** - Gradient dark green background with landscape, "Ready to find your way?" + "Start Your Journey" button

### Page 2: Progress & Nova
**Progress Page:**
- Header: "Your growth" + Nova mascot
- Hero: Circular growth score ring (74%), Level, XP, Streak, Achievements stats
- Metric tiles (4): XP earned, Level, Current streak, Longest streak with sparklines
- Achievements card + Weekly reviews card (2-column)
- Learning Progress chart (area chart, weekly completion rate)
- Skill Progress cards (3): Problem Solving, Communication, Technical Skills with progress bars + sparklines

**Nova Page:**
- Left sidebar: Conversation list
- Main: Chat interface with message bubbles
- Right companion panel: Nova mascot + quick actions
- Top bar: Status indicator (Online/Offline), refresh button

### Page 3: Library & Missions
**Library Page:**
- Header: "Library" + search + category filter dropdown
- Tabs: Skills, Lessons, Exercises with counts
- Recommended section (if ≤3 skills)
- Grid cards for each tab type
- Category browser at bottom

**Missions Page:**
- Header: "Today's missions" + Nova mascot + "Generate missions" button
- Progress bar (daily progress)
- Tabs: Active, Available, Completed with counts
- Mission cards with: icon (circle/check), title, description, difficulty badge, status badge, Complete/Reflect buttons
- Reflection textarea when clicking Reflect
- Nova feedback card after completion
- Nova suggestion panel at bottom

### Page 4: My Roadmap & Dashboard
**Roadmap Page:**
- Header: "Your roadmap" + Nova mascot + Rebuild/New roadmap buttons
- Duration/Created info card
- Phase cards with: number badge, title, description, duration, PhaseBadge (completed/in_progress/not_started)

**Dashboard Page:**
- Header: Date + "Good [time], [name]" + "Chat with Nova" button
- Growth Score Hero: Circular progress ring + Level/XP + Progress bar + Streak/Achievements stats
- Today's Mission (wide) + Nova Guidance (narrow) - 2/3 + 1/3 split
- Quick Stats Grid (4): Mission Completion, Longest Streak, Achievements, Roadmap phases
- Roadmap Overview (3 phases max)
- Recent Activity (mission list with completion status)

---

## Current Implementation Gaps

### Critical Visual Differences (from screenshot comparison)

| Page | Reference | Current Implementation | Priority |
|------|-----------|------------------------|----------|
| **Landing - Hero** | Cinematic landscape SVG on right, gradient badge "AI growth platform for students" | LandscapeBackground but missing gradient badge styling | HIGH |
| **Landing - Challenge** | Cards with `glass` class, red danger icons | Using `glass` class but colors may differ | MEDIUM |
| **Landing - Solution** | Cards with `qm-glass` class, emerald icons | Using `qm-glass` but need verify styling | MEDIUM |
| **Landing - Product** | Same as solution | Same | MEDIUM |
| **Landing - How It Works** | Number badges (01, 02, 03, 04), `glass` cards | Missing number badges, using wrong card class | HIGH |
| **Landing - Nova** | Right side: chat preview with actual messages, NovaMascot | Has chat preview but styling may differ | MEDIUM |
| **Landing - Final CTA** | Dark forest gradient bg with landscape, white button | Has gradient but landscape may not show | HIGH |
| **Progress - Hero** | Circular ring at 74%, specific stat layout | Ring implementation exists but value/sizing may differ | HIGH |
| **Progress - Metrics** | 4 metric tiles with sparklines, trend indicators | Has MetricTile but sparkline data may be wrong | HIGH |
| **Progress - Charts** | AreaChart for learning progress, SkillProgressCards | Has charts but data/styling may not match | HIGH |
| **Nova** | 3-panel layout (sidebar, chat, companion) | Has 3-panel but companion panel position/size | HIGH |
| **Missions** | Tabbed interface, mission cards with reflection | Has tabs but card layout/spacing differs | HIGH |
| **Library** | Search + filter + tabs + category browser | Has all but visual spacing/cards may differ | MEDIUM |
| **Roadmap** | Phase cards with number badges, PhaseBadge | Missing number badges, PhaseBadge styling | HIGH |
| **Dashboard** | Growth Score Hero + 2/3 split + stats grid + roadmap + activity | Has all sections but proportions/styling | HIGH |

---

## Design Token Verification Needed

From `tokens.css` - The reference PDF uses:
- **Primary**: `#087A63` (emerald) - Used for primary actions, progress
- **Background**: `#F4F6F2` (warm ivory) - Main page background
- **Dark**: `#14211A` (forest-green) - Sidebar, dark sections
- **Deep**: `#101713` (deep-forest) - Deepest dark, text on dark
- **Sage**: `#DCE8DD` - Secondary accent, borders
- **Slate**: `#64706A` - Muted text

Current tokens.css matches these values ✓

---

## Component Fixes Required

### 1. Landing Page Components
- **Hero**: Add gradient badge "AI growth platform for students" with Sparkles icon
- **HowItWorks**: Add step number badges (01, 02, 03, 04) with font-display
- **NovaSection**: Verify chat preview message styling, mascot size
- **FinalCta**: Ensure LandscapeBackground shows in gradient, button white with emerald text

### 2. Dashboard Page
- **Growth Score Ring**: Verify 120x120 SVG, stroke-width 8, proper dashoffset calculation
- **Layout**: Ensure 2/3 (Today's Mission) + 1/3 (Nova Guidance) split on desktop
- **Quick Stats**: 4-column grid with proper icons and styling
- **Roadmap Overview**: Max 3 phases, PhaseBadge component

### 3. Progress Page
- **GrowthScoreHero**: Circular ring + stats layout matching reference
- **MetricTile**: 4 tiles with sparklines, trend "+X% this week"
- **Learning Progress**: AreaChart with weekly data
- **SkillProgressCard**: 3 cards with progress bar + sparkline

### 4. Nova Page
- **Layout**: Fixed left sidebar (280px), main chat (flex-1), right companion (fixed 288px, top-20, right-6)
- **Companion Panel**: NovaMascot + quick actions grid (2x2)
- **Chat**: Message bubbles with proper alignment

### 5. Missions Page
- **Tabs**: Active/Available/Completed with counts
- **MissionRow**: Circle/CheckCircle2 icons, Complete/Reflect buttons, reflection textarea
- **Nova Panel**: Bottom suggestion card with 3 action buttons

### 6. Roadmap Page
- **Phase Cards**: Number badge (1, 2, 3...), PhaseBadge component
- **Actions**: Rebuild + New roadmap buttons

### 7. Library Page
- **Search + Filter**: Properly styled Input + Select
- **Tabs**: Skills/Lessons/Exercises with counts
- **Cards**: SkillCard, LessonCard, ExerciseCard with proper icons
- **Categories**: CategoryCard grid at bottom

---

## Responsive Breakpoints (from design system)
- Mobile: 320px - 767px
- Tablet: 768px - 1023px  
- Desktop: 1024px+

All pages must work at these breakpoints with mobile-first approach.

---

## Implementation Sequence

### Phase 1: Core Design System (Foundation)
1. Verify tokens.css colors match reference exactly
2. Fix Button variants (primary, outline, ghost, danger)
3. Fix Card variants (card, card-elevated, card-dark, glass, qm-glass)
4. Fix ProgressRing component
5. Fix Badge variants
6. Fix Input/Select styling

### Phase 2: Landing Page (Page 1)
1. Hero - gradient badge, landscape, CTA buttons
2. Challenge - glass cards with danger icons
3. Solution - qm-glass cards with emerald icons
4. Product - qm-glass cards with emerald icons
5. HowItWorks - glass cards with step numbers
6. NovaSection - chat preview with messages
7. FinalCta - gradient bg with landscape

### Phase 3: Dashboard Page (Page 4 - bottom)
1. Header with date/greeting + Chat button
2. GrowthScoreHero - ring + stats + progress bar
3. Today's Mission (2/3) + Nova Guidance (1/3)
4. Quick Stats Grid (4 tiles)
5. Roadmap Overview (3 phases)
6. Recent Activity

### Phase 4: Progress Page (Page 2 - top)
1. Header with Nova mascot
2. GrowthScoreHero (shared with dashboard)
3. Metric Tiles (4 with sparklines)
4. Achievements + Weekly Reviews cards
5. Learning Progress AreaChart
6. Skill Progress Cards (3)

### Phase 5: Nova Page (Page 2 - bottom)
1. 3-panel layout (sidebar, chat, companion)
2. Conversation list sidebar
3. Chat component with messages
4. Companion panel with quick actions
5. Mobile responsive behavior

### Phase 6: Missions Page (Page 3 - bottom)
1. Header with progress bar
2. Tabs (Active/Available/Completed)
3. MissionRow cards with actions
4. Reflection modal/inline
5. Nova feedback display
6. Nova suggestion panel

### Phase 7: Roadmap Page (Page 4 - top)
1. Header with actions
2. Duration/Created card
3. Phase cards with number badges
4. PhaseBadge component

### Phase 8: Library Page (Page 3 - top)
1. Search + Category filter
2. Tabs with counts
3. Recommended section
4. Content grids (Skills/Lessons/Exercises)
5. Category browser

### Phase 9: Visual QA & Polish
1. Capture screenshots at 1440x900, 1280x720, 768x1024, 390x844
2. Compare side-by-side with reference
3. Fix all discrepancies
4. Verify all responsive breakpoints
5. Test authenticated flows (login required pages)

---

## Technical Notes

- Backend runs on localhost:8000
- Frontend runs on localhost:3000
- API URL: NEXT_PUBLIC_API_URL=http://localhost:8000
- Authentication required for: dashboard, missions, nova, progress, roadmap, library, onboarding
- Use existing API contracts - do not modify backend
- Preserve all existing functionality and data flows

---

## Acceptance Criteria

- [ ] All 9 compositions match reference PDF pixel-perfect at 1440px desktop
- [ ] All pages responsive at 4 breakpoints (390, 768, 1280, 1440)
- [ ] Build passes: `npm run build` (no TypeScript errors)
- [ ] Lint passes: `npm run lint`
- [ ] All authenticated pages work with real backend data
- [ ] Screenshot comparison shows <1% pixel difference
- [ ] No console errors on any page