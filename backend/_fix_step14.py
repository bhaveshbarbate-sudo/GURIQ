path = r'c:\Users\bhave\GURIQ\backend\_verify_phase23.py'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

old = '''service.provider_complete = fake_complete_full
try:
    outcome = service.chat(
        user=Phase23User(),
        message="I want to learn ML and I know Python",
        conversation_id=state_p23.conversation_id,
    )
    assert outcome.reply
    # State should have advanced through goal and learning_profile to completed.
    state_p23_after = onboarding_service.get_state_for_user(Phase23User())
    assert state_p23_after.status == "completed", (
        f"Expected status=completed, got: {state_p23_after.status}"
    )
    assert state_p23_after.completed_at is not None
    print("  OK: chat with goal + skills signals -> onboarding COMPLETED")
finally:
    service.provider_complete = original_complete'''

new = '''service.provider_complete = fake_complete_full
try:
    # First chat: advances from goal to learning_profile.
    outcome = service.chat(
        user=Phase23User(),
        message="I want to learn ML and I know Python",
        conversation_id=state_p23.conversation_id,
    )
    assert outcome.reply
    state_p23_after = onboarding_service.get_state_for_user(Phase23User())
    assert state_p23_after.current_stage == "learning_profile", (
        f"Expected stage=learning_profile, got: {state_p23_after.current_stage}"
    )
    # Second chat: advances from learning_profile to completed.
    outcome = service.chat(
        user=Phase23User(),
        message="I want to learn ML and I know Python",
        conversation_id=state_p23.conversation_id,
    )
    assert outcome.reply
    state_p23_after = onboarding_service.get_state_for_user(Phase23User())
    assert state_p23_after.status == "completed", (
        f"Expected status=completed, got: {state_p23_after.status}"
    )
    assert state_p23_after.completed_at is not None
    print("  OK: chat with goal + skills signals -> onboarding COMPLETED")
finally:
    service.provider_complete = original_complete'''

if old in content:
    content = content.replace(old, new)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)
    print("REPLACED OK")
else:
    print("NOT FOUND")
