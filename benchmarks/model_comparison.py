#!/usr/bin/env python3
"""
Benchmark script to compare FreeLLM glm-4.5-flash vs current production gpt-oss-120b
for GURIQ-specific use cases.
"""

import json
import os
import time
import requests
from datetime import datetime

# Configuration
# The API key must be supplied via the environment. It is intentionally NOT
# hardcoded: this file is tracked in git, so a committed key is a credential
# exposure incident (see P0.2 in the Phase 0 report).
FREELLM_API_KEY = os.environ.get("FREELLM_API_KEY", "")
FREELLM_BASE_URL = os.environ.get("FREELLM_API_BASE", "http://localhost:3001/v1")

# Test cases based on GURIQ evaluation criteria
TEST_CASES = [
    {
        "name": "first_time_mentor",
        "prompt": "I don't know what career I want. I'm good at coding but I keep losing motivation.",
        "evaluation_criteria": ["empathy", "diagnosis", "actionable_next_step", "mentor_quality"]
    },
    {
        "name": "goal_planning",
        "prompt": "I have three months to become good enough at Python to build real projects.",
        "evaluation_criteria": ["realistic_planning", "sequencing", "measurable_milestones"]
    },
    {
        "name": "mission_generation",
        "prompt": "Based on the goal: 'Become proficient in Python web development in 3 months', generate an appropriate daily mission.",
        "evaluation_criteria": ["specificity", "feasibility", "measurable_completion_criteria"]
    },
    {
        "name": "context_retention",
        "prompt": "Remember: I'm Alex, a beginner programmer interested in AI. My goal is to build a simple chatbot. I completed the Python basics mission yesterday. What should I work on today?",
        "evaluation_criteria": ["context_usage", "personalization", "goal_alignment"]
    },
    {
        "name": "reflection",
        "prompt": "I tried to complete my mission to learn Python loops but I only managed 20 minutes instead of the planned hour. I feel guilty about not finishing.",
        "evaluation_criteria": ["non_judgmental", "diagnosis", "recovery_plan"]
    }
]

def test_model(model_name, test_case):
    """Test a specific model with a test case."""
    url = f"{FREELLM_BASE_URL}/messages"
    headers = {
        "Authorization": f"Bearer {FREELLM_API_KEY}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": model_name,
        "messages": [
            {"role": "user", "content": test_case["prompt"]}
        ],
        "max_tokens": 200,
        "temperature": 0.7
    }

    start_time = time.time()
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        end_time = time.time()

        if response.status_code == 200:
            result = response.json()
            # Extract text content from the response
            content_parts = result.get("content", [])
            full_text = ""
            for part in content_parts:
                if part.get("type") == "text":
                    full_text += part.get("text", "")
                elif part.get("type") == "thinking":
                    # Include thinking process for analysis
                    full_text += f"[THINKING: {part.get('thinking', '')}] "

            return {
                "success": True,
                "response": full_text.strip(),
                "latency": end_time - start_time,
                "usage": result.get("usage", {}),
                "model": result.get("model", model_name),
                "id": result.get("id", "")
            }
        else:
            return {
                "success": False,
                "error": f"HTTP {response.status_code}: {response.text}",
                "latency": time.time() - start_time
            }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "latency": time.time() - start_time
        }

def run_benchmark():
    """Run benchmark comparison between models."""
    models_to_test = ["glm-4.5-flash", "gpt-oss-120b"]
    results = {}

    print("Starting GURIQ AI Model Benchmark")
    print("=" * 50)

    for model in models_to_test:
        print(f"\nTesting model: {model}")
        results[model] = {}

        for test_case in TEST_CASES:
            print(f"  Running test: {test_case['name']}")
            result = test_model(model, test_case)
            results[model][test_case["name"]] = result

            if result["success"]:
                print(f"    [PASS] Success ({result['latency']:.2f}s)")
                # Show first 100 chars of response
                preview = result["response"][:100] + "..." if len(result["response"]) > 100 else result["response"]
                print(f"    Preview: {preview}")
            else:
                print(f"    [FAIL] Failed: {result['error']}")

    # Save results
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    results_file = f"benchmarks/results_{timestamp}.json"

    with open(results_file, "w") as f:
        json.dump({
            "timestamp": timestamp,
            "models_tested": models_to_test,
            "test_cases": TEST_CASES,
            "results": results
        }, f, indent=2)

    print(f"\nResults saved to: {results_file}")

    # Print summary
    print("\n" + "=" * 50)
    print("BENCHMARK SUMMARY")
    print("=" * 50)

    for model in models_to_test:
        successful_tests = sum(1 for tc in TEST_CASES if results[model][tc["name"]]["success"])
        total_tests = len(TEST_CASES)
        avg_latency = sum(results[model][tc["name"]].get("latency", 0) for tc in TEST_CASES if results[model][tc["name"]]["success"]) / max(successful_tests, 1)

        print(f"{model}:")
        print(f"  Success Rate: {successful_tests}/{total_tests}")
        print(f"  Average Latency: {avg_latency:.2f}s")
        print()

    return results

if __name__ == "__main__":
    run_benchmark()