# init_db.py
import sqlite3

connection = sqlite3.connect("users.db")
cursor = connection.cursor()

# users (wie vorher)
cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

# projects -> now "exploits" style with many fields
cursor.execute("""
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    user_id TEXT,                 -- optional: Spieler-ID
    username TEXT,                -- optional: Spielername
    place_id TEXT,                -- Server/Place identifier
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    active_utc TEXT,              -- Wann aktiv (UTC)
    duration_minutes INTEGER,
    suspicious_behavior TEXT,     -- kurze Beschreibung
    affected_systems TEXT,        -- CSV oder JSON-like string
    actions_taken TEXT,           -- Maßnahmen (Text)
    reporter TEXT,                -- Reporter/Admin
    notes TEXT,                   -- Weitere Notizen
    evidence_zip TEXT,            -- Pfad zur ZIP mit Beweisen
    evidence_hash TEXT            -- SHA256-Hash der ZIP
)
""")

connection.commit()
connection.close()
print("✅ users.db with users + projects (exploits) created.")
