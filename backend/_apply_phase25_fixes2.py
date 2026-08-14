"""
Apply additional fixes to _verify_phase25.py:
  Fix 3: Add explicit load_dotenv() with absolute path to backend/.env
  Fix 4: Fix effective_route_contexts (it's a method, not a property)
"""
from pathlib import Path

path = Path(r"c:\Users\bhave\GURIQ\backend\_verify_phase25.py")
src = path.read_text(encoding="utf-8")

# ---------------------------------------------------------------------------
# Fix 3: Add explicit load_dotenv() at the top of the script
# ---------------------------------------------------------------------------
old_block_3 = '''from __future__ import annotations

import inspect
import re
import sys
import traceback
from typing import Any


# ---------------------------------------------------------------------------
# TEST-ONLY SQLite JSONB compilation shim'''

new_block_3 = '''from __future__ import annotations

import inspect
import os
import re
import sys
import traceback
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Load .env from the backend directory BEFORE importing app modules.
# The verification script may be run from any CWD, so we explicitly
# load backend/.env to ensure SECRET_KEY and DATABASE_URL are set.
# ---------------------------------------------------------------------------
_BACKEND_DIR = Path(__file__).resolve().parent
_DOTENV_PATH = _BACKEND_DIR / ".env"
if _DOTENV_PATH.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=str(_DOTENV_PATH), override=True)


# ---------------------------------------------------------------------------
# TEST-ONLY SQLite JSONB compilation shim'''

assert old_block_3 in src, "Fix 3 anchor not found"
src = src.replace(old_block_3, new_block_3, 1)

# ---------------------------------------------------------------------------
# Fix 4: effective_route_contexts is a method, call it
# ---------------------------------------------------------------------------
old_block_4 = '''        # _IncludedRouter: inspect its effective routes.
        if rtype == "_IncludedRouter":
            try:
                for ctx in r.effective_route_contexts:
                    ctx_path = getattr(ctx, "path", "")
                    ctx_prefix = getattr(ctx, "prefix", "")
                    if (
                        ctx_path.startswith("/roadmap")
                        or ctx_prefix == "/roadmap"
                    ):
                        roadmap_routes.append(
                            (rtype, ctx_path, ctx_prefix)
                        )
                        break
            except AttributeError:
                pass'''

new_block_4 = '''        # _IncludedRouter: inspect its effective routes.
        # effective_route_contexts is a METHOD, not a property.
        if rtype == "_IncludedRouter":
            try:
                contexts = r.effective_route_contexts()
                for ctx in contexts:
                    ctx_path = getattr(ctx, "path", "")
                    ctx_prefix = getattr(ctx, "prefix", "")
                    if (
                        ctx_path.startswith("/roadmap")
                        or ctx_prefix == "/roadmap"
                    ):
                        roadmap_routes.append(
                            (rtype, ctx_path, ctx_prefix)
                        )
                        break
            except (AttributeError, TypeError):
                pass'''

assert old_block_4 in src, "Fix 4 anchor not found"
src = src.replace(old_block_4, new_block_4, 1)

path.write_text(src, encoding="utf-8")
print("Fixes 3 and 4 applied successfully.")
