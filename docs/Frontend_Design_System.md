```markdown
# GURIQ V2 — Frontend Design System

Version: 1.0  
Status: Production UI/UX Blueprint  
Document Type: Frontend Architecture Specification

---

# 1. Introduction

## 1.1 Purpose

The GURIQ Frontend Design System defines the complete visual language, interaction patterns, and component standards used throughout the GURIQ platform.

This document ensures consistency across:

- Web application
- Future mobile applications
- AI interfaces
- Growth dashboards
- Learning experiences

The design system transforms GURIQ from a normal application into an intelligent personal growth environment.

---

# 2. Design Philosophy

## 2.1 Core Direction

GURIQ follows:

```

Minimal Productivity

*

AI Futuristic Experience

```

The interface combines:

- Clean productivity workflows
- Intelligent AI interactions
- Modern visual design
- Human-centered experiences

---

# 2.2 Design Goals

The UI should communicate:

## Intelligence

Users should feel they are interacting with an advanced growth system.

Represented through:

- Smart recommendations
- AI insights
- Data visualization
- Context-aware interfaces

---

## Growth

The interface should visually represent improvement.

Represented through:

- Progress indicators
- Skill development
- Achievement systems
- Growth analytics

---

## Trust

The product should feel reliable.

Represented through:

- Clear information hierarchy
- Professional layouts
- Consistent components
- Transparent AI interactions

---

## Future Technology

The experience should feel modern.

Represented through:

- Glass surfaces
- Smooth animations
- AI interfaces
- Adaptive UI

---

## Human Connection

Despite being AI-powered, GURIQ should feel personal.

Represented through:

- Nova personality
- Friendly interactions
- Personalized experiences

---

# 3. Brand Personality

When users open GURIQ, they should feel:

| Feeling | Purpose |
|---|---|
| Calm | Reduce overwhelm and confusion |
| Intelligent | Show AI-powered guidance |
| Premium | Build trust and value |
| Futuristic | Represent next-generation technology |
| Professional | Maintain credibility |
| Inspiring | Encourage growth |

---

# 4. Visual Design Direction

## 4.1 Design Style

Selected:

```

Glassmorphism + Minimal Hybrid

```

---

The design combines:

## Minimal UI

Inspired by:

- Productivity tools
- Professional dashboards
- Modern SaaS applications


Characteristics:

- Clean layouts
- Clear typography
- Strong hierarchy
- Reduced visual noise


---

## AI Futuristic Elements

Characteristics:

- Glass cards
- Soft gradients
- Intelligent animations
- AI visualization
- Dynamic feedback

---

# 5. Theme System

## 5.1 Theme Strategy

GURIQ supports:

```

Light Mode First

*

Dark Mode Support

```

---

## Default Experience

Primary default:

```

Light Mode

```

Reason:

- Better readability
- More welcoming
- Suitable for learning environments
- Professional appearance

---

## Dark Mode

Dark mode provides:

- AI futuristic environment
- Reduced eye strain
- Premium feeling

---

# 6. Color System

## 6.1 Primary Colors

## Primary Brand Color

```

Soft Emerald Green

#34D399

```

Purpose:

Represents:

- Growth
- Progress
- Success
- Positive transformation

Used for:

- Primary actions
- Progress indicators
- Achievement states

---

## Secondary Color

```

Soft Cyan

#22D3EE

```

Purpose:

Represents:

- Intelligence
- Technology
- AI systems

Used for:

- Nova elements
- AI highlights
- Information states

---

## Accent Color

```

Warm Light Brown

#B08968

```

Purpose:

Represents:

- Human connection
- Balance
- Premium warmth

Used for:

- Special highlights
- Premium sections
- Emotional elements

---

# 6.2 Background Colors

Dark background:

```

#0B0F14

```

Used for:

- Dark mode
- AI environments
- Premium screens

---

Cards:

```

Glass / Transparent Surfaces

```

Characteristics:

- Transparency
- Blur effects
- Soft borders

---

# 7. Typography System

## 7.1 Font Strategy

GURIQ uses:

```

Space Grotesk

*

Inter

```

---

# 7.2 Space Grotesk

Used for:

- Brand name
- Page headings
- Important numbers
- Growth scores
- AI titles

Purpose:

Creates:

- Modern identity
- Futuristic feeling
- Strong visual hierarchy

---

# 7.3 Inter

Used for:

- Body content
- Descriptions
- UI labels
- Forms
- Navigation

Purpose:

Provides:

- High readability
- Professional interface

---

# End of Part 1
```markdown
# 8. Layout System

## 8.1 Layout Philosophy

GURIQ uses a hybrid layout approach.

Desktop:

```

Dashboard Experience

```

Mobile:

```

Growth Journey Experience

````

The interface adapts depending on device usage.

---

# 8.2 Desktop Layout

Desktop users receive a productivity-focused dashboard.

Structure:

```text
------------------------------------------------

Sidebar

    |
    |
    |

Main Content Area

    |
    |
    |

Widgets / Insights / Progress

------------------------------------------------
````

---

Desktop priorities:

* Information visibility
* Multi-section overview
* Efficient navigation
* Data analysis

---

# 8.3 Mobile Layout

Mobile focuses on daily growth execution.

Structure:

```text
Today

↓

Mission

↓

Progress

↓

Reflection

↓

Growth
```

Mobile priorities:

* Daily actions
* Quick interactions
* Nova access
* Habit building

---

# 9. Responsive Design System

## 9.1 Mobile First Approach

GURIQ follows:

```
Mobile First

↓

Tablet Adaptation

↓

Desktop Enhancement
```

---

Reason:

Most users interact through mobile devices.

The core growth loop should work anywhere.

---

# 9.2 Responsive Breakpoints

Recommended:

| Device  | Width          |
| ------- | -------------- |
| Mobile  | 320px - 767px  |
| Tablet  | 768px - 1023px |
| Desktop | 1024px+        |

---

# 10. Component Design System

## 10.1 Component Philosophy

Every component should be:

* Reusable
* Accessible
* Responsive
* Theme compatible
* Easy to maintain

---

Component architecture:

```mermaid
flowchart TD

A[Design Tokens]

B[UI Components]

C[Feature Components]

D[Pages]

A --> B

B --> C

C --> D
```

---

# 10.2 Component Layers

## Layer 1 — Design Tokens

Contains:

* Colors
* Typography
* Spacing
* Shadows
* Radius

---

## Layer 2 — Base Components

Examples:

* Button
* Input
* Card
* Modal
* Dropdown
* Badge

---

## Layer 3 — Feature Components

Examples:

* Mission Card
* Growth Score Card
* Nova Message
* Roadmap Timeline

---

## Layer 4 — Pages

Examples:

* Dashboard
* Roadmap
* Profile
* Nova Interface

---

# 11. Glassmorphism System

## 11.1 Design Style

GURIQ uses:

```
Glassmorphism + Minimal Hybrid
```

---

Glass components include:

* Transparent surfaces
* Blur effects
* Soft borders
* Subtle shadows
* Light glow effects

---

# 11.2 Glass Card Structure

Example:

```
-------------------------

Title

Content

Action

-------------------------
```

Properties:

* Background transparency
* Border
* Rounded corners
* Hover animation

---

# 12. Card Design System

Cards are the primary information containers.

Used for:

* Goals
* Missions
* Skills
* Progress
* Nova insights
* Achievements

---

# 12.1 Border Radius

Selected:

```
16px - 20px
```

Purpose:

Creates:

* Friendly appearance
* Modern interface
* Premium feeling

---

# 12.2 Card Properties

All major cards support:

## Glass Background

Creates depth.

---

## Soft Borders

Improves separation.

---

## Hover Animation

Provides interaction feedback.

---

## Subtle Glow

Used for:

* AI elements
* Important progress
* Achievements

---

# 13. Dashboard Design System

The dashboard is the main user control center.

---

# 13.1 Dashboard Goals

The dashboard should answer:

```
Where am I?

↓

What should I do today?

↓

Am I improving?

↓

What should I do next?
```

---

# 13.2 Dashboard Sections

The main dashboard contains:

---

## Growth Overview

Displays:

* Growth Score
* Current Level
* Streak
* Overall progress

Example:

```
Growth Score

74 / 100

+8% this month
```

---

## Today's Mission

Displays:

* Current tasks
* Completion status
* Priority

Purpose:

Convert goals into action.

---

## Roadmap Section

Displays:

* Current milestone
* Upcoming goals
* Progress timeline

---

## Nova Insight

Displays:

AI-generated:

* Recommendations
* Warnings
* Growth suggestions

Example:

```
Nova Insight:

"You are improving in consistency.
Next focus should be deeper practice."
```

---

## Skills Section

Displays:

* Current skills
* Skill levels
* Improvement areas

---

# 14. Nova Interface Design

## 14.1 Nova Experience Direction

Selected:

```
AI Companion Interface
```

Future evolution:

```
AI Avatar Experience
```

---

# 14.2 Initial Nova Interface

Version 1:

Includes:

* Chat interface
* AI suggestions
* Memory awareness
* Growth insights
* Action buttons

---

Example:

```
Nova

"Your Python progress improved this week."

Recommended:

[Practice Projects]

[Update Roadmap]

[Create Mission]
```

---

# 14.3 Future Nova Avatar

Future capabilities:

* Animated AI character
* Voice interaction
* Facial expressions
* Real-time conversation

---

# 15. Navigation System

## 15.1 Main Navigation

Core sections:

```
Dashboard

Roadmap

Missions

Skills

Nova

Profile
```

---

# 15.2 Navigation Principles

Navigation should be:

* Simple
* Predictable
* Fast
* Mobile friendly

---

# 16. Page Hierarchy

```mermaid
flowchart TD

A[GURIQ]

B[Dashboard]

C[Nova]

D[Growth]

E[Learning]

F[Profile]

A --> B

A --> C

A --> D

A --> E

A --> F
```

---

# End of Part 2

```
```markdown id="c8h4tp"
# 17. Animation System

## 17.1 Animation Philosophy

GURIQ uses meaningful animations.

Animations should:

- Improve understanding
- Provide feedback
- Create emotional connection
- Make AI interactions feel alive

Animations should never:

- Distract users
- Slow down workflows
- Reduce accessibility

---

# 17.2 Animation Level

Selected:

```

Balanced Animation System

```

---

Includes:

- Smooth transitions
- Progress animations
- Loading states
- Nova effects
- Micro-interactions

---

# 17.3 Animation Categories

## Interface Transitions

Used for:

- Page changes
- Modal opening
- Navigation

Purpose:

Create smooth movement.

---

## Progress Animations

Used for:

- Growth score
- Skill improvement
- Mission completion

Example:

```

Skill Level

40%

↓

65%

```

with animated progress.

---

## Nova Animations

Used for:

- AI thinking state
- Message generation
- Insights

Example:

```

Nova is analyzing your progress...

```

---

## Success Animations

Used for:

- Mission completion
- Achievement unlocks
- Milestones

---

# 18. UI Feedback System

Every user action should provide feedback.

---

## Loading States

Examples:

```

Generating your roadmap...

Nova is analyzing your goals...

Updating progress...

```

---

## Success States

Examples:

```

Mission completed.

New achievement unlocked.

```

---

## Error States

Examples:

```

Something went wrong.

Nova could not complete this action.
Please try again.

````

---

# 19. Design Tokens

Design tokens create consistency across the entire application.

---

# 19.1 Color Tokens

Example structure:

```typescript
colors:

primary:
  emerald

secondary:
  cyan

accent:
  brown

background:
  light/dark

surface:
  glass
````

---

# 19.2 Spacing System

Recommended spacing scale:

| Token | Value |
| ----- | ----: |
| xs    |   4px |
| sm    |   8px |
| md    |  16px |
| lg    |  24px |
| xl    |  32px |
| 2xl   |  48px |

---

# 19.3 Border Radius Tokens

| Token       | Value |
| ----------- | ----: |
| small       |   8px |
| medium      |  12px |
| large       |  16px |
| extra large |  20px |

---

# 19.4 Shadow System

Used for:

* Cards
* Modals
* Floating elements

Types:

```
Soft Shadow

↓

Glass Depth Shadow

↓

AI Glow Shadow
```

---

# 20. Frontend Technology Architecture

## 20.1 Core Stack

GURIQ frontend uses:

```
Next.js

+

React

+

TypeScript

+

Tailwind CSS
```

---

# 20.2 UI Component Library

Selected:

```
shadcn/ui
```

Purpose:

Provides:

* Accessible components
* Customizable design
* Production-ready foundation

---

# 20.3 Animation Library

Selected:

```
Framer Motion
```

Used for:

* Page transitions
* Component animations
* Nova interactions
* Progress effects

---

# 20.4 Icon System

Selected:

```
Lucide React
```

Used for:

* Navigation
* Actions
* Status indicators

---

# 21. Accessibility System

GURIQ follows accessibility standards.

---

# 21.1 Keyboard Navigation

Support:

* Keyboard controls
* Focus states
* Shortcut navigation

---

# 21.2 Screen Reader Support

Components should include:

* Semantic HTML
* ARIA labels
* Proper descriptions

---

# 21.3 Color Accessibility

The design system ensures:

* Proper contrast
* Readable text
* Clear states

---

# 21.4 Reduced Motion

Users who prefer reduced animations should receive:

* Simplified transitions
* Reduced effects
* Static alternatives

---

# 22. UI States

Every component should define states.

---

# 22.1 Button States

Example:

```
Default

↓

Hover

↓

Active

↓

Loading

↓

Disabled
```

---

# 22.2 Card States

Example:

```
Normal

↓

Focused

↓

Selected

↓

Completed

↓

Locked
```

---

# 22.3 Mission States

Example:

```
Upcoming

↓

In Progress

↓

Completed

↓

Missed

↓

Reviewed
```

---

# 23. Growth Visualization System

Growth is the central theme of GURIQ.

Visualization components:

---

## Progress Rings

Used for:

* Growth score
* Skill levels
* Completion rates

---

## Timeline Components

Used for:

* Roadmaps
* Milestones
* Learning journeys

---

## Charts

Used for:

* Improvement trends
* Consistency
* Skill development

---

## Achievement Components

Used for:

* Badges
* Milestones
* Unlocks

---

# 24. Future Frontend Evolution

GURIQ frontend roadmap includes:

---

# 24.1 Mobile Application

Future:

```
Native Android

+

Native iOS
```

Sharing:

* Design system
* API architecture
* Nova intelligence

---

# 24.2 Desktop Application

Future possibility:

```
GURIQ Desktop
```

For:

* Deep work
* Learning sessions
* AI workspace

---

# 24.3 AI Voice Interface

Future:

Users interact with Nova through voice.

Architecture:

```
Voice Input

↓

Speech Processing

↓

Nova Intelligence

↓

Voice Response
```

---

# 24.4 AR/VR Learning Environment

Future exploration:

* Immersive learning
* Virtual classrooms
* Interactive skill development

---

# 24.5 Personalized Adaptive UI

Future:

The interface adapts based on:

* User behavior
* Goals
* Learning style
* Progress level

Example:

Beginner user:

```
More guidance

More explanations
```

Advanced user:

```
More analytics

More customization
```

---

# End of Part 3

```
```markdown id="8wz5kf"
# 25. Frontend Architecture Principles

## 25.1 Maintainability

The frontend architecture must remain easy to scale.

Principles:

- Reusable components
- Clear folder structure
- Separation of concerns
- Consistent naming conventions
- Strong TypeScript usage

---

# 25.2 Scalability

The frontend should support future expansion.

Future features:

- Mobile applications
- Voice interfaces
- AI agents
- Advanced analytics
- Community features

The architecture should avoid tightly coupled systems.

---

# 26. Recommended Frontend Folder Structure

Production structure:

```

frontend/

├── app/
│
│   ├── dashboard/
│   ├── nova/
│   ├── roadmap/
│   ├── missions/
│   ├── skills/
│   ├── profile/
│   └── settings/
│
├── components/
│
│   ├── ui/
│   ├── dashboard/
│   ├── nova/
│   ├── roadmap/
│   ├── missions/
│   └── growth/
│
├── features/
│
│   ├── authentication/
│   ├── onboarding/
│   ├── progress/
│   └── learning/
│
├── hooks/
│
├── lib/
│
├── styles/
│
├── types/
│
├── constants/
│
└── utils/

```

---

# 27. Component Naming Standards

Components should follow:

```

PascalCase

```

Examples:

```

GrowthScoreCard

NovaMessage

MissionCard

RoadmapTimeline

```

---

# 27.1 File Naming

Example:

```

GrowthScoreCard.tsx

NovaChat.tsx

MissionList.tsx

```

---

# 28. Data Flow Architecture

Frontend should follow:

```

User Interaction

↓

Component

↓

State Management

↓

API Layer

↓

Backend

↓

Database / AI System

````

---

# 28.1 Frontend Responsibility

Frontend handles:

- User interface
- User interaction
- Data visualization
- Local state
- API communication

---

# 28.2 Backend Responsibility

Backend handles:

- Authentication
- Business logic
- Database operations
- AI processing
- Security

---

# 29. State Management Strategy

Recommended approach:

## Local State

Used for:

- Form inputs
- UI states
- Temporary interactions

---

## Server State

Used for:

- User data
- Roadmaps
- Missions
- Progress

---

## Global State

Used for:

- Authentication
- Theme
- User preferences

---

# 30. API Integration Standards

Frontend communicates only through APIs.

Architecture:

```mermaid
flowchart TD

A[Frontend]

B[API Layer]

C[Backend Services]

D[Database]

E[Nova AI]

A --> B

B --> C

C --> D

C --> E
````

---

Frontend never directly accesses:

* Database
* AI providers
* Internal services

---

# 31. Error Handling Experience

Errors should be human-friendly.

---

Bad:

```
500 Internal Server Error
```

---

Better:

````
Nova couldn't generate your roadmap right now.

Please try again.
``` id="rmw8jg"

---

Error experience should include:

- Clear explanation
- Recovery action
- Retry option

---

# 32. Loading Experience

GURIQ should avoid empty loading screens.

Instead:

Use intelligent loading states.

Examples:

Roadmap generation:

````

Analyzing your goals...

Checking your skills...

Creating your growth path...

```

---

Nova:

```

Nova is thinking...

Reviewing your progress...

Preparing guidance...

```

---

# 33. Empty State Design

Empty states should guide users.

Example:

No roadmap:

```

Your growth journey has not started yet.

Create your first roadmap with Nova.

```

Action:

```

[Start Journey]

```

---

# 34. Design System Governance

Future UI changes should follow:

- Component standards
- Color system
- Typography rules
- Accessibility requirements

---

New components require:

1. Purpose definition

2. Design approval

3. Responsive behavior

4. Accessibility check

5. Documentation

---

# 35. Frontend Performance Standards

GURIQ should optimize:

## Loading Speed

Techniques:

- Code splitting
- Lazy loading
- Image optimization
- Component optimization

---

## AI Experience Performance

For AI features:

- Streaming responses
- Optimistic UI
- Background processing

---

## Mobile Performance

Priorities:

- Low data usage
- Fast startup
- Smooth interactions

---

# 36. Security Considerations

Frontend security includes:

- Secure authentication handling
- Protected routes
- Input validation
- XSS prevention
- Safe API communication

---

# 37. Final Frontend Design System Summary

GURIQ uses:

```

Hybrid AI Futuristic Design

*

Minimal Productivity Interface

*

Human-Centered Growth Experience

```

---

Visual identity:

```

Soft Emerald Green

*

Soft Cyan

*

Warm Premium Accent

*

Glass Surfaces

```

---

Technology foundation:

```

Next.js

*

React

*

TypeScript

*

Tailwind CSS

*

shadcn/ui

*

Framer Motion

*

Lucide React

```

---

Experience philosophy:

```

Simple enough for beginners

Powerful enough for ambitious users

Intelligent enough to feel personalized

```

---

# 38. Final Design Vision

GURIQ should feel like:

```

A personal growth cockpit.

A place where users understand themselves,

build valuable skills,

receive intelligent guidance,

and transform goals into achievements.

```

The frontend is not only an interface.

It is the visual expression of GURIQ's mission:

> Helping people discover their potential and continuously improve.
```

---

