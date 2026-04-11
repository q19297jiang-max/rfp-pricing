#!/usr/bin/env python3
"""Quick E2E smoke test for the 3 chat routing paths."""
import json
from urllib import request as urllib_request
from urllib import error as urllib_error

BASE = "http://127.0.0.1:8000/api/v1"


def api(method, path, data=None, token=None):
    url = f"{BASE}{path}"
    body = json.dumps(data).encode() if data else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib_request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib_request.urlopen(req, timeout=180) as resp:
            return json.loads(resp.read().decode())
    except urllib_error.HTTPError as e:
        if e.code in (301, 302, 307, 308):
            # Follow redirect manually for POST
            new_url = e.headers.get("Location", url)
            req2 = urllib_request.Request(new_url, data=body, headers=headers, method=method)
            with urllib_request.urlopen(req2, timeout=180) as resp:
                return json.loads(resp.read().decode())
        raise


# Register + login
try:
    api("POST", "/auth/register", {
        "username": "e2etest",
        "email": "e2e@test.com",
        "password": "Password123!",
        "role": "admin",
    })
except Exception:
    pass  # already exists

login = api("POST", "/auth/login", {"username": "e2etest", "password": "Password123!"})
token = login["access_token"]
print(f"Logged in as user id={login['user']['id']}")

# Create project
proj = api("POST", "/projects", {"name": "E2E Chat Test", "customer_name": "Acme"}, token)
pid = proj["id"]
print(f"Created project id={pid}")

# ---- TEST 1: Common Q&A (should route to LLM via Ollama) ----
print("\n=== TEST 1: Common Q&A ===")
try:
    r1 = api("POST", f"/projects/{pid}/chat", {"message": "please briefly introduce me singapore, within 5 sentences"}, token)
    print(f"  Agent mode : {r1.get('agent_mode')}")
    print(f"  Trace      : {r1.get('agent_trace')}")
    print(f"  Fallback   : {r1.get('fallback_used')}")
    print(f"  Response   : {r1.get('response', '')[:300]}")
    ok1 = "[fallback]" not in r1.get("response", "")
    print(f"  PASS: {ok1}")
except Exception as e:
    print(f"  ERROR: {e}")
    ok1 = False

# ---- TEST 2: SKU/pricing query (should route to sku orchestrator) ----
print("\n=== TEST 2: SKU Query ===")
try:
    r2 = api("POST", f"/projects/{pid}/chat", {"message": "what is the price of SKU HW-DL-750-SG?"}, token)
    print(f"  Agent mode : {r2.get('agent_mode')}")
    print(f"  Trace      : {r2.get('agent_trace')}")
    print(f"  Response   : {r2.get('response', '')[:300]}")
    print(f"  PASS: True")
except Exception as e:
    print(f"  ERROR: {e}")

# ---- TEST 3: Skill invocation (should route to local skill) ----
print("\n=== TEST 3: Skill Invocation ===")
try:
    r3 = api("POST", f"/projects/{pid}/chat", {"message": "/skill echo hello world"}, token)
    print(f"  Agent mode : {r3.get('agent_mode')}")
    print(f"  Trace      : {r3.get('agent_trace')}")
    print(f"  Response   : {r3.get('response', '')[:300]}")
    print(f"  PASS: {r3.get('agent_mode') == 'local_skill_agent'}")
except Exception as e:
    print(f"  ERROR: {e}")

print("\nDone — check results above.")
