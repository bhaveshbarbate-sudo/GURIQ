```markdown
# GURIQ V2 — API Architecture Specification

Version: 1.0  
Status: Production Architecture Blueprint  
Document Type: Technical Architecture Document

---

# 1. Introduction

## 1.1 Purpose

The GURIQ API Architecture defines how all client applications, backend systems, AI intelligence layers, and data systems communicate with each other.

The API layer acts as the central communication system of GURIQ.

It enables:

- User authentication
- Personal growth management
- Goal tracking
- AI roadmap generation
- Daily mission execution
- Progress evaluation
- Nova AI interactions
- Future mobile applications
- Third-party integrations

GURIQ follows an API-first architecture where every major product capability is accessible through secure and structured APIs.

---

# 2. API Architecture Philosophy

GURIQ is designed as a long-term AI platform, therefore the API architecture follows these principles:

## 2.1 API First

The frontend never directly communicates with:

- Database
- AI providers
- Internal services
- Storage systems

Communication flow:

```

Frontend / Mobile App

↓

GURIQ API

↓

Backend Services

↓

Database + AI Systems

```

---

## 2.2 Secure by Default

Every API request must pass through:

- Authentication
- Authorization
- Validation
- Rate limiting
- Security checks

---

## 2.3 Scalable Architecture

The API system must support:

- Current web application
- Future mobile apps
- AI workloads
- Increasing users
- Enterprise integrations

---

# 3. Selected API Architecture

## 3.1 Architecture Style

GURIQ uses:

```

REST API Architecture

````

Reason:

REST provides:

- Simple development
- Easy debugging
- Mobile compatibility
- Industry-standard patterns
- Clear resource management

---

# 4. High-Level System Architecture

```mermaid
flowchart TD

A[Next.js Web Application]

B[Future Android/iOS Applications]

C[External Integrations]

A --> D[GURIQ API Layer]

B --> D

C --> D

D --> E[Backend Modular Monolith]

E --> F[Authentication Module]

E --> G[User Module]

E --> H[Growth Module]

E --> I[Nova AI Module]

E --> J[Mission Module]

E --> K[Progress Module]

E --> L[Upload Module]

E --> M[Analytics Module]

E --> N[(PostgreSQL Database)]

I --> O[AI Providers]

I --> P[Memory System]

L --> Q[Cloud Storage]
````

---

# 5. Backend Architecture

## 5.1 Backend Pattern

GURIQ uses:

```
Modular Monolith Architecture
```

Reasons:

* Faster development
* Easier deployment
* Clear separation
* Future microservice migration

---

## 5.2 Backend Structure

```
backend/

├── auth/

├── users/

├── goals/

├── skills/

├── roadmaps/

├── missions/

├── progress/

├── nova/

├── memory/

├── uploads/

├── notifications/

├── analytics/

└── shared/
```

---

# 6. API Versioning

## 6.1 Version Strategy

All APIs use version numbers.

Format:

```
/api/v1/
```

Examples:

```
/api/v1/auth/login

/api/v1/users/profile

/api/v1/goals

/api/v1/nova/interact
```

---

## 6.2 Future Versioning

Future breaking changes:

```
/api/v2/
```

Old versions remain active during migration.

---

# 7. Authentication Architecture

## 7.1 Supported Authentication

GURIQ supports:

* Email and password
* Google OAuth
* Apple Login

Username login is not included initially.

---

# 8. JWT Authentication System

## 8.1 Token Architecture

GURIQ uses:

```
Access Token

+

Refresh Token
```

---

## Access Token

Purpose:

API authentication

Duration:

```
15 minutes
```

---

## Refresh Token

Purpose:

Generate new access tokens

Duration:

```
30 days
```

---

## 8.2 Authentication Flow

```mermaid
sequenceDiagram

User->>Frontend: Login

Frontend->>API: Send credentials

API->>Auth Service: Validate user

Auth Service->>Database: Check account

Database-->>Auth Service: User data

Auth Service-->>Frontend: Access + Refresh Tokens

Frontend->>API: Authenticated requests
```

---

# 9. Token Storage

Selected approach:

```
HttpOnly Secure Cookies
```

Benefits:

* Protection against XSS
* Secure browser handling
* Better session management

---

# 10. Core API Modules

---

# 10.1 Authentication APIs

## Register User

```
POST /api/v1/auth/register
```

Purpose:

Create new account.

---

## Login

```
POST /api/v1/auth/login
```

Purpose:

Authenticate user.

---

## Refresh Token

```
POST /api/v1/auth/refresh
```

Purpose:

Generate new access token.

---

## Logout

```
POST /api/v1/auth/logout
```

Purpose:

Invalidate session.

---

# 10.2 User APIs

## Get Profile

```
GET /api/v1/users/profile
```

Returns:

* Identity
* Preferences
* Growth information

---

## Update Profile

```
PATCH /api/v1/users/profile
```

---

# 10.3 Goal APIs

## Create Goal

```
POST /api/v1/goals
```

---

## Get Goals

```
GET /api/v1/goals
```

---

## Update Goal

```
PATCH /api/v1/goals/{id}
```

---

## Delete Goal

```
DELETE /api/v1/goals/{id}
```

---

# 11. Roadmap API Architecture

Roadmaps are one of GURIQ's core systems.

---

## Generate Roadmap

```
POST /api/v1/roadmaps/generate
```

Process:

```
User Goal

↓

Nova AI Analysis

↓

Skill Evaluation

↓

Roadmap Generation

↓

Database Storage

↓

User Response
```

---

## Get Current Roadmap

```
GET /api/v1/roadmaps/current
```

---

## Update Roadmap

```
PATCH /api/v1/roadmaps/{id}
```

### Authentication

Requires a valid JWT bearer token. The authenticated user must own the roadmap identified by `{id}`.

### Request Body

```json
{
  "modification_request": "I want to include AI development."
}
```

The `modification_request` field is the only client-supplied input. It is treated as untrusted natural-language text and is forwarded to Nova for evaluation.

### Ownership Behavior

The endpoint enforces strict ownership:

- If the roadmap does not exist, the API returns `404 Not Found`.
- If the roadmap exists but is owned by a different user, the API also returns `404 Not Found` (ownership-or-existence pattern; no information leakage).

### Nova Mediation

The client never mutates roadmap structure directly. Nova evaluates the modification request against the current roadmap and produces a validated updated roadmap. The validated output is the only structure that is persisted.

### Response

```json
{
  "roadmap": { ... },
  "change_explanation": "Added an AI Development phase ..."
}
```

The `change_explanation` is a deterministic server-side summary of the structural diff between the previous and updated roadmap. It is not generated by the AI.

### HTTP Errors

| Status | Meaning |
|--------|---------|
| 200 | Modification accepted; new version created |
| 401 | Missing or invalid JWT |
| 404 | Roadmap not found or not owned by current user |
| 422 | Modification request failed validation (empty, too short, too long, or Nova output failed defensive validation) |
| 503 | AI provider failure or persistence failure |

### Persistence Semantics

The modification is non-destructive:

- The previous roadmap version is preserved with `is_active = false`.
- A new roadmap version is created with `is_active = true`, an incremented `version_number`, `source = "modification"`, and a `parent_version_id` pointing to the previous version.
- The write is atomic: the deactivation of the old version and the insertion of the new version occur in a single transaction.

---

## Rebuild Roadmap

```
POST /api/v1/roadmaps/rebuild
```

### Authentication

Requires a valid JWT bearer token. The rebuild operates on the authenticated user's current active roadmap.

### Request Body

The request body is optional. When provided, it may contain a `reason` field that is recorded for audit purposes. The rebuild itself does not require any client input.

### Behavior

Rebuild regenerates the user's roadmap from scratch using the user's current profile, goals, and progress. It is used when:

* The user changes goals
* Progress changes significantly
* Nova adapts strategy

### Nova Mediation

Rebuild is fully mediated by Nova. The client cannot supply a new roadmap structure. Nova produces a fresh validated roadmap that replaces the user's current active roadmap.

### Response

```json
{
  "roadmap": { ... },
  "change_explanation": "Rebuilt roadmap from current profile ..."
}
```

### HTTP Errors

| Status | Meaning |
|--------|---------|
| 200 | Rebuild accepted; new version created |
| 401 | Missing or invalid JWT |
| 404 | No active roadmap exists for the current user |
| 422 | Nova output failed defensive validation |
| 503 | AI provider failure or persistence failure |

### Persistence Semantics

Rebuild is non-destructive:

- The previous active roadmap version is preserved with `is_active = false`.
- A new roadmap version is created with `is_active = true`, an incremented `version_number`, `source = "rebuild"`, and a `parent_version_id` pointing to the previous version.
- The write is atomic: the deactivation of the old version and the insertion of the new version occur in a single transaction.

---

# 12. Mission API Architecture

Daily execution system.

---

## Mission Types

GURIQ supports:

1. AI Generated Missions

2. User Created Missions

Both follow the same mission system.

---

## Create Mission

```
POST /api/v1/missions
```

---

## Today's Missions

```
GET /api/v1/missions/today
```

---

## Complete Mission

```
POST /api/v1/missions/{id}/complete
```

---

## Submit Reflection

```
POST /api/v1/missions/{id}/reflection
```

---

---

## Phase 2.9b — Mission Lifecycle Endpoints

The following endpoints implement the Mission Lifecycle Foundation. They are responsible for tracking user action and lifecycle state. They do **NOT** evaluate the quality of the user's work.

### Complete Mission

```
POST /api/v1/missions/{mission_id}/complete
```

**Authentication:** Required (JWT Bearer via `get_current_user`).

**Ownership:** The mission must belong to the authenticated user. If the mission does not exist OR does not belong to the user, the endpoint returns `404 Not Found` (ownership-or-existence pattern; no information leakage).

**Request Contract:** No request body required.

**Response Behavior:**

- `200 OK` — Mission marked as completed. Returns the mission and the attempt.
- The mission's `is_completed` flag is set to `True`.
- A `MissionAttempt` row is created with `status='completed'` and `completed_at` set to the current timestamp.
- If an attempt already exists for the mission, the existing attempt is reused (idempotent).

**Status Codes:**

- `200 OK` — Success.
- `401 Unauthorized` — Missing or invalid authentication.
- `404 Not Found` — Mission does not exist or does not belong to the user.
- `503 Service Unavailable` — Persistence failure.

**Error Behavior:** Domain errors are translated to safe HTTP responses. No SQLAlchemy or provider internals are leaked.

**Security Constraints:**

- Authentication is mandatory.
- Ownership is enforced at the persistence layer.
- The endpoint does not accept any client-supplied mission structure.
- The endpoint does not call the AI provider layer.

---

### Submit Reflection

```
POST /api/v1/missions/{mission_id}/reflection
```

**Authentication:** Required (JWT Bearer via `get_current_user`).

**Ownership:** The mission must belong to the authenticated user. If the mission does not exist OR does not belong to the user, the endpoint returns `404 Not Found`.

**Request Contract:**

```json
{
  "content": "string (1-4000 characters, required)"
}
```

**Response Behavior:**

- `201 Created` — Reflection persisted. Returns the reflection.
- The reflection is attached to the most recent `MissionAttempt` for the mission.
- If no attempt exists for the mission, the request is rejected with `422 Unprocessable Entity` (the user must complete the mission before reflecting on it).

**Status Codes:**

- `201 Created` — Success.
- `401 Unauthorized` — Missing or invalid authentication.
- `404 Not Found` — Mission does not exist or does not belong to the user.
- `422 Unprocessable Entity` — No prior attempt exists, or content is empty / too long / non-string.
- `503 Service Unavailable` — Persistence failure.

**Error Behavior:** Domain errors are translated to safe HTTP responses. No SQLAlchemy or provider internals are leaked.

**Security Constraints:**

- Authentication is mandatory.
- Ownership is enforced at the persistence layer.
- The endpoint does not call the AI provider layer (no Nova reflection evaluation).
- The endpoint does not log sensitive user content.
- The response excludes internal fields (`user_id`, `metadata_json`).

---

### Response Convention

All endpoints follow the standard API response convention:

```json
{
  "success": true,
  "data": { ... }
}
```

Error responses:

```json
{
  "success": false,
  "error": {
    "code": "...",
    "message": "..."
  }
}
```

---

# 13. Progress API Architecture

Progress is measured through the Growth Intelligence System.

---

## Dashboard

```
GET /api/v1/progress/dashboard
```

Returns:

* Goals
* Skills
* Streak
* Achievements

---

## Skill Progress

```
GET /api/v1/progress/skills
```

---

## Streak System

```
GET /api/v1/progress/streak
```

---

## Growth Score

```
GET /api/v1/progress/growth-score
```

Calculation:

```
Growth Score

=

Consistency

+

Skill Development

+

Goal Completion

+

Practice

+

Reflection Quality
```

---

# 14. Nova AI API Architecture

Nova is the core intelligence layer of GURIQ.

---

# 14.1 Nova Interaction API

Endpoint:

```
POST /api/v1/nova/interact
```

---

Nova receives:

```
User Identity

↓

Goals

↓

Skills

↓

Learning History

↓

Progress

↓

AI Memory

↓

Current Request
```

---

Nova capabilities:

* Answer questions
* Give guidance
* Generate tasks
* Evaluate progress
* Modify roadmap
* Challenge decisions

---

# 14.2 Nova Streaming

Nova supports streaming responses.

Technology:

```
Server Sent Events (SSE)
```

Flow:

```
User Request

↓

Nova Processing

↓

Streaming Response

↓

Frontend Display
```

---

# 15. AI Background Processing

Heavy AI operations use background jobs.

Examples:

* Roadmap generation
* Resume analysis
* Skill evaluation

---

Architecture:

```mermaid
flowchart LR

A[API Request]

B[Job Queue]

C[AI Worker]

D[Database Update]

E[Notification]

A --> B

B --> C

C --> D

D --> E
```

---

# 16. File Upload Architecture

GURIQ supports:

* Resume uploads
* Certificates
* Portfolio files
* Documents

Architecture:

```
Frontend

↓

Cloud Storage

↓

Backend receives URL

↓

Database stores reference
```

---

# 17. API Response Standard

Every API follows the same structure.

---

## Success Response

```json
{
 "success": true,
 "data": {}
}
```

---

## Error Response

```json
{
 "success": false,
 "error": {
   "code": "INVALID_REQUEST",
   "message": "Request failed"
 }
}
```

---

Benefits:

* Consistent frontend handling
* Easier debugging
* Better developer experience

---

# 18. Rate Limiting

GURIQ uses API rate limits.

---

General APIs:

```
100 requests/minute
```

---

Nova AI:

```
30 requests/day
```

---

Premium users:

Higher limits.

---

# 19. Security Architecture

GURIQ implements:

## Authentication Security

* JWT security
* Secure cookies
* Password hashing

---

## API Security

* Input validation
* CORS protection
* Rate limiting
* SQL injection protection

---

## AI Security

* Prompt injection protection
* System prompt isolation
* Memory validation

---

## File Security

* File type validation
* Malware scanning

---

## Monitoring

Audit logs track:

* Login events
* Important changes
* AI actions

---

# 20. Future Mobile Compatibility

GURIQ API supports:

* Android
* iOS
* Third-party applications

Architecture:

```
Mobile/Web Clients

↓

GURIQ API

↓

Backend

↓

Database
```

---

# 21. Production Deployment Architecture

Future deployment:

```mermaid
flowchart TD

A[Users]

B[CDN]

C[Frontend]

D[API Gateway]

E[Backend]

F[(PostgreSQL)]

G[AI Services]

H[Cloud Storage]

A --> B

B --> C

C --> D

D --> E

E --> F

E --> G

E --> H
```

---

# 22. Final Architecture Summary

GURIQ V2 API Architecture:

```
REST API

+

Modular Monolith Backend

+

Versioned Endpoints

+

JWT Authentication

+

Secure Cookies

+

Nova AI Streaming

+

Background AI Processing

+

Growth Intelligence APIs

+

Cloud Ready Infrastructure
```

This architecture provides a stable foundation for building GURIQ into a scalable AI Personal Growth Operating System.

```
```
