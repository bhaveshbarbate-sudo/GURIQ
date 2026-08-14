"""Fix STEP 19l in _verify_phase23.py to check for actual field definitions."""
import os

path = r"c:\Users\bhave\GURIQ\backend\_verify_phase23.py"

with open(path, "r", encoding="utf-8") as f:
    content = f.read()

old = '''# 19l. Onboarding schemas must NOT contain user_id.
onb_schemas_content = open(
    os.path.join(BASE, "app/modules/onboarding/schemas.py"), encoding="utf-8"
).read()
assert "user_id" not in onb_schemas_content, (
    "Onboarding schemas must NOT contain user_id"
)
print("  OK: onboarding schemas do not contain user_id")'''

new = '''# 19l. Onboarding schemas must NOT contain user_id as a field.
onb_schemas_content = open(
    os.path.join(BASE, "app/modules/onboarding/schemas.py"), encoding="utf-8"
).read()
import re as _re_step19l
has_user_id_field = bool(_re_step19l.search(
    r"^\\s*user_id\\s*[:=]", onb_schemas_content, _re_step19l.MULTILINE
))
assert not has_user_id_field, (
    "Onboarding schemas must NOT contain user_id as a field"
)
print("  OK: onboarding schemas do not contain user_id as a field")'''

if old not in content:
    print("ERROR: old block not found in file")
    raise SystemExit(1)

content = content.replace(old, new)

with open(path, "w", encoding="utf-8") as f:
    f.write(content)

print("STEP 19l fix applied successfully")

# Verify
with open(path, "r", encoding="utf-8") as f:
    verify = f.read()
if "has_user_id_field" in verify:
    print("VERIFIED: fix is in place")
else:
    print("ERROR: fix not in place after write")
    raise SystemExit(1)
