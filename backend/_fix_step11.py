path = r'c:\Users\bhave\GURIQ\backend\_verify_phase23.py'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

old = '''# Evaluate owner — should complete.
intelligence.evaluate_and_advance(OwnerUser())
state_o_after = onboarding_service.get_state_for_user(OwnerUser())
assert state_o_after.status == "completed"
print("  OK: owner completed onboarding")'''

new = '''# Evaluate owner — should advance through all stages to completed.
# Note: evaluate_and_advance advances ONE stage per call, so we call it
# multiple times to advance through identity -> goal -> learning_profile -> completed.
intelligence.evaluate_and_advance(OwnerUser())
intelligence.evaluate_and_advance(OwnerUser())
intelligence.evaluate_and_advance(OwnerUser())
state_o_after = onboarding_service.get_state_for_user(OwnerUser())
assert state_o_after.status == "completed", f"expected completed, got: {state_o_after.status}"
print("  OK: owner completed onboarding")'''

if old in content:
    content = content.replace(old, new)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)
    print("REPLACED OK")
else:
    print("NOT FOUND")
