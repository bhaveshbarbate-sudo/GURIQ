import os
import sys
import litellm
sys.path.insert(0, 'C:/Users/bhave/GURIQ/backend')

# Set environment for FreeLLMAPI
os.environ["AI_PROVIDER"] = "freellmapi"
os.environ["AI_MODEL"] = "glm-4.5-flash"
os.environ["FREELLM_API_KEY"] = "dummy"
os.environ["FREELLM_API_BASE"] = "http://localhost:3001/v1"

# Enable litellm debug
os.environ['LITELLM_LOG'] = 'DEBUG'

from app.modules.ai.providers import complete, verify_real_provider, get_config, get_mode

print("=== Config ===")
cfg = get_config()
print(f"Provider: {cfg.provider}")
print(f"Model: {cfg.model}")

print("\n=== Mode ===")
print(f"Mode: {get_mode()}")

# Test with openai/ prefix - this is the correct format for custom OpenAI-compatible endpoints
print("\n=== Testing with openai/ prefix (correct format for custom base) ===")
try:
    response = litellm.completion(
        model="openai/glm-4.5-flash",
        messages=[{"role": "user", "content": "Say hello"}],
        api_base="http://localhost:3001/v1",
        api_key="dummy",
        max_tokens=50,
        temperature=0.7
    )
    print(f"SUCCESS: {response.choices[0].message.content}")
except Exception as e:
    print(f"FAILED: {type(e).__name__}: {str(e)[:300]}")

# Try different potential API keys
print("\n=== Testing different API keys ===")
test_keys = ["dummy", "test", "sk-dummy", "freellmapi", "", "none", "local"]
for key in test_keys:
    try:
        response = litellm.completion(
            model="openai/glm-4.5-flash",
            messages=[{"role": "user", "content": "Say hello"}],
            api_base="http://localhost:3001/v1",
            api_key=key,
            max_tokens=50,
            temperature=0.7
        )
        print(f"Key '{key}' SUCCESS: {response.choices[0].message.content}")
        break
    except Exception as e:
        err_str = str(e)
        if "401" in err_str or "authentication" in err_str.lower() or "invalid api key" in err_str.lower():
            print(f"Key '{key}' -> 401/auth error")
        else:
            print(f"Key '{key}' -> {type(e).__name__}: {err_str[:100]}")

# Try to get models list via openai format
print("\n=== Trying to list models via openai format ===")
try:
    models = litellm.get_model_list(custom_llm_provider="openai", api_base="http://localhost:3001/v1", api_key="dummy")
    print(f"Models: {models}")
except Exception as e:
    print(f"get_model_list failed: {type(e).__name__}: {e}")

# Try the /v1/models endpoint directly with openai/ format key
import requests
print("\n=== Trying /v1/models with various keys ===")
for key in ["dummy", "test", "sk-dummy", "freellmapi", "local", "openai"]:
    try:
        r = requests.get("http://localhost:3001/v1/models", headers={"Authorization": f"Bearer {key}"}, timeout=5)
        print(f"Key '{key}': {r.status_code} - {r.text[:200]}")
    except Exception as e:
        print(f"Key '{key}': Error={e}")