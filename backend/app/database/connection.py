from sqlalchemy import create_engine
from app.config import Settings

DATABASE_URL = Settings().DATABASE_URL

engine = create_engine(DATABASE_URL)