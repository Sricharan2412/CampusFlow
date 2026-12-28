from alembic import context

from campusflow.db import database_path, make_engine
from campusflow.models import Base

config = context.config
path = config.attributes.get("db_path") or database_path()
engine = make_engine(path)

try:
    if context.is_offline_mode():
        context.configure(url=engine.url, target_metadata=Base.metadata, literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
    else:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
            with context.begin_transaction():
                context.run_migrations()
finally:
    engine.dispose()
