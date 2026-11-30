import csv
import io
import json
from datetime import date, datetime, time, timedelta

import texts
from app.schedule import STUDIO_TZ, clock_label


def _csv_cell(value):
    if isinstance(value, str) and (
        value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@"))
    ):
        return "'" + value
    return value


def bookings_csv(rows) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter=";")
    writer.writerow(texts.CSV_HEADERS)
    for row in rows:
        values = (
            row["id"], row["visit_date"], clock_label(row["start_min"]), clock_label(row["end_min"]),
            row["master"], row["service"], row["name"], row["phone"], row["price"],
            texts.STATUS[row["status"]], row["consent_at"],
        )
        writer.writerow(_csv_cell(value) for value in values)
    return output.getvalue().encode("utf-8-sig")


def booking_webhook(row) -> str:
    midnight = datetime.combine(date.fromisoformat(row["visit_date"]), time.min, STUDIO_TZ)
    payload = {
        "event": "booking.snapshot",
        "source": "britva-i-stil-demo",
        "booking_id": row["id"],
        "demo_fixture": bool(row["is_demo"]),
        "status": row["status"],
        "starts_at": (midnight + timedelta(minutes=row["start_min"])).isoformat(),
        "ends_at": (midnight + timedelta(minutes=row["end_min"])).isoformat(),
        "master": {"id": row["master_id"], "name": row["master"]},
        "service": {"id": row["service_id"], "name": row["service"]},
        "price": {"amount": row["price"], "currency": "RUB"},
        "client": {"name": row["name"], "phone": row["phone"]},
        "consent_at": row["consent_at"],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)
