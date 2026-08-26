from sqlalchemy import create_engine
from app.config import Settings

settings = Settings()
DATABASE_URL = settings.DATABASE_URL

engine = create_engine(DATABASE_URL)
