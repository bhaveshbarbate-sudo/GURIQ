"""Fix t27 in _verify_phase29a.py to be more specific about sensitive logging."""
import sys

path = r'c:\Users\bhave\GURIQ\backend\_verify_phase29a.py'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# Find the t27 function
marker = 'def t27_no_sensitive_logging_introduced() -> None:'
idx = content.find(marker)
if idx == -1:
    print("ERROR: t27 function not found")
    sys.exit(1)

# Find the end of the function (next def or end of file)
end_idx = content.find('\n\ndef ', idx + len(marker))
if end_idx == -1:
    end_idx = len(content)

old_func = content[idx:end_idx]
print("OLD FUNC:")
print(old_func)
print("---END OLD---")

new_func = '''def t27_no_sensitive_logging_introduced() -> None:
    """No sensitive logging should be introduced in Phase 2.9a."""
    import re
    from app.modules.missions import router as missions_router_module

    source = inspect.getsource(missions_router_module)
    # Strip docstrings and comments to avoid false positives on words
    # like "secret" or "token" that legitimately appear in security
    # documentation describing what is NEVER returned.
    code_only_lines: list[str] = []
    in_docstring = False
    for line in source.splitlines():
        stripped = line.strip()
        if \'"""\' in stripped or "\'\'\'" in stripped:
            in_docstring = not in_docstring
            continue
        if in_docstring:
            continue
        if stripped.startswith("#"):
            continue
        code_only_lines.append(line)
    code_only = "\\n".join(code_only_lines).lower()

    sensitive_patterns = [
        (r"logger\\.\\w+\\([^)]*password", "password"),
        (r"logger\\.\\w+\\([^)]*api_key", "api_key"),
        (r"logger\\.\\w+\\([^)]*secret", "secret"),
        (r"logger\\.\\w+\\([^)]*token", "token"),
        (r"print\\([^)]*password", "password"),
        (r"print\\([^)]*api_key", "api_key"),
        (r"print\\([^)]*secret", "secret"),
        (r"print\\([^)]*token", "token"),
        (r"logging\\.\\w+\\([^)]*password", "password"),
        (r"logging\\.\\w+\\([^)]*api_key", "api_key"),
        (r"logging\\.\\w+\\([^)]*secret", "secret"),
        (r"logging\\.\\w+\\([^)]*token", "token"),
    ]
    for pattern, name in sensitive_patterns:
        match = re.search(pattern, code_only)
        assert match is None, (
            f"Router must not log {name} (found: {match.group(0)!r})"
        )'''

content = content[:idx] + new_func + content[end_idx:]
with open(path, 'w', encoding='utf-8') as f:
    f.write(content)
print("REPLACEMENT APPLIED")
