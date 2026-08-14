"""Fix STEP 19m in _verify_phase23.py to reflect correct one-stage-per-call behavior."""
import os

path = r"c:\Users\bhave\GURIQ\backend\_verify_phase23.py"

with open(path, "r", encoding="utf-8") as f:
    content = f.read()

old = '''    # The state should have advanced through all stages (since all
    # allowlisted fields were filled), but this is expected behavior —
    # the intelligence layer correctly evaluated the profile and
    # advanced/completed. The security boundary is that non-allowlisted
    # fields cannot be written.
    state_inj_after = onboarding_service.get_state_for_user(InjectionUser())
    assert state_inj_after.status == "completed"
    print("  OK: state advanced correctly based on allowlisted fields only")'''

new = '''    # The intelligence layer advances ONE stage per chat call (forward-only,
    # one-stage-per-call). So after a single chat, the state should have
    # advanced from identity -> goal (since name was filled), but NOT
    # completed (since goal and learning_profile stages still need their
    # own evaluation calls). This is the correct security behavior:
    # prompt-injection cannot force rapid completion.
    state_inj_after = onboarding_service.get_state_for_user(InjectionUser())
    assert state_inj_after.status == "in_progress", (
        f"Expected status=in_progress after one chat, got {state_inj_after.status}"
    )
    assert state_inj_after.current_stage == "goal", (
        f"Expected current_stage=goal after one chat, got {state_inj_after.current_stage}"
    )
    print("  OK: state advanced ONE stage per call (identity -> goal), not force-completed")'''

if old not in content:
    print("ERROR: old block not found in file")
    raise SystemExit(1)

content = content.replace(old, new)

with open(path, "w", encoding="utf-8") as f:
    f.write(content)

print("STEP 19m fix applied successfully")

# Verify
with open(path, "r", encoding="utf-8") as f:
    verify = f.read()
if "ONE stage per call" in verify:
    print("VERIFIED: fix is in place")
else:
    print("ERROR: fix not in place after write")
    raise SystemExit(1)
