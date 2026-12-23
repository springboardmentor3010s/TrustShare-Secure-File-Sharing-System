
from auth import engine
from sqlalchemy import text

with engine.connect() as conn:
    result = conn.execute(
        text("SELECT * FROM file_shares")
    )

    rows = result.mappings().all()

    for row in rows:
        print(dict(row))

    if not rows:
        print("No sharing records found.")
