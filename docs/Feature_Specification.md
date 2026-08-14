```md
# GURIQ Feature Specification Document

**Document Version:** V2.0  
**Document Status:** Feature Definition  
**Product:** GURIQ  
**AI Mentor:** Nova  

---

# 1. Purpose

This document defines the detailed functional behavior of GURIQ features.

The purpose of this document is to provide clear implementation requirements for:

- Developers
- AI coding agents
- Product designers
- System architects

This document explains how every major feature should work from a user and system perspective.

---

# 2. Product Experience Principles

Every GURIQ feature must follow these principles:

## 2.1 Personalization First

Every user should receive a unique experience based on:

- Goals
- Skills
- Interests
- Behaviour
- Progress
- Challenges

---

## 2.2 AI-Guided Growth

Nova should actively guide users instead of waiting for commands.

Nova should:

- Understand context
- Recommend actions
- Identify problems
- Adapt the journey

---

## 2.3 Action Over Information

GURIQ should convert knowledge into:

- Practice
- Projects
- Missions
- Measurable growth

---

# 3. Landing Page Specification

## Objective

The landing page should communicate that GURIQ is:

1. Personal Growth Operating System
2. AI-powered skill and career development platform
3. Intelligent AI mentor

Priority:

```

Personal Growth OS

↓

Skill Development Platform

↓

AI Mentor

```

---

## Landing Page User Flow

```

Visitor Arrives

↓

Understands GURIQ Value

↓

Explores Features

↓

Starts Journey With Nova

```

---

## Required Landing Page Sections

### Hero Section

Should communicate:

"Discover your potential. Build your skills. Achieve your goals with your AI growth partner."

---

### Problem Section

Explain:

- Lack of direction
- Generic learning systems
- Lack of consistency

---

### Solution Section

Explain:

- Nova AI Mentor
- Personalized roadmap
- Daily missions
- Growth tracking

---

### CTA

Users should have two options:

```

Learn About GURIQ

OR

Start Your Journey

```

---

# 4. Authentication System

## Supported Authentication Methods

### V1

- Google Authentication
- Email + Password

### Future

- Phone authentication

---

# 5. Post Signup Flow

After successful signup:

```

Signup

↓

Nova Welcome Experience

↓

Discovery Process

↓

Personal Profile Creation

↓

Dashboard

```

---

# 6. Nova Welcome Experience

Purpose:

Create emotional connection before collecting information.

Example:

```

Hello, I am Nova.

Before helping you achieve your goals,
I want to understand who you are,
where you want to go,
and how I can guide you.

```

---

# 7. Adaptive Discovery System

## Overview

Nova discovery should not feel like a form.

It should feel like a conversation supported by intelligent UI components.

---

## Interaction Style

Hybrid:

- AI conversation
- Smart selection cards
- Interactive inputs

Example:

Nova:

"What is your current goal?"

UI:

```

[Learn Programming]

[Build Business]

[Improve Career]

[Explore Options]

```

---

# 8. Discovery Structure

Initial discovery contains three main stages.

---

# Stage 1: Identity Understanding

Collect:

- Name
- Age
- Current situation
- Background

---

# Stage 2: Goal Understanding

Collect:

- Desired outcome
- Timeline
- Motivation
- Career direction

---

# Stage 3: Learning Profile

Collect:

- Current skills
- Interests
- Learning style
- Available time
- Challenges

---

## Adaptive Questions

Nova can ask additional questions when required.

Example:

If user wants entrepreneurship:

Nova may ask:

- Previous experience
- Business interests
- Available resources

---

# 9. Onboarding Completion

Users should not be blocked completely.

Partial completion is allowed.

However:

Nova should explain:

"Completing your profile will help me create a more accurate growth path."

If ignored:

Nova continues learning gradually through user interactions.

---

# 10. Dashboard Specification

After onboarding, users enter the main dashboard.

Dashboard should show:

- Current goal
- Today's mission
- Progress
- Growth score
- Nova insights
- Upcoming milestones

---

# 11. Roadmap System

## Purpose

Create a personalized path from current ability to desired outcome.

---

## Roadmap Generation Inputs

Nova considers:

- Goal
- Current skills
- Experience
- Available time
- Learning speed
- Desired timeline

---

# Roadmap Duration

Roadmap duration is decided by Nova.

Examples:

```

Small Goal:

30 Days

Career Skill:

90 Days

Large Transformation:

6-12 Months

```

---

# Roadmap Structure

Example:

```

Goal:

Become Frontend Developer

Phase 1:

Foundation

Phase 2:

Framework Development

Phase 3:

Real Projects

Phase 4:

Career Preparation

```

---

# 12. Roadmap Modification

Users cannot directly modify roadmap structure.

Instead:

User requests changes.

Example:

"I want to include AI development."

Nova:

- Evaluates impact
- Updates roadmap
- Explains changes

---

## Modification Behavior (Phase 2.8)

Roadmap modification is exposed as a dedicated API endpoint:

```
PATCH /api/v1/roadmaps/{id}
```

The client submits a natural-language `modification_request`. Nova evaluates the request against the user's current active roadmap and produces a validated updated roadmap. The validated output is the only structure that is persisted.

The client never mutates roadmap structure directly. Nova mediation is mandatory.

---

## Non-Destructive Versioning

Every modification creates a new roadmap version. The previous version is preserved.

- The previous roadmap version is marked `is_active = false`.
- A new roadmap version is created with `is_active = true`, an incremented `version_number`, `source = "modification"`, and a `parent_version_id` pointing to the previous version.
- The write is atomic: the deactivation of the old version and the insertion of the new version occur in a single transaction.

A user therefore has a 1:N relationship with roadmap versions, with exactly one active version at any time.

---

## Change Explanation

Each modification response includes a `change_explanation` field. This is a deterministic server-side summary of the structural diff between the previous and updated roadmap (for example: "Added an AI Development phase", "Removed 2 skills", "Reordered phases").

The `change_explanation` is not generated by the AI. It is computed from the validated roadmap structures.

---

## Active Version Semantics

- `GET /api/v1/roadmaps/current` returns the user's currently active roadmap version.
- `PATCH /api/v1/roadmaps/{id}` operates on the roadmap identified by `{id}`. The user must own that roadmap; otherwise the API returns `404 Not Found` (ownership-or-existence pattern).
- Historical versions are preserved in the database but are not exposed through the public API in Phase 2.8.

---

## Rebuild Behavior (Phase 2.8)

Roadmap rebuild is exposed as a dedicated API endpoint:

```
POST /api/v1/roadmaps/rebuild
```

Rebuild regenerates the user's roadmap from scratch using the user's current profile, goals, and progress. It is used when the user changes goals, when progress changes significantly, or when Nova adapts strategy.

Rebuild is fully mediated by Nova. The client cannot supply a new roadmap structure. Nova produces a fresh validated roadmap that replaces the user's current active roadmap.

Like modification, rebuild is non-destructive:

- The previous active roadmap version is preserved with `is_active = false`.
- A new roadmap version is created with `is_active = true`, an incremented `version_number`, `source = "rebuild"`, and a `parent_version_id` pointing to the previous version.
- The write is atomic.

---

# 13. Daily Mission System

## Purpose

Convert roadmap into daily execution.

---

## Mission Quantity

Adaptive.

Nova decides based on:

- User availability
- Goal timeline
- Difficulty
- Progress

---

## Mission Structure

Every mission follows:

```

Learn

↓

Practice

↓

Build

↓

Reflect

↓

Progress Update

```

---

## Mission Difficulty

Every mission has difficulty:

```

Beginner ⭐

Intermediate ⭐⭐

Advanced ⭐⭐⭐

```

Difficulty changes based on user growth.

---

---

## Mission Lifecycle (Phase 2.9b)

The mission lifecycle tracks user action and lifecycle state. It is **NOT** responsible for evaluating the quality of the user's work.

The lifecycle is:

```
Mission
  -> Attempt
  -> Completion
  -> Reflection
```

### Mission Attempt

- Tracks user interaction with a mission.
- Belongs to the authenticated user.
- Associated with a single mission.
- Has a lifecycle status: `started`, `completed`, or `abandoned`.
- Created automatically when the user completes a mission.

### Completion

- Marks the mission as completed.
- Records the completion state and timestamp on the attempt.
- Sets the mission's `is_completed` flag to `True`.
- Repeated completion is handled deterministically (idempotent): re-completing a completed mission returns the existing attempt without creating a duplicate.

### Reflection

- Submitted by the authenticated user.
- Associated with the relevant mission and the most recent attempt.
- Validated before persistence (content must be a non-empty string, 1–4000 characters).
- Stored without AI evaluation in this phase.

**Phase 2.9b does NOT evaluate reflection quality.** Nova reflection evaluation is explicitly deferred to a later phase.

### Lifecycle Constraints

- A reflection can only be submitted for a mission that has been attempted.
- All lifecycle operations are scoped to the authenticated user.
- Foreign or nonexistent missions are rejected with `404 Not Found` (no information leakage).
- Reflection without a prior attempt is rejected with `422 Unprocessable Entity`.

---

# 14. Growth Score System

## Purpose

Measure user improvement.

---

## Growth Score Inputs

Growth score considers:

- Completed tasks
- Reflections
- AI evaluation
- Consistency
- Skill improvement

---

## Update Frequency

Growth score updates every 24 hours.

Users can see:

- Improvement
- Decline
- Current level

---

# 15. Nova Memory System

## Purpose

Allow Nova to understand the user's complete growth journey.

---

## Memory Includes

- Goals
- Strengths
- Weaknesses
- Learning preferences
- Motivation
- Past challenges
- Progress history

---

## User Memory Control

Memory is mostly protected.

Users can:

- View selected information
- Edit safe personal details

Users cannot modify important AI growth insights that affect accurate guidance.

---

# 16. Weekly Review System

## Purpose

Analyze weekly progress.

---

## Review Format

Detailed AI report:

Includes:

```

Performance Analysis

Skill Growth

Weakness Identification

Consistency Analysis

Recommended Improvements

Next Week Strategy

```

---

# 17. Personal Library

## Purpose

Create a complete personal knowledge system.

---

## Library Contains

- Books
- Learning resources
- Notes
- Projects
- Saved materials
- Learning history

---

# 18. Achievement System

Achievements combine:

## Milestones

Examples:

- First week completed
- First project completed

---

## Skill Achievements

Examples:

- JavaScript Beginner
- React Developer Level 1

---

# 19. User Profile System

User profile displays:

```

Name

Current Goal

Skills

Growth Score

Achievements

Completed Projects

Nova Insights

Future Goals

Personal Promises

```

---

## Nova Insights

Nova stores meaningful observations:

Example:

"You perform better with practical projects than theory-based learning."

---

# 20. Future Compatibility Requirements

GURIQ V1 architecture must support future expansion.

Future modules:

## Job Marketplace

Users can connect with opportunities.

---

## Certification System

Users can prove skills.

---

## Company Profiles

Businesses can discover talent.

---

## Real Projects

Users can gain practical experience.

---

# 21. Feature Priority

## V1 Must Have

- Authentication
- Nova onboarding
- User discovery
- Goal discovery
- Roadmap generation
- Daily missions
- Growth score
- AI memory
- Weekly reviews
- User profile
- Achievements

---

## Future Features

- Certifications
- Job marketplace
- Company ecosystem
- Real-world projects

---

# 22. Final Feature Philosophy

Every GURIQ feature should answer one question:

"Does this help the user understand themselves, improve their abilities, and move closer to their goals?"

If the answer is no, the feature should not exist.

---

**End of Feature Specification Document**