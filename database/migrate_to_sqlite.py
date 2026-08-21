import sqlite3
import re
import os

DB_DIR = os.path.dirname(os.path.abspath(__file__))
SQL_DUMP = os.path.join(DB_DIR, "ipl_database.sql")
DB_FILE = os.path.join(DB_DIR, "ipl_database.db")

def migrate():
    print(f"Reading {SQL_DUMP}...")
    with open(SQL_DUMP, 'r', encoding='utf-8') as f:
        sql = f.read()

    print("Converting MySQL syntax to SQLite...")
    
    # Remove unsupported database creation/use statements
    sql = re.sub(r'CREATE DATABASE IF NOT EXISTS.*?;', '', sql, flags=re.IGNORECASE)
    sql = re.sub(r'USE .*?;', '', sql, flags=re.IGNORECASE)
    
    # Convert INT AUTO_INCREMENT PRIMARY KEY to INTEGER PRIMARY KEY AUTOINCREMENT
    sql = re.sub(r'INT\s+AUTO_INCREMENT\s+PRIMARY\s+KEY', 'INTEGER PRIMARY KEY AUTOINCREMENT', sql, flags=re.IGNORECASE)
    
    # SQLite ignores ENUM, but we can replace it with VARCHAR(50) for safety
    sql = re.sub(r"ENUM\([^)]+\)", 'VARCHAR(50)', sql, flags=re.IGNORECASE)

    # Remove ENGINE=InnoDB if present
    sql = re.sub(r'ENGINE=InnoDB.*?;', ';', sql, flags=re.IGNORECASE)
    
    # SQLite doesn't support multiple table updates well if there are issues with comments,
    # let's just execute the script block directly since sqlite3 handles standard inserts/creates.
    
    print(f"Creating SQLite database at {DB_FILE}...")
    if os.path.exists(DB_FILE):
        os.remove(DB_FILE)
        
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    try:
        cursor.executescript(sql)
        conn.commit()
        print("Migration successful! SQLite database created.")
    except Exception as e:
        print(f"Error executing script: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    migrate()
