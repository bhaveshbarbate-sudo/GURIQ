from sqlalchemy import create_engine
from app.config import Settings
import os
from dotenv import load_dotenv

# Ensure .env is loaded
load_dotenv()

settings = Settings()
DATABASE_URL = settings.DATABASE_URL or os.getenv("DATABASE_URL", "sqlite:///./guriq.db")

engine = create_engine(DATABASE_URL)
