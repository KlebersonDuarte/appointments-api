from time import sleep

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError

from app import models
from app.config import Settings
from app.database import make_engine

TABLE_CREATION_LOCK = 4_200_001


def create_tables(engine: Engine) -> None:
    with engine.begin() as connection:
        if engine.dialect.name == "postgresql":
            connection.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": TABLE_CREATION_LOCK})
        models.Base.metadata.create_all(connection)


def main() -> None:
    engine = make_engine(Settings.from_env().database_url)
    while True:
        try:
            create_tables(engine)
            break
        except OperationalError as exc:
            print(f"Waiting for the database: {exc.orig}", flush=True)
            sleep(2)
    print("The tables are ready", flush=True)


if __name__ == "__main__":
    main()
