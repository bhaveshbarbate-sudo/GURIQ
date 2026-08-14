path = r'c:\Users\bhave\GURIQ\backend\_verify_phase23.py'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

old = '''# 4b. User with no onboarding state -> no-op.
result = intelligence.evaluate_and_advance(NoStateUser())
assert result is None
print("  OK: user with no onboarding state -> no-op (returns None)")'''

new = '''# 4b. User with no onboarding state -> lazily creates not_started state, no advancement.
result = intelligence.evaluate_and_advance(NoStateUser())
assert result is not None, "should return the lazily-created not_started state"
assert result.status == "not_started", f"expected not_started, got: {result.status}"
assert result.current_stage is None, f"expected no stage, got: {result.current_stage}"
print("  OK: user with no onboarding state -> not_started state, no advancement")'''

if old in content:
    content = content.replace(old, new)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)
    print("REPLACED OK")
else:
    print("NOT FOUND - old text not in file")
    # Debug: show what's around line 232
    lines = content.split('\n')
    for i in range(230, 240):
        if i < len(lines):
            print(f"  line {i+1}: {repr(lines[i])}")
