"""
Fix t72: Update the PATCH /roadmaps/{id} payload to use the correct
RoadmapModifyRequest schema field: modification_request (string),
not is_active (which is forbidden by extra='forbid').
"""
from pathlib import Path

path = Path(__file__).resolve().parent / "_verify_phase29c.py"
src = path.read_text(encoding="utf-8")

old = '''    client = TestClient(app)
    resp = client.patch(
        f"/roadmaps/{roadmap_id}",
        json={"is_active": False},
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 200, f"expected 200, got {resp.status_code}: {resp.text}"'''

new = '''    client = TestClient(app)
    resp = client.patch(
        f"/roadmaps/{roadmap_id}",
        json={"modification_request": "Make phase 2 focus on TypeScript instead of JavaScript."},
        headers=_make_auth_header(user_id),
    )
    assert resp.status_code == 200, f"expected 200, got {resp.status_code}: {resp.text}"'''

if old not in src:
    print("ERROR: old block not found in file")
    raise SystemExit(1)

if src.count(old) != 1:
    print(f"ERROR: old block found {src.count(old)} times, expected 1")
    raise SystemExit(1)

src = src.replace(old, new)
path.write_text(src, encoding="utf-8")
print("SUCCESS: t72 payload updated to use modification_request")
