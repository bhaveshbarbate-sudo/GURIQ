"""
Wrapper to set dummy env vars BEFORE importing app modules,
then run the Phase 2.4.2 Part 3 verification.

This is needed because app.database.connection creates an engine
at import time using Settings().DATABASE_URL, which is None
without a .env file. The verification only inspects the
integration service in-process — it never connects to a real DB.
"""

from __future__ import annotations

import os

# Set dummy env vars BEFORE any app imports
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg2://user:pass@localhost:5432/guriq_test",
)
os.environ.setdefault("SECRET_KEY", "test_secret_key_for_verification_only")
os.environ.setdefault("AI_PROVIDER", "mock")

# Now run the verification
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Import the verification module and run its main()
import importlib.util

spec = importlib.util.spec_from_file_location(
    "_verify_phase242_part3",
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "_verify_phase242_part3.py",
    ),
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
sys.exit(mod.main())
