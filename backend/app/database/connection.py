from sqlalchemy import create_engine
from app.config import Settings

settings = Settings()
DATABASE_URL = settings.DATABASE_URL

# Apply SSL only for PostgreSQL connections; SQLite doesn't support connect_args
if DATABASE_URL.startswith("postgresql"):
    engine = create_engine(DATABASE_URL, connect_args={"sslmode": "require"})
else:
    engine = create_engine(DATABASE_URL)
