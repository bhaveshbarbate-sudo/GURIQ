# GURIQ Frontend

The production frontend for **GURIQ** — an AI-powered personal growth platform for students and young people.

> **No matter where you are — GURIQ knows the way.**

Nova, the AI growth mentor inside GURIQ, helps users discover goals, build a personalized roadmap, act on daily missions, reflect, and receive honest AI feedback.

---

## User flow

```
Landing page (/)            — public, no auth required
      │  "Start Your Journey"
      ▼
Signup / Login              — public auth pages
      │  authenticated
      ▼
routeAfterAuth()            — checks onboarding state
      ├── onboarding incomplete → /onboarding
      └── onboarding complete   → /dashboard
```

Authenticated app routes (`/dashboard`, `/roadmap`, `/missions`, `/progress`, `/nova`, `/achievements`, `/profile`) are protected. Unauthenticated visitors are redirected to `/login`. Expired sessions are detected automatically via a `guriq:unauthorized` event emitted by the API client and the user is bounced back to `/login` by the protected-route guard.

---

## Tech stack

- **Next.js 16** (App Router, Turbopack)
- **React 19**
- **TypeScript** (strict)
- **Tailwind CSS v4** (CSS-first config via `@tailwindcss/postcss`; no `tailwind.config.js`)
- **framer-motion** (landing-page entrance animations)
- **lucide-react** (icons)

> The frontend has **no direct database dependency**. All persistence lives in the FastAPI backend. The browser talks to the backend exclusively through the typed API client in `src/lib/api.ts`. Drizzle/pg were removed.

---

## Installation

```bash
npm install
```

## Environment variables

Copy `.env.example` to `.env.local`:

```bash
cp .env.example .env.local
```

| Variable | Default | Description |
|----------|---------|-------------|
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | Base URL of the FastAPI backend |

No secrets are used client-side. Only the `NEXT_PUBLIC_`-prefixed API URL is exposed to the browser. JWTs issued by the backend are kept in `localStorage`.

## Development

```bash
npm run dev
```

## Type-check & build

```bash
npm run type-check   # tsc --noEmit
npm run build        # next build
npm start            # next start (production)
npm run lint         # eslint
```

---

## API integration

Single typed client: **`src/lib/api.ts`** (base URL from `NEXT_PUBLIC_API_URL`, `Bearer` token from `localStorage`, typed request/response bodies in `src/lib/types.ts`).

| Feature | Endpoint(s) |
|---------|-------------|
| Health | `GET /api/v1/health` |
| Auth | `POST /api/v1/auth/signup`, `POST /api/v1/auth/login` |
| User | `GET /api/v1/users/me` |
| Profile | `GET /api/v1/users/me/profile`, `PUT /api/v1/users/me/profile` |
| Nova / AI | `GET /api/v1/ai/health`, `POST /api/v1/ai/chat`, `POST /api/v1/ai/verify` |
| Onboarding | `GET /api/v1/onboarding/state`, `POST /api/v1/onboarding/start`, `POST /api/v1/onboarding/advance`, `POST /api/v1/onboarding/complete` |
| Roadmap (canonical plural routes) | `GET /api/v1/roadmaps`, `POST /api/v1/roadmaps`, `PATCH /api/v1/roadmaps/{roadmap_id}`, `POST /api/v1/roadmaps/rebuild` |
| Missions | `POST /api/v1/missions`, `GET /api/v1/missions/today`, `POST /api/v1/missions/{id}/complete`, `POST /api/v1/missions/{id}/reflection` |
| Evaluations | `GET /api/v1/evaluations/attempts/{attempt_id}`, `GET /api/v1/evaluations/attempts/{attempt_id}/{evaluation_type}` |

No other endpoints are called. Nothing is mocked.

---

## Implemented features

- **Public landing page** (`/`) — hero, product overview, Discover→Plan→Act→Reflect→Grow loop, Nova intro, final CTA, footer. No auth required; no redirect to login.
- **Authentication** — signup, login, JWT persistence, logout, expired-session handling, protected routes.
- **Post-auth routing** — onboarding state decides onboarding vs. dashboard (`src/lib/flow.ts`).
- **Onboarding** — hybrid conversational flow with structured input, progress bar, and error states, backed by the real onboarding endpoints.
- **Dashboard** — Nova guidance, roadmap progress, today's missions, quick stats, profile snapshot.
- **Roadmap** — view, generate, rebuild; phases, milestones, tasks, progress.
- **Missions** — today's missions, complete, reflect, optional AI evaluation display; data re-fetched from the backend after every mutation.
- **Nova** — dedicated `/nova` page + floating assistant, both on `POST /api/v1/ai/chat`.
- **Progress** — real signals only (today's completion, roadmap/phase progress, mission history).
- **Achievements** — future-ready page with an explicit coming-soon state plus real progress signals; **no fake badges**.
- **Profile / Settings** — view/update profile, account info, logout.
- **Responsive** — mobile bottom navigation, desktop premium sidebar, cards collapse to single column at 320px+.
- **Accessibility** — semantic HTML, labeled inputs, focus rings, ARIA roles on progress bars and chat, keyboard-navigable controls.

### Every API screen includes

Loading · Error (with retry) · Empty · Success states. No blank screens.

---

## Unavailable backend features (intentionally not faked)

The backend currently does not expose: Growth Score, XP, Streaks, Achievements/Badges, Weekly Reviews, Nova Memory, adaptive personalization, career simulation, community, multi-language.

Where the UI surfaces these topics, it renders an explicit "coming soon" state. The component architecture (progress bars, badge cards, stat cards) is ready to wire to future endpoints without redesign.

---

## Assumptions & isolated uncertainties

The OpenAPI document could not be fetched from the sandbox during the build, so the following are implemented defensively and clearly isolated:

- **`GET /api/v1/roadmaps` response envelope** — normalized in `getRoadmap()` (single object, array, or `{ roadmap | roadmaps }` wrapper all handled).
- **`POST /api/v1/roadmaps` / `rebuild` envelope** — both patched to accept either the roadmap directly or a `{ roadmap }` wrapper.
- **`POST /api/v1/missions` request body** — sent as an empty JSON object (safe for optional FastAPI bodies).
- **Progress scale** — `normalizePercent()` handles both 0–1 fractions and 0–100 percentages.
- **Schema field names** in `src/lib/types.ts` follow the published schema names; verify against `/openapi.json` when the backend is reachable and adjust in one place only.

When `http://localhost:8000/openapi.json` is available, tighten any drifted fields in `src/lib/types.ts` — no component changes should be needed.

---

## Security

- Only `NEXT_PUBLIC_API_URL` in the browser bundle; no API keys or database credentials anywhere in the frontend.
- JWT stored in `localStorage`; invalidated tokens are cleared server-side-of-the-client on 401 and the session is dropped.

---

GURIQ © 2026. Built with discipline.
