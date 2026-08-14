"""Fix t53: filter evaluations by COMPLETED status in integration layer."""
path = r'backend\app\modules\evaluations\integration.py'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

old = '    return get_evaluations_for_attempt(user, mission_attempt_id)'
new = '''    all_rows = get_evaluations_for_attempt(user, mission_attempt_id)
    # Filter to only COMPLETED evaluations. PENDING and FAILED
    # rows are internal state and are not exposed via the read API.
    return [row for row in all_rows if row.status == STATUS_COMPLETED]'''

if old in content:
    content = content.replace(old, new, 1)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)
    print('SUCCESS: integration.py updated')
else:
    print('NOT FOUND: old text not in file')
