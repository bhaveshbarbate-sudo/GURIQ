import os
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["DATABASE_URL"] = "sqlite:///./debug_login.db"
os.environ["RATE_LIMIT_ENABLED"] = "false"
import sys
sys.path.insert(0, 'backend')
from app.database.base import Base
from app.main import app
from app.config import Settings
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.dependencies import get_db
from fastapi.testclient import TestClient

# Create engine and tables
engine = create_engine(
    "sqlite:///./debug_login.db",
    connect_args={"check_same_thread": False},
)
Base.metadata.create_all(engine)

# Create a connection and start a transaction
connection = engine.connect()
transaction = connection.begin()

# Create a sessionmaker bound to this connection
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=connection)

# Override get_db to return a session from the transaction
def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()

app.dependency_overrides[get_db] = override_get_db

# Create a test client
client = TestClient(app)

# Try to create a user via the signup endpoint
signup_resp = client.post(
    "/api/v1/auth/signup",
    json={"email": "test@example.com", "password": "password123", "full_name": "Test User"},
)
print("Signup status:", signup_resp.status_code)
print("Signup cookies:", signup_resp.cookies)
if signup_resp.status_code != 201:
    print("Signup response:", signup_resp.text)
    # Maybe user already exists? try login
else:
    print("Signup successful")

# Now login
login_resp = client.post(
    "/api/v1/auth/login",
    json={"email": "test@example.com", "password": "password123"},
)
print("Login status:", login_resp.status_code)
print("Login cookies:", login_resp.cookies)
if login_resp.status_code != 200:
    print("Login response:", login_resp.text)
else:
    print("Login successful")
    # Now try to refresh
    refresh_resp = client.post("/api/v1/auth/refresh")
    print("Refresh status:", refresh_resp.status_code)
    print("Refresh cookies:", refresh_resp.cookies)
    if refresh_resp.status_code != 200:
        print("Refresh response:", refresh_resp.text)

# Clean up
app.dependency_overrides.clear()
transaction.rollback()
connection.close()