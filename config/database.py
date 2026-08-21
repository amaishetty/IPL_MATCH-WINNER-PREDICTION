import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'database', 'ipl_database.db')

def get_connection():
    """Return a live SQLite connection, or None on failure."""
    try:
        conn = sqlite3.connect(DB_PATH)
        # Ensure rows are returned as dictionaries
        conn.row_factory = sqlite3.Row
        return conn
    except sqlite3.Error as e:
        print(f"[DB] Connection error: {e}")
        return None

def fetch_all(query: str, params: tuple = ()):
    """Execute a SELECT and return all rows as a list of dicts."""
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor()
        cursor.execute(query, params)
        rows = cursor.fetchall()
        # Convert sqlite3.Row objects to standard dictionaries
        return [dict(row) for row in rows]
    except sqlite3.Error as e:
        print(f"[DB] Query error: {e}")
        return []
    finally:
        if conn:
            conn.close()
