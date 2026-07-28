import os
from litellm import completion
from dotenv import load_dotenv

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")


def build_prompt(payload, month_range=None) -> str:
    """
    Builds the roadmap generation prompt from onboarding payload.
    Heavily customized for each learning style.
    """
    
    timeline_desc = f"Months {month_range} of their {payload.timeline} journey" if month_range else f"their full {payload.timeline} journey"
    
    learning_style_prompts = {
        "Visual": f"""
You are creating a roadmap specifically for a VISUAL learner. They learn best through:
- Tables and structured layouts
- Clear hierarchies and organization
- Step-by-step bullet lists
- Visual separators and sections

CRITICAL: Your output MUST include:
1. A table for each month with columns: Week | Action | Time Required | Tools Needed
2. Clear month headers with visual separators (===)
3. Emoji indicators (✓ for completion, 📅 for milestones)
4. Bullet hierarchies (Main topic → sub-bullets → details)
5. NO long paragraphs — keep descriptions to 1-2 lines

Example format for Month 1:
## Month 1: Foundation
===================================================
| Week | Action | Time | Tools |
|------|--------|------|-------|
| W1 | Learn basics | 5h | Course X |
| W2 | Build project | 8h | Tool Y |

✓ Milestone: Completed foundation
📅 Next: Start intermediate concepts

Now generate the roadmap:
""",
        
        "Reading": f"""
You are creating a roadmap specifically for a READING learner. They learn best through:
- Detailed written explanations
- Context and reasoning behind each step
- Resource recommendations (books, articles, courses)
- Complete narratives for each phase

CRITICAL: Your output MUST include:
1. Full paragraph explanations (3-5 sentences per section)
2. "Why this matters" explanation for each month
3. Recommended resources with descriptions
4. Common misconceptions to avoid
5. Deep context and background information

Format EACH MONTH like this:

## Month 1: Foundation & Understanding

During this month, you'll establish a solid foundation in {payload.focus_area}. This is critical because [explain why in 2-3 sentences].

### Week 1-2: Core Concepts
Begin with these resources:
- "Book Title" by Author — Provides [specific benefit]
- Course on Platform — Covers [specific topics]

Why this approach: [Explain methodology in detail]

Common pitfall to avoid: [Mistake and explanation of why]

### Week 3-4: Practice & Application
Now that you understand [concept], apply it by [specific practice].

Recommended resources:
- Article: [title] explains [topic]
- Tool: [name] helps you [specific outcome]

Progress check: By end of month, you should understand [3-4 concepts]

Now generate the full roadmap with this level of detail:
""",
        
        "Hands-on": f"""
You are creating a roadmap specifically for a HANDS-ON learner. They learn best through:
- Immediate, actionable tasks
- "Do this today" instructions
- Real projects and exercises
- Practical results they can see/use

CRITICAL: Your output MUST include:
1. Numbered action steps for EACH WEEK (break months into weeks)
2. Start with action verbs: "Build", "Create", "Code", "Launch", "Deploy"
3. Specific deliverables at end of each day/week
4. Difficulty level (Easy/Medium/Hard)
5. Time estimates in hours
6. Real project ideas with actual code/tools, NOT theory

Format EACH MONTH like this:

## Month 1 - Week 1: Your First Project
Difficulty: Easy | Total Time: 6 hours | Tools: [list specific tools]

### Day 1 (2 hours):
1. Clone starter project from [specific link]
2. Follow tutorial steps 1-5
3. Test it works locally
Deliverable: ✓ Working version running on your machine

### Day 2-3 (4 hours):
1. Modify project by [specific change]
2. Add feature [specific feature]
3. Test and debug
4. Deploy to [platform]
Deliverable: ✓ Working modified version online

### Week Review:
- What you built: [concrete result]
- What you learned: [3 key skills]
- Next week prepares you for: [advancement]

Now generate the roadmap with specific action steps:
""",
        
        "Mixed": f"""
You are creating a roadmap specifically for a MIXED learner. Combine all approaches:
- 20% explanation and context
- 30% clear structure and tables  
- 50% actionable steps and projects

Balance all learning styles in EACH MONTH:

## Month 1: Foundations (Overview & Action Plan)

This month covers the essentials of {payload.focus_area}. You'll learn the theory, see real examples, and build your first working project. By end of month, you'll have [specific deliverable].

### Weekly Breakdown

| Week | Focus | Action | Time | Deliverable |
|------|-------|--------|------|-------------|
| 1 | Learn basics | Do Tutorial X | 5h | Complete tutorial ✓ |
| 2 | Understand | Read Article Y | 3h | Notes taken ✓ |
| 3 | Practice | Build Project Z | 8h | Working project ✓ |

### Detailed Week-by-Week Plan

**Week 1: Learn the Fundamentals**
Why this matters: Understanding [concept] gives you [benefit]
- Do Tutorial X (covers [topics])
- Read Chapter 1-2 of [Book]
- Complete exercise [number]
Deliverable: Finished tutorial, understand [core concept]

**Week 2: Deepen Understanding**  
Why this matters: [Explanation]
- Read Article Y which explains [topic]
- Watch Video Z that shows [practical example]
- Take notes on [key learning]
Deliverable: Your notes document, quiz yourself

**Week 3: Build & Apply**
Why this matters: [Explanation]
- Start Project X
- Implement feature [name]
- Test and debug
Deliverable: Working project you can show

### Resources for This Month
- Book: [Title] — explains [topic] well
- Course: [Platform] — practical and hands-on
- Tool: [Name] — helps you [specific outcome]

Now generate the complete roadmap:
"""
    }
    
    style_instruction = learning_style_prompts.get(
        payload.learning_style,
        learning_style_prompts["Mixed"]
    )

    prompt = f"""
You are a {payload.learning_style} learning style expert creating a personalized roadmap.

User Details:
- Name: {payload.name}
- Goal: {payload.focus_area}
- Timeline: {payload.timeline}
- Main Challenge: {payload.challenge}
- Experience Level: {payload.priority}
- Weekly Time Available: {payload.weekly_time} hours
- Preferred Learning Style: {payload.learning_style}

{style_instruction}

REQUIREMENTS FOR THIS ROADMAP:
- Timeline: {timeline_desc}
- Tailored to {payload.priority} level
- Address their specific challenge: {payload.challenge}
- Fit within {payload.weekly_time} hours per week
{f"- ONLY generate months {month_range}. Stop after month {month_range.split('-')[1] if '-' in month_range else month_range}." if month_range else ""}
- NO truncation - complete all months fully
- Consistent {payload.learning_style} learning style formatting
- Specific and actionable (no generic advice)
- Realistic time estimates
- Clear milestones and progress checkpoints

CRITICAL: Generate the complete, detailed roadmap now without stopping early:
"""
    return prompt


def generate_roadmap(payload) -> str:
    """
    Generates a personalized roadmap (non-streaming, used by /roadmap).
    Generates in two parts (1-6 months, 7-12 months) to avoid token limits.
    """
    prompt_1_6 = build_prompt(payload, "1-6")
    prompt_7_12 = build_prompt(payload, "7-12")

    # First part: months 1-6
    response_1_6 = completion(
        model="groq/openai/gpt-oss-120b",
        messages=[{"role": "user", "content": prompt_1_6}],
        api_key=GROQ_API_KEY,
        max_tokens=2200,
        timeout=120,
    )
    part_1 = response_1_6["choices"][0]["message"]["content"]

    # Second part: months 7-12
    response_7_12 = completion(
        model="groq/openai/gpt-oss-120b",
        messages=[{"role": "user", "content": prompt_7_12}],
        api_key=GROQ_API_KEY,
        max_tokens=1800,
        timeout=120,
    )
    part_2 = response_7_12["choices"][0]["message"]["content"]

    return part_1 + "\n\n" + part_2


def generate_roadmap_stream(payload):
    """
    Generates a personalized roadmap as a stream of chunks (used by /roadmap-stream).
    Yields text pieces as they arrive from the model.
    Generates in two parts (1-6 months, 7-12 months) to avoid token limits.
    """
    prompt_1_6 = build_prompt(payload, "1-6")
    prompt_7_12 = build_prompt(payload, "7-12")

    # Stream first part: months 1-6
    response_1_6 = completion(
        model="groq/openai/gpt-oss-120b",
        messages=[{"role": "user", "content": prompt_1_6}],
        api_key=GROQ_API_KEY,
        max_tokens=3000,
        timeout=120,
        stream=True,
    )

    for chunk in response_1_6:
        delta = chunk.choices[0].delta.content
        if delta:
            yield delta

    # Yield separator
    yield "\n\n"

    # Stream second part: months 7-12
    response_7_12 = completion(
        model="groq/openai/gpt-oss-120b",
        messages=[{"role": "user", "content": prompt_7_12}],
        api_key=GROQ_API_KEY,
        max_tokens=1800,
        timeout=120,
        stream=True,
    )

    for chunk in response_7_12:
        delta = chunk.choices[0].delta.content
        if delta:
            yield delta