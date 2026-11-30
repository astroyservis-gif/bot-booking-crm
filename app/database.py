from datetime import date, timedelta
from pathlib import Path

import aiosqlite

from app.schedule import SLOT_STEP, overlaps, studio_now, time_has_passed, utc_timestamp

SERVICES = (
    (1, "Стрижка бороды", 30, 800),
    (2, "Классическая стрижка", 45, 1400),
    (3, "Стрижка и борода", 60, 2000),
    (4, "Комплекс «Бритва и Стиль»", 90, 3000),
)
MASTERS = ((1, "Артём", 600, 1200), (2, "Максим", 600, 1200))

SCHEMA = """
    CREATE TABLE IF NOT EXISTS services (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        duration_min INTEGER NOT NULL CHECK (duration_min > 0),
        price INTEGER NOT NULL CHECK (price >= 0)
    );
    CREATE TABLE IF NOT EXISTS masters (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        opens_at INTEGER NOT NULL,
        closes_at INTEGER NOT NULL CHECK (closes_at > opens_at)
    );
    CREATE TABLE IF NOT EXISTS bookings (
        id INTEGER PRIMARY KEY,
        request_id TEXT UNIQUE,
        user_id INTEGER,
        managed_by INTEGER,
        service_id INTEGER REFERENCES services(id),
        master_id INTEGER NOT NULL REFERENCES masters(id),
        visit_date TEXT NOT NULL,
        start_min INTEGER NOT NULL,
        end_min INTEGER NOT NULL CHECK (end_min > start_min),
        name TEXT,
        phone TEXT,
        price INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL CHECK (status IN (
            'booked', 'confirmed', 'paid', 'cancelled', 'blocked'
        )),
        consent_at TEXT,
        is_demo INTEGER NOT NULL DEFAULT 0 CHECK (is_demo IN (0, 1)),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CHECK (user_id IS NULL OR (consent_at IS NOT NULL AND length(consent_at) > 0))
    );
    CREATE INDEX IF NOT EXISTS bookings_slots ON bookings(visit_date, master_id, start_min);
    CREATE INDEX IF NOT EXISTS bookings_user ON bookings(user_id, visit_date);
    CREATE TABLE IF NOT EXISTS agency_leads (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        username TEXT,
        niche TEXT NOT NULL,
        contact TEXT NOT NULL,
        consent_at TEXT NOT NULL CHECK (length(consent_at) > 0),
        notification_status TEXT NOT NULL DEFAULT 'pending',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
"""

BOOKING_VIEW = """
    SELECT b.*, m.name AS master, s.name AS service
    FROM bookings b
    JOIN masters m ON m.id = b.master_id
    LEFT JOIN services s ON s.id = b.service_id
"""

OWNER_SCOPE = "(b.is_demo = 1 OR b.user_id = ? OR b.managed_by = ?)"


class Database:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.connection: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = self.connection = await aiosqlite.connect(self.path, isolation_level=None)
        db.row_factory = aiosqlite.Row
        try:
            await db.execute("PRAGMA foreign_keys = ON")
            await db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA)
            async with db.execute("PRAGMA user_version") as cursor:
                version = (await cursor.fetchone())[0]
            if version == 0:
                await self._seed()
                await db.execute("PRAGMA user_version = 1")
            await db.commit()
        except BaseException:
            await self.close()
            raise

    async def _seed(self) -> None:
        db = self._db()
        await db.executemany("INSERT OR IGNORE INTO services VALUES (?, ?, ?, ?)", SERVICES)
        await db.executemany("INSERT OR IGNORE INTO masters VALUES (?, ?, ?, ?)", MASTERS)
        now = studio_now()
        today, tomorrow = now.date(), now.date() + timedelta(days=1)
        examples = (
            (today, 1, 2, 660, "Алексей Демо"),
            (today, 2, 1, 930, "Иван Демо"),
            (tomorrow, 1, 3, 720, "Дмитрий Демо"),
            (tomorrow, 2, 4, 1020, "Сергей Демо"),
        )
        await db.executemany(
            """INSERT INTO bookings(
                visit_date, master_id, service_id, start_min, end_min, name, phone,
                status, price, consent_at, is_demo
            )
            SELECT ?, ?, s.id, ?, ? + s.duration_min, ?, ?, 'booked', s.price, ?, 1
            FROM services s WHERE s.id = ?""",
            [
                (
                    (tomorrow if time_has_passed(day, start, now) else day).isoformat(),
                    master, start, start, name, f"+799900000{index:02}", utc_timestamp(), service,
                )
                for index, (day, master, service, start, name) in enumerate(examples, 1)
            ],
        )

    def _db(self) -> aiosqlite.Connection:
        if self.connection is None:
            raise RuntimeError("Database is not connected")
        return self.connection

    async def _rows(self, sql: str, params: tuple = ()) -> list[aiosqlite.Row]:
        async with self._db().execute(sql, params) as cursor:
            return list(await cursor.fetchall())

    async def _row(self, sql: str, params: tuple = ()) -> aiosqlite.Row | None:
        async with self._db().execute(sql, params) as cursor:
            return await cursor.fetchone()

    async def close(self) -> None:
        if self.connection is not None:
            await self.connection.close()
            self.connection = None

    async def services(self) -> list[aiosqlite.Row]:
        return await self._rows("SELECT * FROM services ORDER BY id")

    async def service(self, service_id: int) -> aiosqlite.Row | None:
        return await self._row("SELECT * FROM services WHERE id = ?", (service_id,))

    async def masters(self) -> list[aiosqlite.Row]:
        return await self._rows("SELECT * FROM masters ORDER BY id")

    async def master(self, master_id: int) -> aiosqlite.Row | None:
        return await self._row("SELECT * FROM masters WHERE id = ?", (master_id,))

    async def available_slots(
        self, day: date, duration: int, master_id: int = 0,
    ) -> dict[int, list[int]]:
        masters = await self.masters()
        bookings = await self._rows(
            """SELECT master_id, start_min, end_min FROM bookings
               WHERE visit_date = ? AND status != 'cancelled'""",
            (day.isoformat(),),
        )
        now = studio_now()
        slots: dict[int, list[int]] = {}
        for master in masters:
            if master_id and master["id"] != master_id:
                continue
            busy = [
                (row["start_min"], row["end_min"]) for row in bookings
                if row["master_id"] == master["id"]
            ]
            for start in range(master["opens_at"], master["closes_at"] - duration + 1, SLOT_STEP):
                if time_has_passed(day, start, now):
                    continue
                if not any(overlaps(start, start + duration, begin, end) for begin, end in busy):
                    slots.setdefault(start, []).append(master["id"])
        return dict(sorted(slots.items()))

    async def create_booking(
        self, request_id: str, user_id: int, service_id: int, master_id: int,
        day: date, start: int, name: str, phone: str, consent_at: str,
    ) -> aiosqlite.Row | None:
        # SQLite serializes this single write across connections. The interval check
        # and the insert therefore see the same state even with concurrent requests.
        if not time_has_passed(day, start, studio_now()):
            await self._db().execute(
                """INSERT INTO bookings(
                    request_id, user_id, service_id, master_id, visit_date,
                    start_min, end_min, name, phone, price, status, consent_at
                )
                SELECT :request, :user, s.id, m.id, :day, :start,
                       :start + s.duration_min, :name, :phone, s.price, 'booked', :consent
                FROM masters m CROSS JOIN services s
                WHERE s.id = :service AND (:master = 0 OR m.id = :master)
                  AND :start >= m.opens_at AND (:start - m.opens_at) % :step = 0
                  AND :start + s.duration_min <= m.closes_at
                  AND NOT EXISTS (
                      SELECT 1 FROM bookings b
                      WHERE b.visit_date = :day AND b.master_id = m.id AND b.status != 'cancelled'
                        AND b.start_min < :start + s.duration_min AND b.end_min > :start
                  )
                ORDER BY m.id LIMIT 1
                ON CONFLICT(request_id) DO NOTHING""",
                {
                    "request": request_id, "user": user_id, "service": service_id,
                    "master": master_id, "day": day.isoformat(), "start": start, "step": SLOT_STEP,
                    "name": name, "phone": phone, "consent": consent_at,
                },
            )
        return await self._row(
            BOOKING_VIEW + " WHERE b.request_id = ? AND b.user_id = ?", (request_id, user_id),
        )

    async def block_slot(self, owner_id: int, master_id: int, day: date, start: int) -> bool:
        if time_has_passed(day, start, studio_now()):
            return False
        async with self._db().execute(
            """INSERT INTO bookings(master_id, managed_by, visit_date, start_min, end_min, status)
            SELECT m.id, :owner, :day, :start, :start + :step, 'blocked'
            FROM masters m
            WHERE m.id = :master AND :start >= m.opens_at AND (:start - m.opens_at) % :step = 0
              AND :start + :step <= m.closes_at
              AND NOT EXISTS (
                  SELECT 1 FROM bookings b
                  WHERE b.visit_date = :day AND b.master_id = m.id AND b.status != 'cancelled'
                    AND b.start_min < :start + :step AND b.end_min > :start
              )""",
            {"owner": owner_id, "master": master_id, "day": day.isoformat(), "start": start, "step": SLOT_STEP},
        ) as cursor:
            return cursor.rowcount == 1

    async def client_bookings(self, user_id: int) -> list[aiosqlite.Row]:
        now = studio_now()
        return await self._rows(
            BOOKING_VIEW + """ WHERE b.user_id = ? AND b.status IN ('booked', 'confirmed')
              AND (b.visit_date > ? OR (b.visit_date = ? AND b.end_min > ?))
            ORDER BY b.visit_date, b.start_min, b.id""",
            (user_id, now.date().isoformat(), now.date().isoformat(), now.hour * 60 + now.minute),
        )

    async def client_booking(self, user_id: int, booking_id: int) -> aiosqlite.Row | None:
        return await self._row(BOOKING_VIEW + " WHERE b.user_id = ? AND b.id = ?", (user_id, booking_id))

    async def client_action(self, user_id: int, booking_id: int, action: str) -> bool:
        if action not in {"confirmed", "cancelled"}:
            raise ValueError("Unsupported client status")
        now = studio_now()
        async with self._db().execute(
            """UPDATE bookings SET status = ?
            WHERE id = ? AND user_id = ? AND status IN ('booked', 'confirmed')
              AND (visit_date > ? OR (visit_date = ? AND end_min > ?))""",
            (action, booking_id, user_id, now.date().isoformat(),
             now.date().isoformat(), now.hour * 60 + now.minute),
        ) as cursor:
            return cursor.rowcount == 1

    async def owner_bookings(self, owner_id: int, day: date) -> list[aiosqlite.Row]:
        return await self._rows(
            BOOKING_VIEW + f""" WHERE {OWNER_SCOPE} AND b.visit_date = ?
            ORDER BY b.start_min, b.master_id, b.id""",
            (owner_id, owner_id, day.isoformat()),
        )

    async def owner_booking(self, owner_id: int, booking_id: int) -> aiosqlite.Row | None:
        return await self._row(
            BOOKING_VIEW + f" WHERE {OWNER_SCOPE} AND b.id = ?", (owner_id, owner_id, booking_id),
        )

    async def owner_action(self, owner_id: int, booking_id: int, action: str) -> bool:
        if action not in {"paid", "cancelled"}:
            raise ValueError("Unsupported owner status")
        async with self._db().execute(
            f"""UPDATE bookings AS b SET status = ?
            WHERE b.id = ? AND {OWNER_SCOPE}
              AND (b.status IN ('booked', 'confirmed', 'paid')
                   OR (b.status = 'blocked' AND ? = 'cancelled'))""",
            (action, booking_id, owner_id, owner_id, action),
        ) as cursor:
            return cursor.rowcount == 1

    async def analytics(self, owner_id: int) -> dict:
        row = await self._row(
            f"""SELECT COUNT(*) AS total,
                   COUNT(CASE WHEN b.status IN ('booked', 'confirmed') THEN 1 END) AS active,
                   COUNT(CASE WHEN b.status = 'paid' THEN 1 END) AS paid,
                   COUNT(CASE WHEN b.status = 'cancelled' THEN 1 END) AS cancelled,
                   COALESCE(SUM(CASE WHEN b.status = 'paid' THEN b.price END), 0) AS revenue
            FROM bookings b WHERE {OWNER_SCOPE} AND b.service_id IS NOT NULL""",
            (owner_id, owner_id),
        )
        return dict(row)

    async def export_bookings(self, owner_id: int) -> list[aiosqlite.Row]:
        return await self._rows(
            BOOKING_VIEW + f""" WHERE {OWNER_SCOPE} AND b.service_id IS NOT NULL
            ORDER BY b.visit_date, b.start_min, b.id""",
            (owner_id, owner_id),
        )

    async def save_lead(
        self, user_id: int, username: str | None, niche: str, contact: str, consent_at: str,
    ) -> int:
        async with self._db().execute(
            """INSERT INTO agency_leads(user_id, username, niche, contact, consent_at)
            VALUES (?, ?, ?, ?, ?)""",
            (user_id, username, niche, contact, consent_at),
        ) as cursor:
            return cursor.lastrowid

    async def set_lead_notification(self, lead_id: int, status: str) -> None:
        await self._db().execute(
            "UPDATE agency_leads SET notification_status = ? WHERE id = ?", (status, lead_id),
        )
