from sqlmodel import SQLModel, create_engine

from app.core.config import settings

engine = create_engine(settings.DATABASE_URL, echo=settings.DEBUG)


# def create_db_and_tables():  # noqa: ERA001
#     SQLModel.metadata.create_all(engine)  # noqa: ERA001
