from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

from config import DATABASE_URL


@contextmanager
def get_conn():
    """Yields a psycopg connection with dict-row results, auto-commits on
    success and rolls back on any exception raised inside the `with` block."""
    conn = psycopg.connect(DATABASE_URL, row_factory=dict_row)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
