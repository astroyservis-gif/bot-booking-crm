from pathlib import Path
from typing import Literal

import aiosqlite


LeadType = Literal["client", "dev_demo"]
LEAD_FIELDS = (
    "id", "user_id", "username", "lead_type", "details", "contact", "consent_at", "created_at"
)
CREATE_LEADS = """
    CREATE TABLE IF NOT EXISTS leads (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users(user_id),
        username TEXT,
        lead_type TEXT NOT NULL CHECK(lead_type IN ('client', 'dev_demo')),
        details TEXT NOT NULL,
        contact TEXT NOT NULL,
        consent_at TEXT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )
"""


class Database:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.connection: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = await aiosqlite.connect(self.path, isolation_level=None)
        db = self.connection
        db.row_factory = aiosqlite.Row
        await db.execute("PRAGMA foreign_keys = ON")
        await db.execute("PRAGMA journal_mode = WAL")
        await db.execute("BEGIN IMMEDIATE")
        try:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            async with db.execute("PRAGMA table_info(leads)") as cursor:
                columns = {row["name"] for row in await cursor.fetchall()}
            if "phone" in columns:
                await db.execute("ALTER TABLE leads RENAME TO legacy_leads")
            await db.execute(CREATE_LEADS)
            if "phone" in columns:
                await db.execute("""
                    INSERT INTO leads (id, user_id, lead_type, details, contact, created_at)
                    SELECT id, user_id, 'client', '', phone, created_at FROM legacy_leads
                """)
                await db.execute("""
                    INSERT INTO sqlite_sequence (name, seq)
                    SELECT 'leads', seq FROM sqlite_sequence
                    WHERE name = 'legacy_leads'
                      AND NOT EXISTS (SELECT 1 FROM sqlite_sequence WHERE name = 'leads')
                """)
                await db.execute("""
                    UPDATE sqlite_sequence
                    SET seq = MAX(seq, COALESCE(
                        (SELECT seq FROM sqlite_sequence WHERE name = 'legacy_leads'), 0
                    ))
                    WHERE name = 'leads'
                """)
                await db.execute("DROP TABLE legacy_leads")
            await db.execute("CREATE INDEX IF NOT EXISTS leads_created_at ON leads(created_at)")
            await db.execute("CREATE INDEX IF NOT EXISTS users_created_at ON users(created_at)")
            await db.commit()
        except BaseException:
            await db.rollback()
            raise

    def _db(self) -> aiosqlite.Connection:
        if self.connection is None:
            raise RuntimeError("Database is not connected")
        return self.connection

    async def save_user(self, user_id: int, full_name: str) -> None:
        await self._db().execute(
            "INSERT INTO users(user_id, full_name) VALUES (?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET full_name=excluded.full_name",
            (user_id, full_name),
        )

    async def save_lead(
        self, user_id: int, username: str | None, lead_type: LeadType,
        details: str, contact: str, consent_at: str,
    ) -> int:
        if not consent_at:
            raise ValueError("New leads require consent_at")
        async with self._db().execute(
            "INSERT INTO leads(user_id, username, lead_type, details, contact, consent_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, username, lead_type, details, contact, consent_at),
        ) as cursor:
            lead_id = cursor.lastrowid
        assert lead_id is not None
        return lead_id

    async def get_stats(self) -> dict[str, int]:
        async with self._db().execute("""
            SELECT
                (SELECT COUNT(*) FROM users) AS users,
                (SELECT COUNT(*) FROM users
                 WHERE created_at >= datetime('now', '-24 hours')) AS users_24h,
                (SELECT COUNT(*) FROM leads) AS leads,
                (SELECT COUNT(*) FROM leads
                 WHERE created_at >= datetime('now', '-24 hours')) AS leads_24h
        """) as cursor:
            row = await cursor.fetchone()
        return dict(row)

    async def get_recent_leads(self, limit: int = 10) -> list[aiosqlite.Row]:
        if limit < 0:
            raise ValueError("limit must be non-negative")
        async with self._db().execute(
            "SELECT * FROM leads ORDER BY created_at DESC, id DESC LIMIT ?", (limit,)
        ) as cursor:
            return list(await cursor.fetchall())

    async def get_all_leads(self) -> list[aiosqlite.Row]:
        async with self._db().execute(
            "SELECT * FROM leads ORDER BY created_at DESC, id DESC"
        ) as cursor:
            return list(await cursor.fetchall())

    async def get_all_user_ids(self) -> list[int]:
        async with self._db().execute("SELECT user_id FROM users ORDER BY user_id") as cursor:
            return [row["user_id"] for row in await cursor.fetchall()]

    async def close(self) -> None:
        if self.connection is not None:
            await self.connection.close()
            self.connection = None
