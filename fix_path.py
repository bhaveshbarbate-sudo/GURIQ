import os
import sys
from pathlib import Path

print("Current directory:", os.getcwd())
print("__file__:", __file__)
print("Path(__file__):", Path(__file__))
print("Path(__file__).parent:", Path(__file__).parent)
print("Path(__file__).parent / 'backend':", Path(__file__).parent / "backend")
print("Does (Path(__file__).parent / 'backend') exist?", (Path(__file__).parent / "backend").exists())

# Now set the backend path correctly
backend_path = Path(__file__).parent / "backend"
print("Backend path:", backend_path)
print("Backend path exists:", backend_path.exists())

if str(backend_path) not in sys.path:
    sys.path.insert(0, str(backend_path))
    print(f"Added {backend_path} to sys.path")
else:
    print(f"{backend_path} already in sys.path")

# Now try to import
try:
    from app.database.base import Base
    print("SUCCESS: imported app.database.base")
except Exception as e:
    print("FAILED to import app.database.base:", e)
    import traceback
    traceback.print_exc()