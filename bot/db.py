"""
SQLite storage for the Telegram bot.
Stores: telegram_users (profile link) + digest_history (past digests).
Profiles themselves live in Redis (via FastAPI); here we just link tg_id → user_id.
"""
import json
import aiosqlite
from datetime import datetime, timezone

DB_PATH = "/data/bot.db"


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript("""
            CREATE TABLE IF NOT EXISTS tg_users (
                tg_id       INTEGER PRIMARY KEY,
                user_id     TEXT NOT NULL,
                name        TEXT DEFAULT '',
                created_at  TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS digest_history (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                tg_id       INTEGER NOT NULL,
                basket      TEXT NOT NULL,
                payload     TEXT NOT NULL,
                created_at  TEXT NOT NULL,
                FOREIGN KEY (tg_id) REFERENCES tg_users(tg_id)
            );
        """)
        await db.commit()


# ── User ─────────────────────────────────────────────────────────────────────

async def save_tg_user(tg_id: int, user_id: str, name: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO tg_users (tg_id, user_id, name, created_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(tg_id) DO UPDATE SET user_id=excluded.user_id, name=excluded.name""",
            (tg_id, user_id, name, datetime.now(timezone.utc).isoformat()),
        )
        await db.commit()


async def get_tg_user(tg_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM tg_users WHERE tg_id = ?", (tg_id,)
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


# ── Digest history ────────────────────────────────────────────────────────────

async def save_digest(tg_id: int, basket: str, payload: dict) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO digest_history (tg_id, basket, payload, created_at) VALUES (?, ?, ?, ?)",
            (tg_id, basket, json.dumps(payload, ensure_ascii=False), datetime.now(timezone.utc).isoformat()),
        )
        await db.commit()


async def get_history(tg_id: int, limit: int = 7) -> list[dict]:
    """Return last N digest entries for this user, newest first."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT id, basket, payload, created_at FROM digest_history "
            "WHERE tg_id = ? ORDER BY id DESC LIMIT ?",
            (tg_id, limit),
        ) as cur:
            rows = await cur.fetchall()
    result = []
    for row in rows:
        d = dict(row)
        d["payload"] = json.loads(d["payload"])
        result.append(d)
    return result
