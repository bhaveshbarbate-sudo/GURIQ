path = r'c:\Users\bhave\GURIQ\backend\_verify_phase23.py'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

old = '''# Evaluate and advance — must be a no-op (user must explicitly start).
result = intelligence.evaluate_and_advance(NotStartedUser())
assert result is None, f"not_started should be no-op, got: {result}"
# State must still be not_started.
state_ns_after = onboarding_service.get_state_for_user(NotStartedUser())
assert state_ns_after.status == "not_started"
assert state_ns_after.current_stage is None
print("  OK: not_started -> evaluate_and_advance is a no-op (state unchanged)")'''

new = '''# Evaluate and advance — must be a no-op (user must explicitly start).
result = intelligence.evaluate_and_advance(NotStartedUser())
assert result is not None, f"not_started should return the state, got: {result}"
assert result.status == "not_started", f"expected not_started, got: {result.status}"
assert result.current_stage is None, f"expected no stage, got: {result.current_stage}"
# State must still be not_started.
state_ns_after = onboarding_service.get_state_for_user(NotStartedUser())
assert state_ns_after.status == "not_started"
assert state_ns_after.current_stage is None
print("  OK: not_started -> evaluate_and_advance is a no-op (state unchanged)")'''

if old in content:
    content = content.replace(old, new)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)
    print("REPLACED OK")
else:
    print("NOT FOUND")
