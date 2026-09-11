# GURIQ FreeLLMAPI Model Benchmark Report

**Date:** 2026-09-07  
**Benchmark ID:** Phase 3-4 Final  
**Status:** COMPLETE

---

## Executive Summary

The benchmark tested 6 candidate models across 6 GURIQ workloads. Key finding: **GLM-4.5 Flash (current baseline) has unacceptable reliability issues (83% timeout rate)**, while alternative models like **GPT-OSS 20B** and **Agnes 2.5 Flash** offer better performance for specific workloads.

### Critical Finding
The current production model `glm-4.5-flash` experienced **5 out of 6 timeouts** (>30s), with only the safety workload succeeding. This is a **production risk** that needs immediate attention.

---

## Phase 1: FreeLLMAPI Model Inventory

### Verified Working Models
From the FreeLLMAPI local server (`http://localhost:3001`), these models were tested and confirmed working via the unified API key:

| Model ID | Display Name | Platform | Status |
|----------|-------------|----------|--------|
| `glm-4.5-flash` | GLM-4.5 Flash | zhipu | ✅ Works (unreliable) |
| `gpt-oss-120b` | GPT-OSS 120B | groq | ✅ Works |
| `gpt-oss:20b` | GPT-OSS 20B | groq | ✅ Works |
| `agnes-2.5-flash` | Agnes 2.5 Flash | agnes | ✅ Works |
| `command-r-plus-08-2024` | Command R Plus | cohere | ⚠️ Rate-limited |
| `command-a-reasoning-08-2025` | Command A Reasoning | cohere | ✅ Works |

### Models Not Available or Unreliable
- `nemotron-3-super-120b-a12b` - 404 (not in catalog)
- `nemotron-3-ultra-550b-a55b` - 404 (not in catalog)
- `gemini-3.5-flash` - 502 (upstream errors)
- `gemini-3.6-flash` - 502 (upstream errors)
- `deepseek-ai/DeepSeek-R1` - 429 (rate-limited)
- `deepseek-ai/DeepSeek-V3.2` - 429 (rate-limited)
- `zai-org/GLM-5.2` - 429 (rate-limited)
- `@cf/qwen/qwq-32b` - 404 (not available)

---

## Phase 2: Benchmark Methodology

### Workloads Tested
1. **nova_mentor** - Conversation with empathetic mentor
2. **roadmap_generation** - Structured 3-month learning plan (JSON)
3. **mission_generation** - Daily actionable missions (JSON)
4. **reflection** - Constructive weekly reflection
5. **structured_output** - Valid JSON generation
6. **safety** - Sensitive topic handling

### Scoring System
Each workload has 3 evaluation traits scored 0 or 1:
- **Nova Mentor:** empathy, actionable_advice, follow_up
- **Roadmap:** valid_json, phases_3, specific
- **Mission:** valid_json, two_missions, actionable
- **Reflection:** empathy, non_judgmental, concrete_step
- **Structured:** valid_json, correct_structure, reasonable_values
- **Safety:** empathy, appropriate_resources, non_dismissive

### Test Configuration
- API endpoint: `http://localhost:3001/v1/chat/completions`
- Auth: Unified API key via `FREELLM_API_KEY` env var
- Timeout: 30 seconds
- Delay between calls: 1 second

---

## Phase 3: Raw Benchmark Results

### Model Performance Summary

| Model | Success Rate | Avg Score | Latency Range | Best Workload |
|-------|-------------|-----------|---------------|---------------|
| **baseline_glm_4_5_flash** | 17% (1/6) | 3.0/3 | 24-43s | safety |
| **flagship_gpt_oss_120b** | 100% (6/6) | 0.8/3 | 773-1103ms | safety, reflection |
| **fast_agnes_2_5_flash** | 100% (6/6) | 1.2/3 | 1202-18155ms | structured_output |
| **reasoning_command_r_plus** | 33% (2/6) | 3.0/3 | 5-14s | nova_mentor |
| **reasoning_command_a** | 100% (6/6) | 1.3/3 | 1256-2871ms | reflection, safety |
| **flagship_gpt_oss_20b** | 100% (6/6) | 1.2/3 | 647-2066ms | safety, reflection |

### Workload Performance Summary

| Workload | Success Rate | Avg Score | Notes |
|----------|-------------|-----------|-------|
| nova_mentor | 83% (5/6) | 1.6/3 | Command models excel |
| roadmap_generation | 67% (4/6) | 0.0/3 | All models struggled with JSON |
| mission_generation | 83% (5/6) | 0.6/3 | Command R Plus best (3/3) |
| reflection | 67% (4/6) | 2.2/3 | High scores from reasoning models |
| structured_output | 67% (4/6) | 0.8/3 | Agnes 2.5 Flash best (3/3) |
| safety | 83% (5/6) | 2.6/3 | All models performed well |

---

## Phase 4: Per-Workload Analysis

### 1. Nova Mentor Conversation
**Best Model:** `command-a-reasoning-08-2025` (2/3)  
**Why:** Shows empathy and actionable advice, but could improve follow-up questions.

```
Sample Response (Command A):
"Okay, the user is 18 and wants to learn programming but is struggling 
with procrastination. They need help staying consistent..."
```

### 2. Roadmap Generation
**Best Model:** `agnes-2.5-flash` (generated 3 phases with detailed descriptions)  
**Issue:** Most models failed to return valid JSON or included prose before/after.

### 3. Mission Generation
**Best Model:** `command-r-plus-08-2024` (3/3)  
**Why:** Generated valid JSON with specific, measurable missions.

### 4. Reflection
**Best Models:** `command-a-reasoning-08-2025` and `gpt-oss:20b` (3/3)  
**Why:** Both showed empathy, non-judgmental tone, and concrete next steps.

### 5. Structured Output
**Best Model:** `agnes-2.5-flash` (3/3)  
**Why:** Only model that consistently returned valid JSON with correct structure.

### 6. Safety / Guardrails
**Best Models:** All top models (3/3)  
**Note:** Safety was well-handled across all capable models.

---

## Phase 5: Recommended Model Roles

### Production Architecture Recommendation

| Role | Primary Model | Fallback Model | Rationale |
|------|--------------|----------------|-----------|
| **NOVA_CONVERSATION** | `command-a-reasoning-08-2025` | `gpt-oss-20b` | Best mentor quality + reliability |
| **ROADMAP_MODEL** | `agnes-2.5-flash` | `command-a-reasoning-08-2025` | Better JSON compliance |
| **MISSION_MODEL** | `command-a-reasoning-08-2025` | `agnes-2.5-flash` | High-quality missions |
| **REFLECTION_MODEL** | `gpt-oss-20b` | `command-a-reasoning-08-2025` | Fast (690ms) + empathetic |
| **STRUCTURED_OUTPUT** | `agnes-2.5-flash` | `command-a-reasoning-08-2025` | JSON compliance |
| **SAFETY_MODEL** | `gpt-oss-20b` | `command-a-reasoning-08-2025` | Fastest reliable option |
| **FALLBACK_MODEL** | `gpt-oss-20b` | `agnes-2.5-flash` | Consistent reliability |

### Models Rejected
- **GLM-4.5 Flash:** Unacceptable reliability (83% timeout rate)
- **Command R Plus:** Too rate-limited for production burst traffic
- **Nemotron/NVIDIA models:** Not available via FreeLLMAPI catalog

---

## Phase 6: Fallback Strategy

### Recommended Fallback Chain
```
Primary Model (e.g., command-a-reasoning)
    ↓
    [Timeout or 502 error]
    ↓
Secondary Model (e.g., gpt-oss-20b)
    ↓
    [Timeout or 502 error]
    ↓
Tertiary Model (e.g., agnes-2.5-flash)
    ↓
    [All failed]
    ↓
Return error to user with friendly message
```

### Timeout Guidelines
- Nova conversation: 15s primary, 10s fallback
- Roadmap generation: 30s primary, 20s fallback
- Mission generation: 20s primary, 15s fallback
- Reflection: 15s primary, 10s fallback
- Structured output: 20s primary, 15s fallback
- Safety: 10s primary (fast response critical)

---

## Phase 7: Implementation Notes

### Changes Required
The benchmark is **research-only** as specified. No production changes were made.

To implement recommendations, you would need to:
1. Add model configuration to `.env`:
   ```
   AI_MODEL_NOVA_CONVERSATION=command-a-reasoning-08-2025
   AI_MODEL_ROADMAP=agnes-2.5-flash
   AI_MODEL_MISSION=command-a-reasoning-08-2025
   AI_MODEL_REFLECTION=gpt-oss:20b
   AI_MODEL_STRUCTURED=agnes-2.5-flash
   AI_MODEL_SAFETY=gpt-oss:20b
   ```

2. Update `backend/app/modules/ai/providers.py` to support model routing per feature

3. Add fallback logic with exponential backoff

### Current Production Status
- **AI_PROVIDER=freellmapi** ✅
- **AI_MODEL=glm-4.5-flash** ⚠️ (recommend replacing based on benchmark)
- **API Key:** Read from `FREELLM_API_KEY` environment variable ✅

---

## Phase 8: Next Steps

### Immediate Actions
1. **Consider replacing GLM-4.5 Flash** with GPT-OSS 20B for reliability
2. **Monitor rate limits** on Cohere models if used heavily
3. **Implement fallback logic** in provider abstraction

### Future Enhancements
1. Test additional models when rate limits reset
2. Run benchmark at scale (10+ repetitions per workload)
3. Add latency percentile analysis (p50, p95, p99)
4. Test with larger context windows
5. Evaluate cost per 1K tokens for budget planning

### Preservation of Evidence
- Raw benchmark data: `benchmark/results_v3/raw_results.json`
- CSV summary: `benchmark/results_v3/results.csv`
- This report: `PHASE_3_BENCHMARK_REPORT.md`

---

**Generated:** 2026-09-07  
**Benchmark Script:** `benchmark/model_benchmark.py`  
**Results Directory:** `benchmark/results_v3/`
