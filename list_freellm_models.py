import os
import requests

# Try to find the actual API key format or check if there's a way to list models
# Check if there's a UI dashboard accessible
print("=== Checking FreeLLMAPI UI ===")
try:
    r = requests.get("http://localhost:3001", timeout=5)
    print(f"Root: {r.status_code} - {len(r.text)} chars")
    # Check if there are any script references that might reveal API structure
    if "api" in r.text.lower():
        import re
        # Find any API endpoint references
        urls = re.findall(r'["\'](/api/[^"\']+)["\']', r.text)
        for u in urls:
            print(f"  Found: {u}")
except Exception as e:
    print(f"Error: {e}")

# Try to check if FreeLLMAPI supports a different auth mechanism
# Maybe it expects the key in a query param or different header
print("\n=== Trying query param auth ===")
for url in [
    "http://localhost:3001/v1/models?api_key=dummy",
    "http://localhost:3001/v1/models?key=dummy",
    "http://localhost:3001/v1/models?access_token=dummy",
]:
    try:
        r = requests.get(url, timeout=5)
        print(f"  {url}: {r.status_code} - {r.text[:200]}")
    except Exception as e:
        print(f"  {url}: Error={e}")

# Check if the server has a specific admin endpoint or settings
print("\n=== Checking for admin/settings endpoints ===")
for endpoint in ["/api/settings", "/api/admin", "/api/keys", "/api/servers", "/api/providers"]:
    try:
        r = requests.get(f"http://localhost:3001{endpoint}", timeout=5)
        print(f"  {endpoint}: {r.status_code} - {r.text[:300]}")
    except Exception as e:
        print(f"  {endpoint}: Error={e}")

# Try to see if FreeLLMAPI has a models page or endpoint that doesn't require auth
print("\n=== Checking for public endpoints ===")
for endpoint in ["/models", "/v1/models/public", "/v1/models/free", "/v1/models/available"]:
    try:
        r = requests.get(f"http://localhost:3001{endpoint}", timeout=5)
        print(f"  {endpoint}: {r.status_code} - {r.text[:300]}")
    except Exception as e:
        print(f"  {endpoint}: Error={e}")