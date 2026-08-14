# GURIQ Database Architecture

**Project:** GURIQ  
**Document Version:** 2.0  
**Status:** Engineering Specification  
**Database:** PostgreSQL  
**ORM:** Drizzle ORM  
**Last Updated:** August 2026

---

# 1. Purpose

## 1.1 Overview

This document defines the complete database architecture of GURIQ.

The purpose of this architecture is not only to store application data.

GURIQ requires a growth intelligence database capable of understanding:

- Who the user is
- What goals they want to achieve
- What skills they are developing
- How they learn
- How they improve over time
- How Nova should guide them
- What evidence proves their abilities

The database is designed as the foundation for the complete GURIQ ecosystem:

```
Personal Growth

↓

Skill Development

↓

Verified Ability

↓

Portfolio

↓

Career Opportunities

↓

Company Connections
```

---

# 2. Database Philosophy

## 2.1 Growth Intelligence Database

GURIQ uses a Growth Intelligence Database approach.

Traditional applications store:

```
User

↓

Settings

↓

Activity
```

GURIQ stores:

```
User Identity

↓

Personal Understanding

↓

Goals

↓

Skills

↓

Learning History

↓

AI Memory

↓

Progress Intelligence

↓

Achievements

↓

Portfolio Evidence

↓

Future Career Data
```

---

# 2.2 Core Principle

Every important user action should create useful long-term intelligence.

Example:

A user completes a JavaScript mission.

A traditional application stores:

```
Mission Completed = True
```

GURIQ stores:

```
Mission Completed

+

How user solved it

+

Difficulty faced

+

Learning speed

+

Skill improvement

+

AI evaluation

+

Future recommendations
```

---

# 2.3 Database Design Goals

The database must support:

## Personalization

Nova understands every user uniquely.

---

## Adaptation

Roadmaps change based on real progress.

---

## Measurement

Growth is measurable over time.

---

## Evidence

Skills can be proven through projects and achievements.

---

## Scalability

Future features can be added without redesigning the entire database.

---

# 3. Technology Stack

## 3.1 Primary Database

GURIQ uses:

```
PostgreSQL
```

Reasons:

- Open source
- Reliable
- Scalable
- Strong relational capabilities
- Supports complex relationships
- Industry standard

---

## 3.2 Database ORM

GURIQ uses:

```
Drizzle ORM
```

Reasons:

- Type-safe database queries
- Excellent TypeScript integration
- Lightweight compared to heavier ORMs
- Good developer experience
- Suitable for startup-scale development

---

# 4. Database Architecture Overview

The database is divided into multiple domains.

```
+------------------------------------------------+
|                 GURIQ DATABASE                 |
+------------------------------------------------+

                    |
                    |

+-------------------+----------------------------+
|                                                |
| Identity Domain                                |
|                                                |
| Users                                          |
| Authentication                                 |
| Profiles                                       |
+------------------------------------------------+

                    |

+------------------------------------------------+

| Growth Intelligence Domain                    |

| Goals                                          |
| Skills                                         |
| Learning History                               |
| AI Memory                                      |
| Analytics                                      |

+------------------------------------------------+

                    |

+------------------------------------------------+

| Execution Domain                               |

| Roadmaps                                       |
| Milestones                                     |
| Missions                                       |
| Submissions                                    |
| Reflections                                    |

+------------------------------------------------+

                    |

+------------------------------------------------+

| Achievement Domain                             |

| Growth Score                                   |
| XP                                             |
| Levels                                         |
| Achievements                                   |

+------------------------------------------------+

                    |

+------------------------------------------------+

| Knowledge Domain                               |

| Library                                        |
| Resources                                      |
| Notes                                          |
| Projects                                       |
| Portfolio                                      |

+------------------------------------------------+

                    |

+------------------------------------------------+

| Future Expansion Domain                        |

| Companies                                      |
| Jobs                                           |
| Certifications                                 |

+------------------------------------------------+
```

---

# 5. Core Data Relationship Model

High-level relationship:

```mermaid
erDiagram

USER ||--|| USER_PROFILE : has

USER ||--o{ GOAL : creates

USER ||--o{ USER_SKILL : develops

USER ||--o{ ROADMAP : follows

ROADMAP ||--o{ MILESTONE : contains

MILESTONE ||--o{ MISSION : generates

MISSION ||--o{ MISSION_ATTEMPT : tracks

MISSION_ATTEMPT ||--o{ REFLECTION : includes

MISSION_ATTEMPT ||--o{ AI_EVALUATION : receives

USER ||--o{ GROWTH_RECORD : creates

USER ||--o{ ACHIEVEMENT_UNLOCK : earns

USER ||--o{ PROJECT : builds

PROJECT ||--o{ PORTFOLIO_ITEM : creates

USER ||--o{ NOVA_MEMORY : stores
```

---

# 6. Data Domain Explanation

## 6.1 Identity Domain

Purpose:

Manage who the user is.

Contains:

- Authentication information
- Personal information
- Account preferences

Tables:

```
users

user_profiles

user_settings
```

---

## 6.2 Growth Intelligence Domain

Purpose:

Understand user development.

Contains:

- Goals
- Skills
- Learning patterns
- AI memory
- Behaviour insights

Tables:

```
goals

skills

user_skills

nova_memory

user_analytics
```

---

## 6.3 Execution Domain

Purpose:

Convert goals into action.

Contains:

- Roadmaps
- Milestones
- Daily missions
- Attempts
- Reflections

Tables:

```
roadmaps

milestones

missions

mission_attempts

reflections
```

---

## 6.4 Achievement Domain

Purpose:

Track measurable growth.

Contains:

- XP
- Levels
- Achievements
- Growth history

Tables:

```
growth_scores

xp_transactions

achievements

user_achievements
```

---

## 6.5 Knowledge Domain

Purpose:

Create a personal learning system.

Contains:

- Books
- Resources
- Notes
- Projects
- Portfolio

Tables:

```
library_items

notes

projects

portfolio_items
```

---

# 7. Database Design Principles

## 7.1 Data Ownership

Every user-generated record must belong to a user.

Example:

```
User

↓

Goal

↓

Roadmap

↓

Mission

↓

Progress
```

---

## 7.2 Historical Preservation

Important growth data should not be overwritten.

Example:

Incorrect:

```
Skill Level = Advanced
```

Correct:

```
January:

Beginner


March:

Intermediate


June:

Advanced
```

Historical data creates intelligence.

---

## 7.3 Future Compatibility

The database should support future features without major restructuring.

Prepared areas:

- Certifications
- Job matching
- Company profiles
- Skill verification
- AI career intelligence

---

# 8. Database Success Criteria

The database architecture is successful when:

- Nova can personalize experiences.
- User growth can be measured.
- Skills can be tracked.
- Progress history is preserved.
- Projects can become portfolio evidence.
- Future career systems can be added.
- User privacy remains protected.

---

**End of Part 1**

Next section:

Part 2 will define:

- Authentication database
- Users table
- User profile schema
- Settings architecture
- Goals database
- Advanced skill intelligence system
---

# 9. Identity Domain Architecture

## 9.1 Purpose

The Identity Domain manages the user's account, authentication, personal profile, and preferences.

A critical architectural decision:

Authentication data and growth intelligence data are stored separately.

Reason:

Authentication answers:

> "Who can access this account?"

Growth Profile answers:

> "Who is this person and how can GURIQ help them grow?"

---

# 10. Authentication Data Model

## 10.1 Authentication Separation

Authentication information should remain isolated from personal growth information.

Architecture:

```
Authentication Layer

↓

User Account

↓

Growth Profile
```

---

# 10.2 Users Table

## Purpose

Stores secure account-level information.

Example schema:

```
users

id

email

password_hash

auth_provider

email_verified

account_status

created_at

updated_at

last_login_at
```

---

## Field Explanation

| Field | Purpose |
|---|---|
| id | Unique user identifier |
| email | User login identity |
| password_hash | Encrypted password storage |
| auth_provider | Email, Google, future providers |
| email_verified | Verification status |
| account_status | Active, suspended, deleted |
| created_at | Account creation time |
| updated_at | Last modification |
| last_login_at | Activity tracking |

---

# 10.3 Authentication Provider Support

The architecture supports:

V1:

```
Email + Password

Google Login
```

Future:

```
Phone Authentication

Additional OAuth Providers
```

---

# 10.4 Account Status Management

User accounts can exist in states:

```
Active

↓

Inactive

↓

Suspended

↓

Deleted
```

The system should avoid permanently removing records immediately.

Soft deletion should be preferred.

---

# 11. User Growth Profile Architecture

## 11.1 Purpose

The user profile represents the user's identity inside GURIQ.

It stores information required for personalization.

---

# 11.2 User Profile Table

Example:

```
user_profiles

id

user_id

name

age_range

current_situation

bio

learning_style

preferred_language

availability_hours

created_at

updated_at
```

---

# 11.3 Profile Information Categories

## Identity Information

Examples:

```
Name

Current situation

Background
```

---

## Learning Information

Examples:

```
Learning preference

Available time

Preferred resources
```

---

## Personalization Information

Examples:

```
Motivation style

Challenges

Strengths
```

---

# 11.4 User Settings Table

Purpose:

Stores user-controlled preferences.

Example:

```
user_settings

id

user_id

theme

notification_preferences

language

privacy_settings

nova_personality_preference

created_at

updated_at
```

---

# 12. Privacy Architecture

## 12.1 User Data Control

Users should control:

- Personal information
- AI memory visibility
- Export data
- Account deletion

---

# 12.2 Data Export Support

The database should allow exporting:

```
Profile Data

Goals

Skills

Projects

Progress History

Achievements

Learning Records
```

---

# 12.3 Account Deletion

Deletion flow:

```
User Request

↓

Identity Verification

↓

Data Export Option

↓

Deletion Confirmation

↓

Account Deactivation

↓

Data Removal Process
```

---

# 13. Goal Management Architecture

## 13.1 Goal Philosophy

Goals are the foundation of GURIQ.

Every roadmap, mission, and recommendation should connect back to a user's goal.

---

# 13.2 Goal Hierarchy

GURIQ supports:

```
User

|

Primary Goal

|

Secondary Goals
```

---

# 13.3 Goals Table

Example:

```
goals

id

user_id

title

description

category

goal_type

target_skill

timeline

difficulty

status

progress_percentage

priority

created_at

updated_at
```

---

# 13.4 Goal Fields

| Field | Purpose |
|-|-|
| title | Goal name |
| description | User explanation |
| category | Career, Skill, Personal |
| target_skill | Related ability |
| timeline | Expected duration |
| difficulty | Required effort |
| status | Active, completed, paused |
| progress_percentage | Current completion |

---

# 13.5 Goal Status Lifecycle

```mermaid
stateDiagram-v2

[*] --> Created

Created --> Active

Active --> Paused

Active --> Completed

Paused --> Active

Active --> Cancelled
```

---

# 13.6 Primary Goal Logic

Each user can have:

```
1 Primary Goal

+

Multiple Secondary Goals
```

Example:

Primary:

```
Become AI Engineer
```

Secondary:

```
Improve Communication

Build Personal Brand

Learn Business
```

---

# 14. Skill Intelligence Architecture

## 14.1 Purpose

Skills are a core intelligence layer of GURIQ.

Unlike traditional learning apps, GURIQ tracks:

```
Learning

↓

Practice

↓

Evidence

↓

Evaluation

↓

Ability
```

---

# 14.2 Skill Database Philosophy

Skills should not only represent knowledge.

They represent demonstrated ability.

---

# 14.3 Skills Table

Global skill catalog.

Example:

```
skills

id

name

category

description

created_at
```

Examples:

```
JavaScript

Python

Communication

Leadership

Design Thinking
```

---

# 14.4 User Skills Table

Tracks individual user development.

Example:

```
user_skills

id

user_id

skill_id

current_level

growth_percentage

confidence_score

last_evaluated

created_at

updated_at
```

---

# 14.5 Skill Levels

Example:

```
Beginner

↓

Developing

↓

Intermediate

↓

Advanced

↓

Expert
```

---

# 14.6 Skill Evidence System

Future-ready architecture:

```
User Skill

↓

Evidence

↓

Project

↓

AI Evaluation

↓

Verified Ability
```

Evidence examples:

- Projects
- Mission submissions
- Certifications
- Real-world work

---

# 14.7 Skill Growth Tracking

Skill changes should be historical.

Example:

Incorrect:

```
React Level = Advanced
```

Correct:

```
January:

Beginner


March:

Intermediate


June:

Advanced
```

---

# 15. Identity Domain Acceptance Criteria

The Identity System is complete when:

✓ Authentication is separated from profile data.

✓ Users can securely create accounts.

✓ Profiles support personalization.

✓ Privacy controls exist.

✓ Goals support primary and secondary objectives.

✓ Skills can be tracked independently.

✓ Skill history can prove growth.

---

**End of Part 2**

Next section:

Part 3 will define:

- Nova Memory Architecture
- AI Intelligence Storage
- User Behaviour Analytics
- Learning History
- Growth Pattern Data
- How Nova remembers and adapts over time
---

# 16. Nova AI Intelligence Architecture

## 16.1 Purpose

Nova is not designed as a simple conversational AI.

Nova becomes more valuable over time because it understands:

- User identity
- Goals
- Learning patterns
- Strengths
- Weaknesses
- Past decisions
- Progress history
- Personal growth journey

The database must allow Nova to build a continuously improving understanding of every user.

---

# 16.2 Nova Memory Philosophy

GURIQ uses a Hybrid Memory Architecture.

The system combines:

```
Short-Term Memory

+

Long-Term Growth Memory
```

---

# 16.3 Memory Architecture Overview

```mermaid
flowchart TD

A[User Interaction]

-->

B[Conversation Processing]

-->

C[Memory Analysis]

-->

D{Important Information?}

-->

|Yes|

E[Store Memory]

-->

F[Future Personalization]


D

-->

|No|

G[Temporary Context Only]
```

---

# 17. Short-Term Memory System

## 17.1 Purpose

Short-term memory maintains context during active interactions.

Example:

User:

```
I want to learn React.
```

Later in the same conversation:

```
How should I practice it?
```

Nova understands the reference.

---

# 17.2 Short-Term Memory Data

Example:

```
conversation_sessions

id

user_id

started_at

ended_at

context_summary

created_at
```

---

# 17.3 Conversation Messages

Example:

```
conversation_messages

id

session_id

role

content

timestamp

metadata
```

Roles:

```
User

Nova

System
```

---

# 18. Long-Term Growth Memory

## 18.1 Purpose

Long-term memory stores meaningful information that improves future guidance.

Examples:

```
User prefers project-based learning.

User struggles with consistency.

User learns better through visual explanations.

User wants to become a software engineer.

User changed career direction.
```

---

# 18.2 Nova Memory Table

Example:

```
nova_memory

id

user_id

memory_type

memory_content

importance_score

source

created_at

updated_at
```

---

# 18.3 Memory Types

The system categorizes memories.

## Personal Understanding

Examples:

```
Motivation

Learning preferences

Personality patterns
```

---

## Skill Understanding

Examples:

```
Strong in logic

Needs improvement in communication
```

---

## Goal Understanding

Examples:

```
Wants startup career

Interested in AI
```

---

## Behaviour Patterns

Examples:

```
Usually studies at night

Completes short tasks better
```

---

# 19. Memory Importance System

Not every conversation should become memory.

Nova evaluates importance.

Example:

Temporary:

```
What is React?
```

No permanent storage.

---

Important:

```
I always lose motivation after one week.

I prefer learning by building projects.
```

Stored.

---

# 19.1 Memory Priority Levels

```
Low

↓

Medium

↓

High

↓

Critical
```

Critical memories include:

- Major goals
- Career decisions
- Personal learning patterns
- Important limitations

---

# 20. Memory Update Lifecycle

```mermaid
flowchart TD

A[User Conversation]

-->

B[AI Analysis]

-->

C[Extract Information]

-->

D[Check Existing Memory]

-->

E[Update/Create Memory]

-->

F[Future Nova Personalization]
```

---

# 21. User Learning History Database

## 21.1 Purpose

Learning history records the complete journey of the user.

This allows Nova to answer:

"How did this person improve?"

---

# 21.2 Learning Events Table

Example:

```
learning_events

id

user_id

event_type

skill_id

related_goal

description

impact_score

created_at
```

---

# 21.3 Learning Event Types

Examples:

```
Started Skill

Completed Mission

Built Project

Failed Attempt

Improved Ability

Changed Goal

Completed Course
```

---

# 22. Behaviour Intelligence System

## 22.1 Purpose

GURIQ should understand how each user works best.

Examples:

```
User learns faster with projects.

User completes more tasks in mornings.

User struggles with long sessions.

User prefers videos over documentation.
```

---

# 22.2 User Analytics Table

Example:

```
user_analytics

id

user_id

metric_type

metric_value

confidence_score

generated_at
```

---

# 22.3 Analytics Categories

## Learning Behaviour

Tracks:

- Learning speed
- Completion patterns
- Preferred resources

---

## Productivity Behaviour

Tracks:

- Consistency
- Active periods
- Mission completion

---

## Skill Development Behaviour

Tracks:

- Improvement rate
- Difficulty adaptation
- Strength areas

---

# 23. AI Insight Generation

Nova can generate insights from stored intelligence.

Example:

Input:

```
Mission history

+

Skill progress

+

User behaviour
```

Output:

```
You improve 30% faster when building projects.

Your consistency improves when tasks are under 60 minutes.

Consider increasing your project difficulty.
```

---

# 24. Vector Memory Future Architecture

## 24.1 Future Compatibility

As GURIQ grows, memory can evolve into semantic search.

Future architecture:

```
PostgreSQL

+

Vector Database

+

Embedding System
```

---

# 24.2 Purpose

Allows Nova to retrieve:

- Relevant past conversations
- Similar problems
- Previous decisions
- Growth patterns

---

# 25. AI Data Privacy

## 25.1 Principle

AI memory belongs to the user.

The system must provide:

- Memory transparency
- User control
- Data deletion
- Export capability

---

# 25.2 Memory Visibility

Users should be able to view selected memory categories.

Example:

Visible:

```
Learning preference

Current goals

Skills
```

Restricted:

```
Internal AI reasoning

System calculations
```

---

# 26. Nova Intelligence Acceptance Criteria

The AI intelligence database is complete when:

✓ Nova can remember important user information.

✓ Temporary conversations are separated from permanent memories.

✓ User growth history is preserved.

✓ Behaviour patterns can improve recommendations.

✓ Future vector memory integration is possible.

✓ Users maintain privacy control.

---

**End of Part 3**

Next section:

Part 4 will define:

- Roadmap database
- Milestones
- Daily missions
- Mission attempts
- Submissions
- Reflections
- AI evaluation records
- Growth score system
- XP and achievement architecture
---

# 27. Execution Domain Architecture

## 27.1 Purpose

The Execution Domain converts user goals into measurable action.

GURIQ does not only tell users what they should learn.

It creates:

```
Goal

↓

Roadmap

↓

Milestones

↓

Daily Missions

↓

Practice

↓

Reflection

↓

AI Evaluation

↓

Growth
```

---

# 28. Roadmap Architecture

## 28.1 Roadmap Philosophy

A roadmap is the strategic plan created by Nova.

It defines:

- What the user should achieve
- How long it may take
- Which skills are required
- Which milestones represent progress

---

# 28.2 Roadmap Database Structure

Architecture:

```
Goal

↓

Roadmap

↓

Phases

↓

Milestones

↓

Missions

↓

Progress
```

---

# 28.3 Roadmaps Table

Example:

```
roadmaps

id

user_id

goal_id

title

description

duration

status

progress_percentage

created_by

created_at

updated_at
```

---

# 28.4 Roadmap Fields

| Field | Purpose |
|-|-|
| title | Roadmap name |
| description | Overall strategy |
| duration | Estimated completion time |
| status | Active, completed, paused |
| progress_percentage | Overall progress |
| created_by | Nova or user |

---

# 28.5 Roadmap Lifecycle

```mermaid
stateDiagram-v2

[*] --> Generated

Generated --> Active

Active --> Adjusted

Adjusted --> Active

Active --> Completed

Active --> Paused
```

---

# 29. Roadmap Phase Architecture

## 29.1 Purpose

Large goals are divided into manageable phases.

Example:

Goal:

```
Become Frontend Developer
```

Roadmap:

```
Phase 1:

HTML + CSS


Phase 2:

JavaScript


Phase 3:

React


Phase 4:

Projects + Portfolio
```

---

# 29.2 Roadmap Phases Table

Example:

```
roadmap_phases

id

roadmap_id

title

description

order_number

status

progress_percentage

created_at
```

---

# 30. Milestone System

## 30.1 Purpose

Milestones represent meaningful achievements.

Example:

Instead of:

```
Complete JavaScript
```

A milestone:

```
Build an interactive web application using JavaScript.
```

---

# 30.2 Milestones Table

Example:

```
milestones

id

phase_id

title

description

target_skill

completion_requirements

status

completed_at
```

---

# 30.3 Milestone Completion

A milestone can require:

- Mission completion
- Project completion
- AI evaluation
- Reflection quality

---

# 31. Daily Mission Architecture

## 31.1 Purpose

Daily missions are the execution layer.

They convert learning plans into daily actions.

---

# 31.2 Mission Structure

Example:

```
Mission:

Build Navigation Bar


Learning:

Flexbox


Practice:

Create responsive layout


Build:

Complete mini project


Reflect:

Explain what you learned
```

---

# 31.3 Missions Table

Example:

```
missions

id

milestone_id

title

description

mission_type

difficulty

estimated_time

required_skill

status

created_at
```

---

# 31.4 Mission Types

Supported:

```
Learning

Practice

Project

Reflection

Assessment

Review
```

---

# 31.5 Mission Difficulty

Levels:

```
Beginner

Intermediate

Advanced
```

Difficulty can adapt based on:

- User performance
- Previous failures
- Growth speed

---

# 32. Mission Attempt System

## 32.1 Purpose

A mission is not just completed or incomplete.

GURIQ tracks the journey.

---

# 32.2 Mission Attempts Table

Example:

```
mission_attempts

id

mission_id

user_id

started_at

completed_at

attempt_number

status

created_at
```

---

# 32.3 Attempt Status

```
Started

↓

In Progress

↓

Submitted

↓

Evaluated

↓

Completed
```

---

# 33. Submission System

## 33.1 Purpose

Users prove their work.

Different missions require different evidence.

---

# 33.2 Submission Table

Example:

```
mission_submissions

id

attempt_id

submission_type

content

file_url

github_url

created_at
```

---

# 33.3 Submission Types

Examples:

```
Text Reflection

File Upload

GitHub Repository

Project Link

Screenshot

Video Explanation
```

---

# 34. Reflection System

## 34.1 Purpose

Reflection helps users understand their own learning.

---

# 34.2 Reflection Table

Example:

```
reflections

id

attempt_id

user_response

difficulty_faced

learning_summary

confidence_rating

created_at
```

---

# 34.3 Reflection Questions

Examples:

```
What did you learn?

What was difficult?

What would you improve?

What is your next step?
```

---

# Phase 2.9b — Mission Lifecycle Tables (Implemented Schema)

> **Status:** Phase 2.9b — Mission Lifecycle Foundation is COMPLETE.
>
> This section documents the **implemented** schema for the
> `mission_attempts` and `reflections` tables as of Phase 2.9b.
> The conceptual design described in sections 32 and 34 above
> remains valid; this section is the authoritative reference for
> the columns, types, and relationships that are actually
> persisted by the backend.

---

## Phase 2.9b.1 Purpose

Phase 2.9b introduces the persistence foundation for the mission
lifecycle:

```
Mission → Attempt → Completion → Reflection
```

Phase 2.9b is responsible for:

- Tracking user action and lifecycle state.
- Persisting mission attempts.
- Persisting user-authored reflections.
- Enforcing authentication and ownership boundaries.
- Enforcing idempotency and state safety.

Phase 2.9b is **NOT** responsible for:

- Evaluating the quality of the user's work.
- Nova reflection evaluation.
- AI evaluation, growth score, XP, streaks, achievements, weekly
  reviews, or gamification.

---

## Phase 2.9b.2 Relationships

The Phase 2.9b tables extend the existing Execution Domain
relationships documented in section 5:

```
MISSION ||--o{ MISSION_ATTEMPT : tracks
MISSION_ATTEMPT ||--o{ REFLECTION : includes
```

- A `Mission` has zero or more `MissionAttempt` rows.
- A `MissionAttempt` has zero or more `Reflection` rows.
- A `Reflection` always belongs to exactly one `MissionAttempt`
  and exactly one `Mission`.

---

## Phase 2.9b.3 `mission_attempts` Table (Implemented)

The `mission_attempts` table persists a single attempt by the user
to complete a `Mission`. It tracks the lifecycle state of the
mission for the user.

### Columns

| Column          | Type           | Nullable | Default                  | Notes                                                                 |
|-----------------|----------------|----------|--------------------------|-----------------------------------------------------------------------|
| `id`            | INTEGER (PK)   | NO       | (auto)                   | Primary key.                                                          |
| `user_id`       | INTEGER (FK)   | NO       | —                        | FK → `users.id` (ON DELETE CASCADE). Server-owned. NEVER exposed.     |
| `mission_id`    | INTEGER (FK)   | NO       | —                        | FK → `missions.id` (ON DELETE CASCADE). Server-owned. NEVER exposed.  |
| `status`        | VARCHAR(32)    | NO       | `'started'`              | One of `'started'`, `'completed'`, `'abandoned'`. Exposed to clients. |
| `started_at`    | TIMESTAMP      | NO       | `datetime.utcnow`        | When the attempt was started (UTC). Exposed to clients.               |
| `completed_at`  | TIMESTAMP      | YES      | NULL                     | When the attempt was completed (UTC). NULL while in progress.         |
| `abandoned_at`  | TIMESTAMP      | YES      | NULL                     | When the attempt was abandoned (UTC). NULL while in progress.         |
| `metadata_json` | JSONB          | NO       | `{{}}`                   | Future extensibility. Currently always an empty dict. NEVER exposed.  |
| `created_at`    | TIMESTAMP      | NO       | `datetime.utcnow`        | When the row was created (UTC). Exposed to clients.                   |
| `updated_at`    | TIMESTAMP      | NO       | `datetime.utcnow`        | When the row was last updated (UTC). Exposed to clients.              |

### Indexes

- Primary key index on `id`.
- Index on `user_id` (ownership queries).
- Index on `mission_id` (mission-scoped queries).

### Foreign Keys

- `user_id` → `users.id` (ON DELETE CASCADE).
- `mission_id` → `missions.id` (ON DELETE CASCADE).

### ORM Relationships

- `Mission.attempts` → 1:N with `MissionAttempt` (cascade
  `all, delete-orphan`).
- `MissionAttempt.mission` → N:1 with `Mission`.
- `MissionAttempt.user` → N:1 with `User`.
- `MissionAttempt.reflections` → 1:N with `Reflection` (cascade
  `all, delete-orphan`).

### Status Lifecycle

```
started → completed
started → abandoned
```

- `started` is the initial state when an attempt is created.
- `completed` is set by the completion endpoint
  (`POST /api/v1/missions/{mission_id}/complete`).
- `abandoned` is reserved for future use; Phase 2.9b does not
  expose an abandon endpoint.

### Idempotency

The completion endpoint is idempotent: if a `MissionAttempt` for
the given `(user_id, mission_id)` already exists in the
`completed` state, the endpoint returns the existing attempt
without creating a new row or mutating state.

---

## Phase 2.9b.4 `reflections` Table (Implemented)

The `reflections` table persists a user-authored reflection
attached to a `MissionAttempt`.

### Columns

| Column          | Type           | Nullable | Default                  | Notes                                                                 |
|-----------------|----------------|----------|--------------------------|-----------------------------------------------------------------------|
| `id`            | INTEGER (PK)   | NO       | (auto)                   | Primary key.                                                          |
| `user_id`       | INTEGER (FK)   | NO       | —                        | FK → `users.id` (ON DELETE CASCADE). Server-owned. NEVER exposed.     |
| `mission_id`    | INTEGER (FK)   | NO       | —                        | FK → `missions.id` (ON DELETE CASCADE). Server-owned. NEVER exposed.  |
| `attempt_id`    | INTEGER (FK)   | NO       | —                        | FK → `mission_attempts.id` (ON DELETE CASCADE). Server-owned.         |
| `content`       | TEXT           | NO       | —                        | User-authored reflection text. Exposed to clients.                    |
| `metadata_json` | JSONB          | NO       | `{{}}`                   | Future extensibility. Currently always an empty dict. NEVER exposed.  |
| `created_at`    | TIMESTAMP      | NO       | `datetime.utcnow`        | When the row was created (UTC). Exposed to clients.                   |
| `updated_at`    | TIMESTAMP      | NO       | `datetime.utcnow`        | When the row was last updated (UTC). Exposed to clients.              |

### Indexes

- Primary key index on `id`.
- Index on `user_id` (ownership queries).
- Index on `mission_id` (mission-scoped queries).

### Foreign Keys

- `user_id` → `users.id` (ON DELETE CASCADE).
- `mission_id` → `missions.id` (ON DELETE CASCADE).
- `attempt_id` → `mission_attempts.id` (ON DELETE CASCADE).

### ORM Relationships

- `MissionAttempt.reflections` → 1:N with `Reflection` (cascade
  `all, delete-orphan`).
- `Reflection.attempt` → N:1 with `MissionAttempt`.
- `Reflection.mission` → N:1 with `Mission`.
- `Reflection.user` → N:1 with `User`.

### Content Constraints

- `content` is required (NOT NULL).
- `content` length is bounded by the Pydantic schema
  (`MIN_REFLECTION_LEN = 1`, `MAX_REFLECTION_LEN = 4000`).
- Phase 2.9b does NOT evaluate the quality of `content`.

---

## Phase 2.9b.5 Ownership and Security

- `user_id` is the server-owned ownership field. The client can
  NEVER supply or modify it. It is always derived from the
  authenticated `User` via the `get_current_user` dependency.
- `mission_id` and `attempt_id` are server-resolved from the URL
  path and ownership-checked before any read or write.
- A nonexistent or foreign-owned `mission_id` returns 404 (not
  403) to avoid leaking the existence of other users' resources.
- Domain errors are translated to safe HTTP responses; no
  SQLAlchemy or provider internals are leaked to clients.

---

## Phase 2.9b.6 Production vs. Verification Schema

- **Production (PostgreSQL):** `metadata_json` is a native
  `JSONB` column. All other columns use their declared types.
- **Verification (SQLite in-memory):** The verification scripts
  install a JSONB compilation shim so that the same SQLAlchemy
  model definitions can be exercised against SQLite. This shim
  is **only** used by `_verify_phase29b.py` and earlier
  verification scripts; it is NOT part of the production schema.

---

## Phase 2.9b.7 Deferred Features

The following are explicitly OUT OF SCOPE for Phase 2.9b and are
deferred to later phases:

- Nova reflection evaluation.
- AI evaluation of attempts or reflections.
- Growth score, XP, streaks, achievements, weekly reviews.
- Gamification.
- Frontend UI for completion or reflection.
- Notifications.
- Mission recommendation improvements.
- New AI provider functionality.
- `abandoned` state transition endpoint (the column exists but
  no endpoint mutates it in Phase 2.9b).

---

# 35. AI Evaluation System

## 35.1 Purpose

Nova evaluates progress beyond completion.

---

# 35.2 AI Evaluation Table

Example:

```
ai_evaluations

id

attempt_id

evaluation_type

score

feedback

improvement_area

created_at
```

---

# 35.3 Evaluation Factors

Nova evaluates:

```
Task Quality

Understanding

Problem Solving

Consistency

Improvement
```

---

# 36. Growth Score Architecture

## 36.1 Purpose

Growth Score represents overall user development.

It is not only based on completed tasks.

---

# 36.2 Growth Score Formula

Concept:

```
Growth Score

=

Mission Completion

+

Reflection Quality

+

AI Evaluation

+

Consistency

+

Skill Improvement
```

---

# 36.3 Growth Records Table

Example:

```
growth_records

id

user_id

score

reason

source

created_at
```

---

# 36.4 Growth History

Growth should never overwrite previous values.

Example:

```
January:

45


February:

58


March:

72
```

---

# 37. XP and Level System

## 37.1 Purpose

Gamification encourages consistency.

---

# 37.2 XP Transactions Table

Example:

```
xp_transactions

id

user_id

amount

source

description

created_at
```

---

# 37.3 XP Sources

Examples:

```
Mission Completion

Project Completion

Consistency

Weekly Review

Skill Improvement
```

---

# 38. Execution Domain Acceptance Criteria

The execution system is complete when:

✓ Goals can create roadmaps.

✓ Roadmaps contain structured phases.

✓ Milestones represent real progress.

✓ Missions create daily execution.

✓ Users can submit evidence.

✓ Nova can evaluate progress.

✓ Growth Score reflects improvement.

✓ Historical progress is preserved.

---

**End of Part 4**

Next section:

Part 5 will define:

- Achievements
- Levels
- Personal Library
- Notes
- Resources
- Projects
- Portfolio System
- Future Job Marketplace Architecture
---

# 39. Achievement System Architecture

## 39.1 Purpose

Achievements represent important moments in a user's growth journey.

They are not only rewards.

They create:

- Motivation
- Progress visibility
- Identity building
- Proof of consistency

---

# 39.2 Achievement Philosophy

GURIQ should celebrate meaningful growth.

Examples:

```
Completed first mission

Built first project

Maintained 30-day streak

Mastered first skill

Completed first roadmap
```

---

# 39.3 Achievement Database Design

The system uses a database-driven achievement architecture.

Structure:

```
Achievement Rules

↓

Achievement Unlock

↓

User Achievement
```

---

# 39.4 Achievements Table

Example:

```
achievements

id

title

description

category

requirement_type

requirement_value

icon

created_at
```

---

# 39.5 Achievement Categories

Examples:

```
Learning

Consistency

Skills

Projects

Growth

Milestones
```

---

# 39.6 User Achievements Table

Example:

```
user_achievements

id

user_id

achievement_id

unlocked_at

progress_data
```

---

# 40. Level System Architecture

## 40.1 Purpose

Levels provide users with a visible representation of growth.

---

# 40.2 Level Philosophy

Levels should represent development, not competition.

Example:

```
Explorer

↓

Learner

↓

Builder

↓

Creator

↓

Expert
```

---

# 40.3 User Level Data

Example:

```
user_levels

id

user_id

current_level

total_xp

updated_at
```

---

# 41. Personal Knowledge System Architecture

## 41.1 Purpose

The Library is not a bookmark system.

It is a personal knowledge management system.

It stores:

```
Resources

↓

Notes

↓

Projects

↓

Learning History

↓

Knowledge Growth
```

---

# 42. Library Architecture

## 42.1 Library Items Table

Example:

```
library_items

id

user_id

type

title

description

source_url

category

status

created_at
```

---

# 42.2 Library Item Types

Supported:

```
Books

Articles

Videos

Courses

Documentation

Tools

References
```

---

# 42.3 Resource Recommendation System

Nova can recommend resources based on:

```
Current Goal

Skill Gap

Learning Style

Progress History
```

Example:

User goal:

```
Learn Python
```

Nova recommends:

```
Book

Documentation

Practice Platform

Project Idea
```

---

# 43. Notes System

## 43.1 Purpose

Users should build their own knowledge database.

---

# 43.2 Notes Table

Example:

```
notes

id

user_id

title

content

related_skill

related_project

created_at

updated_at
```

---

# 43.3 Note Relationships

Notes can connect with:

```
Skills

Projects

Resources

Missions
```

---

# 44. Project System Architecture

## 44.1 Purpose

Projects are proof of ability.

A user saying:

"I know React"

has less value than:

"I built three React applications."

---

# 44.2 Project Philosophy

GURIQ tracks:

```
Learning

↓

Building

↓

Evaluation

↓

Portfolio
```

---

# 44.3 Projects Table

Example:

```
projects

id

user_id

title

description

category

status

difficulty

started_at

completed_at

created_at
```

---

# 44.4 Project Skill Relationship

A project can demonstrate multiple skills.

Example:

```
Project:

AI Chat Application


Skills:

React

TypeScript

API Integration

UI Design
```

---

# 44.5 Project Skills Table

Example:

```
project_skills

id

project_id

skill_id

skill_usage_level
```

---

# 45. Portfolio Architecture

## 45.1 Purpose

The portfolio system transforms user work into professional evidence.

Future purpose:

- Job opportunities
- Company matching
- Skill verification

---

# 45.2 Portfolio Item Table

Example:

```
portfolio_items

id

user_id

project_id

title

description

visibility

featured

created_at
```

---

# 45.3 Portfolio Visibility

Options:

```
Private

Public

Company Visible
```

---

# 45.4 Portfolio Data

A portfolio item can contain:

```
Project Information

Skills Used

Images

Links

GitHub Repository

AI Evaluation

Achievements Connected
```

---

# 46. Future Career Ecosystem Architecture

## 46.1 Purpose

GURIQ should be prepared for future career features.

However, these systems should not be implemented in V1.

The database should only reserve architecture.

---

# 46.2 Future Job Marketplace

Future entities:

```
Companies

↓

Job Requirements

↓

Required Skills

↓

User Skill Profiles

↓

Matching System
```

---

# 46.3 Future Company Database

Possible future table:

```
companies

id

name

industry

description

created_at
```

---

# 46.4 Future Job Database

Possible future table:

```
jobs

id

company_id

title

description

required_skills

experience_level

created_at
```

---

# 46.5 Skill Matching Future Flow

```
Company Job

↓

Required Skills

↓

GURIQ Skill Intelligence

↓

Matching Users

↓

Opportunity
```

---

# 47. Certification Future Architecture

Future support:

```
Learning

↓

Project

↓

Evaluation

↓

Certification

↓

Verified Profile
```

---

# 48. Real World Project Future Architecture

Long-term vision:

Users prove skills through real work.

Example:

```
Local Business

↓

Project Requirement

↓

GURIQ User

↓

Completed Work

↓

Evaluation

↓

Experience Record
```

---

# 49. Knowledge and Career Domain Acceptance Criteria

The system is complete when:

✓ Users can collect learning resources.

✓ Users can create personal notes.

✓ Projects can prove skills.

✓ Portfolio profiles can be generated.

✓ Achievements are tracked.

✓ Future company matching is possible.

✓ Future certification systems can be added.

---

**End of Part 5**

Next section:

Part 6 will complete the database document with:

- Security architecture
- Privacy rules
- Data lifecycle
- Index strategy
- Performance considerations
- Scalability planning
- Drizzle ORM strategy
- Final database overview
---

# 50. Database Security Architecture

## 50.1 Security Philosophy

GURIQ stores highly personal growth information.

This includes:

- Career goals
- Learning history
- AI conversations
- Skill development
- Personal weaknesses
- Progress data

Therefore, security is a core product responsibility.

---

# 50.2 Data Protection Principles

The database follows:

```
Least Privilege

+

Data Encryption

+

Access Control

+

User Ownership

+

Privacy First Design
```

---

# 50.3 User Data Ownership

Every personal record must have ownership.

Example:

```
User

↓

Goals

↓

Roadmaps

↓

Missions

↓

Progress
```

A user can only access their own data.

---

# 50.4 Sensitive Data Handling

Sensitive information includes:

- Authentication credentials
- Personal information
- AI memory
- Private reflections
- Growth analytics

Rules:

- Never store passwords directly
- Encrypt sensitive information where required
- Limit database access
- Log important security actions

---

# 51. Privacy Architecture

## 51.1 User Privacy Controls

GURIQ should provide:

```
Data Export

↓

Memory Controls

↓

Account Deletion

↓

Privacy Settings
```

---

# 51.2 Data Export System

Users should be able to export:

```
Profile

Goals

Skills

Projects

Learning History

Achievements

Growth Records
```

---

# 51.3 Account Deletion Architecture

Deletion should follow:

```mermaid
flowchart TD

A[Delete Request]

-->

B[Identity Verification]

-->

C[Export Option]

-->

D[Account Deactivation]

-->

E[Data Removal Process]

-->

F[Confirmation]
```

---

# 52. Database Index Strategy

## 52.1 Purpose

Indexes improve query performance.

GURIQ requires efficient access to:

- User dashboards
- Nova memory
- Missions
- Progress history
- Analytics

---

# 52.2 Important Indexes

## User Queries

Indexes:

```
users.email

users.id
```

Purpose:

Fast authentication.

---

## Goal Queries

Indexes:

```
goals.user_id

goals.status
```

Purpose:

Quick dashboard loading.

---

## Mission Queries

Indexes:

```
missions.milestone_id

mission_attempts.user_id

mission_attempts.status
```

Purpose:

Fast daily mission retrieval.

---

## Growth Queries

Indexes:

```
growth_records.user_id

growth_records.created_at
```

Purpose:

Fast growth charts.

---

## Memory Queries

Indexes:

```
nova_memory.user_id

nova_memory.memory_type

nova_memory.importance_score
```

Purpose:

Efficient Nova personalization.

---

# 53. Database Performance Architecture

## 53.1 Performance Goals

The database should support:

- Fast dashboard loading
- Quick Nova context retrieval
- Efficient progress tracking
- Large user growth histories

---

# 53.2 Query Optimization Principles

Avoid:

```
Loading all user history every time
```

Prefer:

```
Load required context

↓

Prioritize important information

↓

Retrieve additional data when needed
```

---

# 53.3 Data Pagination

Large datasets should use pagination.

Examples:

- Learning history
- Conversations
- Projects
- Resources

---

# 54. Data Lifecycle Management

## 54.1 Data Categories

Different data types have different lifecycles.

---

## Temporary Data

Examples:

```
Active conversation context

Temporary AI processing data
```

May expire.

---

## Long-Term Data

Examples:

```
Skills

Goals

Projects

Achievements

Growth History
```

Should be preserved.

---

# 54.2 Historical Data Preservation

Growth data should never be overwritten.

Example:

Incorrect:

```
Skill:

React

Level:

Advanced
```

Correct:

```
January:

Beginner


March:

Intermediate


June:

Advanced
```

History creates intelligence.

---

# 55. Drizzle ORM Architecture

## 55.1 Purpose

Drizzle ORM provides a type-safe database interaction layer.

Architecture:

```
Frontend

↓

Backend API

↓

Drizzle ORM

↓

PostgreSQL
```

---

# 55.2 Schema Organization

Recommended structure:

```
database/

├── schema/

│

├── users.ts

├── profiles.ts

├── goals.ts

├── skills.ts

├── memory.ts

├── roadmaps.ts

├── missions.ts

├── progress.ts

├── projects.ts

└── achievements.ts
```

---

# 55.3 Migration Strategy

Database changes should follow:

```
Schema Update

↓

Migration Creation

↓

Migration Testing

↓

Database Deployment
```

---

# 56. Scalability Architecture

## 56.1 Current Stage

Startup MVP:

```
Single PostgreSQL Database
```

Suitable for:

- Early users
- Development
- Testing

---

# 56.2 Future Scaling

Possible evolution:

```
PostgreSQL

+

Read Replicas

+

Caching Layer

+

Vector Database

+

Analytics Database
```

---

# 56.3 AI Data Scaling

Future:

```
User Data

+

Memory System

+

Vector Search

+

AI Models
```

will allow advanced Nova intelligence.

---

# 57. Mobile Application Compatibility

## 57.1 Purpose

GURIQ should support:

- iOS
- Android
- Web

---

# 57.2 API-Based Architecture

The database should never directly connect to mobile clients.

Architecture:

```
Mobile App

↓

API Layer

↓

Backend

↓

Database
```

---

# 57.3 Mobile Data Requirements

Support:

- Offline progress marking
- Background synchronization
- Secure authentication
- Data consistency

---

# 58. Final Database Architecture Overview

Complete GURIQ data ecosystem:

```
                    USER

                      |

        +-------------+-------------+

        |                           |

 Authentication              Growth Profile

        |                           |

        |                    Goals

        |                           |

        |                    Skills

        |                           |

        |                    Nova Memory

        |                           |

        |                    Roadmaps

        |                           |

        |                    Missions

        |                           |

        |                    Progress

        |                           |

        |                    Achievements

        |                           |

        |                    Projects

        |                           |

        |                    Portfolio

        |

 Future:

 Jobs

 Companies

 Certifications
```

---

# 59. Database Architecture Completion Checklist

## Identity

✓ Authentication separated from profile

✓ Secure user management

✓ Privacy controls supported


## Growth Intelligence

✓ Goals tracked

✓ Skills tracked

✓ Nova memory supported

✓ Behaviour analytics supported


## Execution

✓ Roadmaps supported

✓ Missions supported

✓ Evaluations supported

✓ Progress history stored


## Knowledge

✓ Library system supported

✓ Notes supported

✓ Projects supported

✓ Portfolio supported


## Future Expansion

✓ Job marketplace compatible

✓ Certification compatible

✓ Company ecosystem compatible


## Engineering

✓ PostgreSQL selected

✓ Drizzle ORM selected

✓ Scalable architecture prepared

---

# Document Completion

**Document:** 05_Database_Architecture.md

**Status:** Complete

**Purpose:**

Defines the complete data foundation required to build GURIQ as an AI-powered personal growth operating system.

---

End of Database Architecture Document.