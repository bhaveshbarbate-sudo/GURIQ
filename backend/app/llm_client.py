import os
from litellm import completion
from dotenv import load_dotenv

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")


def build_prompt(payload) -> str:
    """
    Builds the roadmap generation prompt from onboarding payload.
    """
    learning_style_instructions = {
        "Visual": "Use tables, bullet hierarchies, and describe simple diagrams in words (e.g., 'Picture a funnel: awareness → interest → action'). Suggest visual tools like mind maps, calendars, or trackers.",
        "Reading": "Provide detailed written explanations for each step, with context and reasoning. Recommend specific articles, books, or written guides where relevant.",
        "Hands-on": "Focus on immediate actionable tasks and 'learn by doing' exercises. Minimize theory — every step should be something they physically do today.",
        "Mixed": "Combine brief explanations with actionable steps and occasional visual structure (tables, lists).",
    }

    style_instruction = learning_style_instructions.get(
        payload.learning_style,
        learning_style_instructions["Mixed"]
    )

    prompt = f"""
You are a life coach creating a personalized roadmap.

User details:
- Name: {payload.name}
- Focus area: {payload.focus_area}
- Timeline: {payload.timeline}
- Main challenge: {payload.challenge}
- Top priority: {payload.priority}
- Weekly time available: {payload.weekly_time}
- Learning style: {payload.learning_style}

IMPORTANT — Format this roadmap specifically for a {payload.learning_style} learner:
{style_instruction}

Create a clear, actionable roadmap for the specified timeline (match the length to their timeline).
Break it into month-by-month phases, with 3-4 specific, concrete action steps per month.
Tailor the roadmap to their:
- Available weekly time (suggest daily time blocks)
- Main challenge they mentioned
- Priority they set

Keep the tone encouraging and practical.
IMPORTANT: You must generate the COMPLETE roadmap covering every single month in the timeline, all the way to the final month. Do not stop early or truncate. Be concise per month so the full roadmap fits.
"""
    return prompt


def generate_roadmap(payload) -> str:
    """
    Generates a personalized roadmap (non-streaming, used by /roadmap).
    """
    prompt = build_prompt(payload)

    response = completion(
        model="groq/openai/gpt-oss-120b",
        messages=[{"role": "user", "content": prompt}],
        api_key=GROQ_API_KEY,
        max_tokens=4000,
        timeout=120,
    )

    return response["choices"][0]["message"]["content"]


def generate_roadmap_stream(payload):
    """
    Generates a personalized roadmap as a stream of chunks (used by /roadmap-stream).
    Yields text pieces as they arrive from the model.
    """
    prompt = build_prompt(payload)

    response = completion(
        model="groq/openai/gpt-oss-120b",
        messages=[{"role": "user", "content": prompt}],
        api_key=GROQ_API_KEY,
        max_tokens=4000,
        timeout=120,
        stream=True,
    )

    for chunk in response:
        delta = chunk.choices[0].delta.content
        if delta:
            yield delta