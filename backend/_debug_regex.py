
import re
_JSON_BLOCK_RE = re.compile(r"```(?:json|JSON)?\s*\n(\{.*?\})\s*```\s*\Z", re.DOTALL)

def test(name, reply):
    match = _JSON_BLOCK_RE.search(reply)
    if match:
        print(f"{name}: MATCHED, group(1)={match.group(1)!r}")
    else:
        print(f"{name}: FAILED")

# 1. Standard
test("Standard", 'Some text\n```json\n{"a": 1}\n```')

# 2. With extra newline at end (what my previous replace added)
test("Extra Newline", 'Some text\n```json\n{"a": 1}\n```\n')

# 3. Exactly what my first replace probably did (no space before ```)
test("No space", 'Some text\n```json\n{"a": 1}\n```')

# 4. Multiline JSON
test("Multiline JSON", 'Some text\n```json\n{\n  "a": 1\n}\n```')

# 5. \Z check
test("Text after", 'Some text\n```json\n{"a": 1}\n```\nExtra text')
