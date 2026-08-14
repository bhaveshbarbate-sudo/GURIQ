```markdown
# GURIQ V2 — Complete Technical Specification

Version: 1.0

Status: Master Engineering Blueprint

Document Type: Technical Architecture Specification

---

# 1. Introduction

## 1.1 Purpose

This document is the complete technical blueprint for building GURIQ.

It combines:

- System architecture
- Frontend architecture
- Backend architecture
- Database design
- AI infrastructure
- API architecture
- Security standards
- Deployment strategy
- Scalability planning

This document should guide:

- Developers
- AI coding agents
- Engineering teams
- Future technical decisions

---

# 1.2 Product Classification

GURIQ is an:

# AI-Native Personal Growth Operating System

GURIQ is not designed as:

```

Chatbot

*

Extra Features

```

Instead:

```

User Understanding

↓

AI Intelligence

↓

Personal Growth System

↓

Continuous Improvement

````

---

# 2. High-Level System Architecture

## 2.1 Production Architecture

The official GURIQ architecture:

```mermaid
flowchart TD

A[Frontend Applications]

B[API Layer]

C[Backend Services]

D[Database Layer]

E[AI Infrastructure]

F[Memory System]


A --> B

B --> C

C --> D

C --> E

E --> F
````

---

# 2.2 Architecture Layers

## Layer 1 — Frontend

Responsibilities:

* User interface
* User interactions
* Dashboard
* Nova interface
* Growth visualization

Technology:

```
Next.js

React

TypeScript

Tailwind CSS
```

---

## Layer 2 — API Layer

Responsibilities:

* Client communication
* Authentication handling
* Request validation
* Response formatting

Technology:

```
REST API

/api/v1/
```

---

## Layer 3 — Backend Services

Responsibilities:

* Business logic
* User management
* Growth systems
* Nova orchestration
* Data processing

Architecture:

```
Modular Monolith
```

---

## Layer 4 — Database Layer

Responsibilities:

* User data
* Growth intelligence
* Progress tracking
* AI memory

Technology:

```
PostgreSQL

+

Drizzle ORM
```

---

## Layer 5 — AI Infrastructure

Responsibilities:

* Nova intelligence
* AI routing
* Prompt management
* Memory retrieval

Architecture:

```
Nova

↓

AI Router

↓

Model Selection

↓

LLM Provider
```

---

# 3. Repository Architecture

Final production repository:

```
GURIQ/

├── frontend/

├── backend/

├── database/

├── ai/

├── docs/

├── infrastructure/

├── assets/

└── prompts/
```

---

# 3.1 Frontend Directory

Purpose:

Contains all client-side applications.

```
frontend/

src/

├── features/

├── components/

├── hooks/

├── services/

├── utils/

└── styles/
```

---

# 3.2 Backend Directory

Purpose:

Contains API and business logic.

```
backend/

modules/

├── auth/

├── users/

├── goals/

├── skills/

├── roadmap/

├── missions/

├── progress/

├── nova/

├── memory/

├── uploads/

└── analytics/
```

---

# 3.3 AI Directory

Purpose:

Dedicated AI intelligence layer.

Contains:

* Nova logic
* Prompt systems
* AI workflows
* Model routing
* AI evaluation

Structure:

```
ai/

├── nova/

├── prompts/

├── router/

├── memory/

└── evaluation/
```

---

# End of Part 1

```markdown id="a8k3pz"
# 4. Frontend Architecture

## 4.1 Frontend Philosophy

GURIQ frontend should be designed as a scalable product interface.

The frontend must support:

- Web application
- Future mobile applications
- AI-powered interactions
- Dynamic growth experiences

Architecture principle:

```

Feature Ownership

↓

Independent Modules

↓

Scalable Application

```

---

# 4.2 Frontend Technology Stack

Official frontend stack:

| Technology | Purpose |
|---|---|
| Next.js | Full-stack React framework |
| React | UI component system |
| TypeScript | Type safety |
| Tailwind CSS | Styling system |
| Framer Motion | Animations |
| shadcn/ui | UI components |
| Lucide React | Icons |

---

# 4.3 Feature-Based Architecture

GURIQ uses feature-based organization.

Structure:

```

frontend/

src/

├── features/

│   ├── auth/

│   ├── onboarding/

│   ├── dashboard/

│   ├── nova/

│   ├── roadmap/

│   ├── missions/

│   ├── progress/

│   └── profile/

│

├── components/

├── hooks/

├── services/

├── utils/

├── types/

└── styles/

```

---

# 4.4 Feature Module Responsibility

## Auth Feature

Handles:

- Signup
- Login
- Session management
- Authentication state

---

## Onboarding Feature

Handles:

- User discovery questions
- Goal analysis
- Initial profile creation

---

## Dashboard Feature

Handles:

- Growth overview
- Current missions
- Nova insights
- Progress visualization

---

## Nova Feature

Handles:

- AI conversations
- Streaming responses
- AI recommendations

---

## Roadmap Feature

Handles:

- Roadmap display
- Milestones
- Learning paths

---

## Missions Feature

Handles:

- Daily missions
- Completion tracking
- Reflection system

---

## Progress Feature

Handles:

- Growth score
- Analytics
- Achievements

---

# 5. Backend Architecture

## 5.1 Backend Philosophy

GURIQ uses a:

# Modular Monolith Architecture

Reason:

- Faster MVP development
- Easier maintenance
- Clear separation of domains
- Future microservice migration possible

Architecture:

```

Single Backend Application

↓

Independent Business Modules

↓

Shared Infrastructure

```

---

# 5.2 Backend Technology Stack

| Technology | Purpose |
|-|-|
| FastAPI | Backend framework |
| Python | Backend language |
| PostgreSQL | Database |
| Drizzle ORM | Database management |
| Redis | Cache and queues |
| Celery/RQ | Background workers |

---

# 5.3 Backend Structure

```

backend/

modules/

├── auth/

├── users/

├── goals/

├── skills/

├── roadmap/

├── missions/

├── progress/

├── nova/

├── memory/

├── uploads/

└── analytics/

```

---

# 5.4 Backend Module Responsibilities

## Authentication Module

Responsible for:

- User registration
- Login
- JWT creation
- OAuth integration
- Permissions

---

## User Module

Responsible for:

- User profiles
- Personal information
- Growth identity

---

## Goals Module

Responsible for:

- Goal creation
- Goal tracking
- Goal evolution

---

## Skills Module

Responsible for:

- Skill tracking
- Skill levels
- Skill development

---

## Roadmap Module

Responsible for:

- Roadmap generation
- Milestones
- Adaptation

---

## Mission Module

Responsible for:

- Daily tasks
- Completion
- Reflection

---

## Progress Module

Responsible for:

- Growth score
- Analytics
- Achievements

---

## Nova Module

Responsible for:

- AI orchestration
- Context building
- AI responses
- Action execution

---

## Memory Module

Responsible for:

- User memory
- Semantic retrieval
- Memory updates

---

## Upload Module

Responsible for:

- Resume uploads
- Certificates
- Project files

---

# 6. Database Architecture

## 6.1 Database Philosophy

GURIQ follows:

# Growth Intelligence Database

The database is designed to understand user evolution.

Architecture:

```

User Identity

↓

Goals

↓

Skills

↓

Learning History

↓

AI Memory

↓

Progress

↓

Achievements

↓

Career Data

```

---

# 6.2 Database Technology

Primary database:

```

PostgreSQL

```

ORM:

```

Drizzle ORM

```

Benefits:

- Type safety
- Migration support
- Developer productivity
- Production reliability

---

# 6.3 Database Categories

Database tables are divided into:

1. Core User Data

2. Growth Data

3. AI Intelligence Data

4. System Data

---

# 6.4 Core User Tables

Includes:

```

Users

Profiles

Goals

Skills

```

Purpose:

Store user identity and direction.

---

# 6.5 Growth System Tables

Includes:

```

Roadmaps

Milestones

Missions

Progress

Achievements

```

Purpose:

Track transformation.

---

# 6.6 AI Intelligence Tables

Includes:

```

Conversations

Memories

AI Interactions

Prompt Versions

```

Purpose:

Power Nova intelligence.

---

# 6.7 System Tables

Includes:

```

Notifications

Audit Logs

Usage Tracking

```

Purpose:

Support production operations.

---

# End of Part 2
 
````markdown id="n3v8kx"
# 7. Nova AI Architecture

## 7.1 Nova Overview

Nova is the core intelligence system of GURIQ.

Nova is:

> A wise AI growth partner that understands the user, adapts with them, challenges bad decisions, and guides them throughout their complete growth journey.

Nova is not designed as a normal chatbot.

Nova functions as:

- AI Mentor
- Career Guide
- Learning Partner
- Accountability System
- Growth Intelligence Engine

---

# 7.2 Nova Architecture

Production Nova architecture:

```mermaid
flowchart TD

A[User Message]

B[API Layer]

C[Nova Orchestrator]

D[Context Engine]

E[Memory System]

F[AI Router]

G[LLM Provider]

H[Response + Action]


A --> B

B --> C

C --> D

C --> E

D --> F

E --> F

F --> G

G --> H
````

---

# 7.3 Nova Processing Pipeline

Every Nova interaction follows:

```
User Input

↓

Intent Detection

↓

Memory Retrieval

↓

User Context Loading

↓

Reasoning Layer

↓

Model Selection

↓

Response Generation

↓

Action Decision

↓

Memory Update
```

---

# 7.4 Nova Personality System

Nova personality:

```
Wise Older Sibling

+

Career Mentor

+

Accountability Partner

+

Learning Guide
```

Communication style:

Adaptive.

Nova changes based on:

* User personality
* Situation
* Emotional state
* Goal importance

Example:

Supportive:

```
"I understand why this feels difficult."
```

Challenging:

```
"But this decision moves you away from your goal."
```

---

# 7.5 Nova Capabilities

## Communication

Nova can:

* Answer questions
* Explain concepts
* Give advice
* Teach skills

---

## Growth Actions

Nova can:

* Create missions
* Update roadmap
* Suggest skills
* Evaluate progress

---

## System Actions

Nova can:

* Update profile
* Store memories
* Trigger notifications
* Generate reports

---

# 8. AI Infrastructure Architecture

## 8.1 AI Abstraction Layer

GURIQ will not directly depend on one AI provider.

Architecture:

```
Nova

↓

AI Router

↓

Model Selection

↓

AI Provider
```

---

# 8.2 Initial AI Providers

Initial:

```
Groq API
```

Future:

Multiple providers:

* Different reasoning models
* Different speed models
* Different cost models

---

# 8.3 Model Routing Logic

AI Router selects models based on:

* Task complexity
* Required intelligence
* Response speed
* Cost efficiency

Example:

Simple question:

```
Fast Model
```

Complex roadmap:

```
Advanced Reasoning Model
```

---

# 9. Memory Architecture

## 9.1 Memory Philosophy

Nova must remember user growth.

Memory allows:

```
One Conversation

↓

Long-Term Understanding

↓

Personalized Guidance
```

---

# 9.2 Hybrid Memory System

Architecture:

```mermaid
flowchart TD

A[Nova]

B[Memory Layer]

C[Structured Memory]

D[Semantic Memory]

E[PostgreSQL]

F[Vector Database]


A --> B

B --> C

B --> D

C --> E

D --> F
```

---

# 9.3 Structured Memory

Stored in PostgreSQL.

Contains:

## User Identity

Examples:

* Name
* Background
* Education
* Interests

---

## Goal Memory

Examples:

* Career goals
* Learning objectives
* Personal targets

---

## Skill Memory

Examples:

* Current skills
* Skill level
* Improvements

---

## Progress Memory

Examples:

* Completed missions
* Achievements
* Growth score

---

# 9.4 Semantic Memory

Purpose:

Store meaningful information from conversations.

Examples:

* Important decisions
* Personal insights
* Learning patterns
* User preferences

Technology:

Initial:

```
PostgreSQL + pgvector
```

Future:

Dedicated vector database if required.

---

# 9.5 Memory Retrieval Process

When Nova receives a message:

```
User Message

↓

Search Relevant Memories

↓

Combine User Context

↓

Generate Response
```

---

# 10. API Architecture

## 10.1 API Philosophy

GURIQ uses:

# REST API Architecture

Reason:

* Simple
* Scalable
* Mobile compatible
* Industry standard

---

# 10.2 API Versioning

All APIs use:

```
/api/v1/
```

Example:

```
/api/v1/auth/login

/api/v1/goals

/api/v1/nova/message
```

Future:

```
/api/v2/
```

---

# 10.3 Authentication API

Examples:

```
POST /api/v1/auth/register

POST /api/v1/auth/login

POST /api/v1/auth/refresh

POST /api/v1/auth/logout
```

---

# 10.4 Nova API

Main endpoint:

```
POST /api/v1/nova/message
```

Responsibilities:

* Receive user message
* Load context
* Process through Nova
* Return response

---

# 10.5 Streaming AI Responses

Nova supports:

```
Server Sent Events (SSE)
```

Flow:

```
User

↓

Nova Request

↓

Streaming Response

↓

Frontend Updates Live
```

---

# 10.6 Roadmap APIs

Core endpoints:

```
POST /api/v1/roadmaps/generate

GET /api/v1/roadmaps/current

PATCH /api/v1/roadmaps/{id}

POST /api/v1/roadmaps/rebuild
```

---

# 10.7 Mission APIs

Endpoints:

```
POST /api/v1/missions

GET /api/v1/missions/today

POST /api/v1/missions/{id}/complete

POST /api/v1/missions/{id}/reflection
```

---

# 10.8 Progress APIs

Endpoints:

```
GET /api/v1/progress/dashboard

GET /api/v1/progress/skills

GET /api/v1/progress/streak

GET /api/v1/progress/growth-score
```

---

# End of Part 3

```markdown id="p4guriq"
# 11. Authentication Architecture

## 11.1 Authentication Philosophy

GURIQ requires secure identity management because the platform stores:

- Personal information
- Growth history
- AI memories
- Career data
- User progress

Authentication must prioritize:

- Security
- Privacy
- Scalability
- Future mobile compatibility

---

# 11.2 Authentication Methods

Initial supported methods:

## Email + Password

Primary authentication method.

Flow:

```

User Registration

↓

Password Hashing

↓

Database Storage

↓

JWT Creation

↓

Authenticated Session

```

---

## Future Authentication

Planned support:

- Google OAuth
- Apple Login

Architecture should allow adding providers without changing core systems.

---

# 11.3 JWT Authentication System

GURIQ uses:

```

Access Token

*

Refresh Token

```

---

## Access Token

Purpose:

API authentication.

Configuration:

```

Short lifetime

15 minutes

```

Used for:

- API requests
- User verification
- Permission checks

---

## Refresh Token

Purpose:

Maintain user sessions.

Configuration:

```

Long lifetime

30 days

```

Used for:

- Creating new access tokens
- Persistent login sessions

---

# 11.4 Token Storage

Frontend storage:

```

HttpOnly Secure Cookies

````

Benefits:

- Protection from XSS attacks
- Better security
- Industry standard

---

# 11.5 Authentication Flow

```mermaid
sequenceDiagram

User->>Frontend: Login

Frontend->>Backend: Send Credentials

Backend->>Database: Verify User

Database-->>Backend: User Data

Backend->>Backend: Generate JWT Tokens

Backend-->>Frontend: Secure Cookies

Frontend->>API: Authenticated Requests

API-->>Frontend: Response
````

---

# 12. Background Processing Architecture

## 12.1 Purpose

Some GURIQ operations require significant processing time:

Examples:

* Roadmap generation
* Growth reports
* AI analysis
* Resume processing
* Large AI tasks

These should not block normal API requests.

---

# 12.2 Background Job Architecture

System:

```
API Request

↓

Queue

↓

Worker

↓

Processing

↓

Database Update

↓

User Notification
```

---

# 12.3 Queue Technology

Initial:

```
Redis

+

Celery / RQ
```

---

# 12.4 Background Worker Responsibilities

Workers handle:

* AI generation jobs
* Report creation
* Memory processing
* File analysis
* Notification generation

---

# 12.5 Example Flow

Roadmap Generation:

```
User Requests Roadmap

↓

API Creates Job

↓

Redis Queue

↓

AI Worker Processes

↓

Nova Generates Roadmap

↓

Database Saves Result

↓

User Receives Update
```

---

# 13. File Storage Architecture

## 13.1 Purpose

GURIQ requires file storage for:

* Resume files
* Profile images
* Certificates
* Project documents
* Future portfolio assets

---

# 13.2 Storage Architecture

Use:

```
Cloud Object Storage
```

Options:

* AWS S3
* Cloudflare R2
* Supabase Storage

---

# 13.3 Upload Flow

```mermaid
flowchart TD

A[User Upload]

B[API Validation]

C[Security Scan]

D[Cloud Storage]

E[Database Reference]


A --> B

B --> C

C --> D

D --> E
```

---

# 13.4 File Security

Required protections:

* File type validation
* File size limits
* Malware scanning
* Access permissions
* Secure URLs

---

# 14. Security Architecture

## 14.1 Security Philosophy

Security is a core system requirement.

GURIQ protects:

* User identity
* Personal growth data
* AI memories
* Uploaded documents

---

# 14.2 Security Standards

## JWT Security

Includes:

* Token expiration
* Refresh token rotation
* Secure cookies
* Permission validation

---

## Password Security

Implementation:

* Strong password requirements
* Password hashing
* Salt generation

---

## Input Validation

Every request must validate:

* Data format
* Required fields
* Length limits
* Malicious input

---

## SQL Injection Protection

Protection:

* ORM usage
* Parameterized queries
* Database validation

---

## CORS Protection

Configure:

* Allowed origins
* Secure API access
* Environment-based rules

---

## Rate Limiting

Protect against:

* Abuse
* API flooding
* AI cost explosion

Example:

Normal APIs:

```
100 requests/minute
```

Nova:

```
30 AI requests/day
```

---

# 14.3 AI Security

Nova requires additional protection.

---

## Prompt Injection Protection

Prevent users from manipulating:

* System prompts
* AI rules
* Internal instructions

---

## AI Output Validation

Check:

* Harmful advice
* False information
* Unsafe recommendations

---

## Privacy Protection

Nova should:

* Avoid exposing private information
* Respect user data boundaries
* Store only useful memories

---

# 14.4 Audit Logging

System tracks:

* Authentication events
* Important changes
* Security events
* AI usage

Purpose:

* Debugging
* Security monitoring
* Compliance readiness

---

# 15. Infrastructure Architecture

## 15.1 Initial Production Deployment

Initial architecture:

```
Frontend

↓

Backend API

↓

Database

↓

AI Services
```

---

# 15.2 Deployment Stack

## Frontend

Platform:

```
Vercel
```

Responsibilities:

* Next.js deployment
* CDN delivery
* Frontend scaling

---

## Backend

Initial options:

```
Railway

or

Render
```

Responsibilities:

* API hosting
* Background workers
* Backend services

---

## Database

Use:

```
Managed PostgreSQL
```

Responsibilities:

* Data persistence
* Backups
* Reliability

---

## AI

Initial:

```
Groq API

+

AI Router
```

---

# End of Part 4

```markdown id="guriq-part5"
# 16. DevOps Architecture

## 16.1 DevOps Philosophy

GURIQ should be built with production engineering practices from the beginning.

The goal:

```

Reliable Development

↓

Safe Deployment

↓

Continuous Improvement

```

DevOps ensures:

- Faster development
- Fewer production issues
- Easier collaboration
- Future team scalability

---

# 16.2 Containerization

## Docker

GURIQ uses Docker for consistent environments.

Purpose:

- Same environment locally and in production
- Easier deployment
- Better developer experience
- Future cloud migration support

Architecture:

```

Developer Machine

↓

Docker Container

↓

Production Environment

```

---

# 16.3 Container Structure

Future production containers:

```

GURIQ Infrastructure

Frontend Container

↓

Backend API Container

↓

Worker Container

↓

Database Container

↓

AI Services

```

---

# 17. CI/CD Pipeline

## 17.1 Continuous Integration

Every code change should automatically run:

```

Git Push

↓

Automated Checks

↓

Tests

↓

Build Verification

```

---

# 17.2 Continuous Deployment

After successful validation:

```

Approved Code

↓

Production Deployment

↓

Monitoring

````

---

# 17.3 CI/CD Pipeline Flow

```mermaid
flowchart TD

A[Developer Push]

B[CI Pipeline]

C[Run Tests]

D[Build Application]

E[Security Checks]

F[Deploy]


A --> B

B --> C

C --> D

D --> E

E --> F
````

---

# 18. Testing Architecture

## 18.1 Testing Philosophy

Testing ensures:

* Feature reliability
* Safe updates
* Better user experience

---

# 18.2 Backend Testing

Include:

## Unit Tests

Test:

* Business logic
* Services
* Utilities

---

## API Tests

Test:

* Endpoints
* Authentication
* Permissions
* Responses

---

# 18.3 Frontend Testing

Include:

## Component Testing

Test:

* UI components
* User interactions
* States

---

## End-to-End Testing

Test complete user flows:

Example:

```
Signup

↓

Onboarding

↓

Generate Roadmap

↓

Complete Mission

↓

View Progress
```

---

# 18.4 AI Testing

Special AI evaluation system:

Test:

* Response quality
* Accuracy
* Personalization
* Safety

Metrics:

* User satisfaction
* Goal relevance
* Hallucination rate

---

# 19. Monitoring and Observability

## 19.1 Purpose

Production systems require visibility.

GURIQ must understand:

* What is working
* What is failing
* How users interact
* How AI performs

---

# 19.2 Application Monitoring

Track:

## Errors

Examples:

* API failures
* Frontend crashes
* Database errors

---

## Performance

Track:

* API response time
* Page loading speed
* Database queries

---

## Usage

Track:

* Active users
* Feature usage
* Retention

---

# 19.3 AI Monitoring

Track:

## AI Cost

Measure:

* Token usage
* Model cost
* User AI consumption

---

## AI Performance

Measure:

* Response speed
* Quality
* User feedback

---

## AI Safety

Monitor:

* Unsafe outputs
* Prompt injection attempts
* Incorrect recommendations

---

# 20. Scalability Architecture

## 20.1 Scalability Philosophy

GURIQ should support growth from:

```
100 Users

↓

100,000+ Users

↓

Millions of Users
```

---

# 20.2 Current Architecture

Start with:

```
Modular Monolith

+

Managed Services
```

Benefits:

* Faster development
* Lower complexity
* Easier maintenance

---

# 20.3 Future Microservice Evolution

When required:

Modules can become independent services.

Example:

Current:

```
Backend

├── Nova Module

├── User Module

├── Mission Module
```

Future:

```
Nova Service

User Service

Mission Service

Analytics Service
```

---

# 20.4 Mobile Application Support

API-first architecture enables:

```
Web App

↓

API

↓

Backend

↓

Database
```

Future clients:

* Android App
* iOS App
* Desktop App

---

# 20.5 Multi-Agent AI Future

Future architecture:

```
Nova

↓

AI Agent System

↓

Specialized Agents
```

Examples:

## Learning Agent

Handles:

* Skill learning
* Resources
* Practice

---

## Career Agent

Handles:

* Career paths
* Resume
* Opportunities

---

## Productivity Agent

Handles:

* Scheduling
* Habits
* Execution

---

# 21. Enterprise Readiness

Future capabilities:

* Organization accounts
* Educational institutions
* Team dashboards
* Enterprise analytics
* Advanced permissions

Architecture should support:

* Role-based access control
* Data isolation
* Enterprise security

---

# 22. Final Technical Principles

## Principle 1

GURIQ is AI-native.

Not:

```
Chatbot + Features
```

But:

```
AI Intelligence

+

Growth System

+

User Data Platform
```

---

# Principle 2

User growth data is the core asset.

Everything improves through:

```
User Data

↓

AI Understanding

↓

Better Guidance

↓

Better Outcomes
```

---

# Principle 3

Build simple first, scale intelligently.

Initial:

```
Modular Monolith

+

Managed Infrastructure
```

Future:

```
Distributed Services

+

Advanced AI Platform
```

---

# Principle 4

Nova is the central intelligence layer.

Every major feature connects with Nova:

```
Goals

↓

Roadmaps

↓

Missions

↓

Progress

↓

Career Growth
```

---

# 23. Complete System Overview

```mermaid
flowchart TD

A[User]

B[Frontend]

C[API Layer]

D[Backend Modules]

E[Database]

F[Memory System]

G[Nova AI]

H[AI Providers]


A --> B

B --> C

C --> D

D --> E

D --> G

G --> F

G --> H
```

---

# 24. Final Architecture Statement

GURIQ will be built as:

> An AI-native personal growth operating system that combines intelligent mentorship, personalized learning paths, execution systems, and long-term growth intelligence.

The architecture is designed to support:

* MVP launch
* Startup growth
* Mobile expansion
* Multiple AI agents
* Global scale

---

# End of Complete Technical Specification

