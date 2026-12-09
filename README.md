# GURIQ — My First Failed Project

> **⚠️ This project has been archived. Active development has ended.**

GURIQ (pronounced "gear-ick") was my first serious attempt at building a complete AI-powered personal growth platform. I started with a big vision, learned to work with AI, frontend and backend systems, databases, authentication, deployment, and product design, and experienced the reality of trying to turn an idea into a working product.

I couldn't bring it to the level I originally wanted. The project has unfinished features, technical limitations, and design issues. I decided to stop active development instead of endlessly trying to fix it.

I'm preserving it as an open-source project because failure should still leave something useful behind. Other developers can explore the code, learn from my experiments, take inspiration, or build something better.

This is not my success story. It is where my journey as a builder seriously began.

— Bhavesh Barbate

## What Was GURIQ?

GURIQ was an ambitious attempt to build an AI-powered personal growth operating system. The vision was to create a platform where an AI mentor (Nova) helps users break down their goals into daily missions, track progress, and build consistent growth habits.

## Features Implemented

### ✅ Completed
- User authentication (signup, login, JWT refresh, logout)
- JWT tokens in HttpOnly cookies with refresh token rotation
- Row-Level Security (RLS) for multi-tenant data isolation
- Mission CRUD with AI-generated content via Nova
- Mission completion with reflection capture
- AI evaluation of mission attempts
- Roadmap generation with AI-assisted phase planning
- Progress tracking: XP, levels, streaks, growth scores
- Weekly reviews with AI-generated summaries
- Nova AI chat with conversation persistence
- Onboarding flow with profile setup
- Content foundation: Skills, Lessons, Exercises
- Canonical hashing for content integrity
- Visual regression testing with Playwright

### ⚠️ Incomplete / Known Issues
- FreeLLMAPI integration requires external API (not self-contained)
- Chart rendering needs pixel-perfect refinement (75-78% visual match)
- Some onboarding flow steps incomplete
- Content seeding not production-ready
- FreeLLMAPI key required for AI features (mock fallback available)
- Render deployment uses test database (not production-ready)
- Vercel deployment requires environment variable configuration

## Technology Stack

| Layer | Technology |
|-------|------------|
| Backend | FastAPI, Python 3.12, SQLAlchemy 2.0, Alembic |
| Database | PostgreSQL (production), SQLite (dev/test) |
| Auth | JWT + HttpOnly cookies, bcrypt, RLS |
| AI | FreeLLMAPI (mock fallback), LiteLLM |
| Frontend | Next.js 15, React 19, TypeScript, Tailwind CSS |
| Charts | Custom SVG (AreaChart, Sparkline) |
| Testing | pytest (backend), Playwright (visual regression) |
| CI/CD | GitHub Actions, Render, Vercel |

## Setup Instructions

### Prerequisites
- Python 3.12+
- Node.js 20+
- PostgreSQL 16+ (or SQLite for development)
- FreeLLMAPI key (optional - mock provider available)

### Backend Setup
```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Copy and configure environment
cp .env.example .env
# Edit .env with your configuration

# Run migrations
alembic upgrade head

# Start development server
uvicorn app.main:app --reload --port 8000
```

### Frontend Setup
```bash
cd frontend
npm install

# Copy and configure environment
cp .env.example .env.local
# Edit .env.local with your API URL

# Start development server
npm run dev
```

### Database Migrations
```bash
# Create new migration
alembic revision --autogenerate -m "description"

# Apply migrations
alembic upgrade head
```

## Environment Variables

### Required for Production
| Variable | Description |
|----------|-------------|
| `DATABASE_URL` | PostgreSQL connection string |
| `SECRET_KEY` | Strong random string (32+ chars) |
| `AI_PROVIDER` | `freellmapi` \| `groq` \| `openai` \| `anthropic` |
| `FREELLM_API_KEY` | API key for FreeLLMAPI |
| `FREELLM_API_BASE` | API base URL |
| `AUTH_COOKIE_SECURE` | `true` (production) |
| `CORS_ORIGINS` | Comma-separated frontend URLs |

### Development Defaults
See `.env.example` and `backend/.env.example` for all available options with defaults.

## Project Structure

```
GURIQ/
├── backend/                 # FastAPI backend
│   ├── app/
│   │   ├── api/v1/         # API endpoints
│   │   ├── core/           # Core functionality (auth, config, etc.)
│   │   ├── database/       # Database models and connection
│   │   ├── modules/        # Business logic modules
│   │   └── main.py         # FastAPI app entry point
│   ├── alembic/            # Database migrations
│   ├── scripts/            # Utility scripts
│   └── tests/              # Backend tests
├── frontend/               # Next.js frontend
│   ├── src/
│   │   ├── app/           # Next.js app router
│   │   ├── components/    # React components
│   │   └── lib/           # Utility functions
│   └── tests/             # Frontend tests
└── docs/                  # Documentation
```

## Key Components

### Backend Modules
- **auth**: JWT authentication, user management
- **missions**: Mission CRUD, completion tracking, reflections
- **roadmap**: AI-powered roadmap generation
- **progress**: XP, levels, streaks, growth scoring
- **evaluations**: AI evaluation of mission attempts
- **memory**: Embeddings, semantic search
- **content**: Skills, lessons, exercises with canonical hashing

### Frontend Pages
- **Dashboard**: Overview with stats, charts, mission cards
- **Missions**: Active/Available/Completed missions
- **Roadmap**: Phase-based goal planning
- **Progress**: Growth tracking and weekly reviews
- **Nova**: AI chat interface
- **Onboarding**: User profile setup

## Known Limitations

1. **FreeLLMAPI Dependency**: AI features require external FreeLLMAPI service
2. **Visual Match**: 75-78% visual match vs reference (target: 85-95%)
3. **Content Seeding**: No production-ready content seed data
4. **Test Database**: Some tests require running PostgreSQL instance
5. **FreeLLMAPI Key**: Required for AI features in production

## Architecture Decisions

### Database Design
- PostgreSQL with RLS for multi-tenant security
- SQLite for development and testing
- Alembic for migrations
- Canonical hashing for content integrity

### Authentication
- JWT tokens with HttpOnly cookies
- Refresh token rotation
- Row-level security for data isolation

### AI Integration
- FreeLLMAPI as primary AI provider
- Mock fallback for development
- Multi-model routing for different AI tasks

## Security Notes

- All real credentials have been removed from the repository
- Environment variables must be configured locally
- JWT secrets should be rotated before production use
- Database credentials should be managed via environment variables

## Contributing

This project is preserved as-is for educational purposes. Feel free to explore the codebase, learn from the implementation, or use it as inspiration for your own projects.

## License

This project is licensed under the MIT License - see [LICENSE](LICENSE) file for details.

## Acknowledgments

- FreeLLMAPI for AI provider access
- Supabase for PostgreSQL hosting and RLS patterns
- Render for backend hosting
- Vercel for frontend hosting
- Next.js, FastAPI, SQLAlchemy communities

## Contact

- Repository: https://github.com/bhaveshbarbate-sudo/GURIQ
- Created by: Bhavesh Barbate

---

*Last updated: December 2026*  
*Archived: v1.0.0-archive (commit 292c66b)*