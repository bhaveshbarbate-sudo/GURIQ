import os

files = [
    r'c:\Users\bhave\GURIQ\docs\Phase_Roadmap.md',
    r'c:\Users\bhave\GURIQ\docs\Feature_Specification.md',
    r'c:\Users\bhave\GURIQ\docs\API_Architecture.md',
    r'c:\Users\bhave\GURIQ\docs\Database_Architecture.md',
]
for f in files:
    if not os.path.exists(f):
        print(f'MISSING: {f}')
        continue
    with open(f, 'r', encoding='utf-8') as fh:
        text = fh.read()
    lines = text.splitlines()
    h1 = sum(1 for l in lines if l.startswith('# '))
    h2 = sum(1 for l in lines if l.startswith('## '))
    h3 = sum(1 for l in lines if l.startswith('### '))
    has_phase29b = 'Phase 2.9b' in text or '2.9b' in text
    print(f'OK: {os.path.basename(f)} | {len(text)} chars | {len(lines)} lines | H1={h1} H2={h2} H3={h3} | Phase2.9b={has_phase29b}')
