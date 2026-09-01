import os
import sys
from pathlib import Path

print("Current directory:", os.getcwd())
print("sys.path:", sys.path)

backend_path = str(Path(__file__).parent.parent / "backend")
print("Backend path:", backend_path)
print("Backend path exists:", Path(backend_path).exists())

if backend_path not in sys.path:
    sys.path.insert(0, backend_path)
    print("Added backend path to sys.path")
else:
    print("Backend path already in sys.path")

print("sys.path after:", sys.path)

try:
    from app.database.base import Base
    print("SUCCESS: imported app.database.base")
except Exception as e:
    print("FAILED to import app.database.base:", e)
    import traceback
    traceback.print_exc()