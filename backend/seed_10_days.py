"""Seed 10 days of realistic parking sessions and transactions into MySQL."""

from __future__ import annotations

import random
from datetime import datetime, timedelta

from database import TARIFF_VND_PER_HOUR, db_session, execute_sql, init_db, query_all

PLATES_OTO = ["60D4-11418", "51H-988.21", "61A-234.56", "51F-778.90", "60A-551.12", "51K-309.44"]
PLATES_TAI = ["61C-452.10", "51D-612.88", "60C-884.05", "50H-192.33"]


def seed_10_days() -> tuple[int, int]:
    init_db()
    random.seed(2026)
    now = datetime.now()
    added_sessions = 0
    total_added_rev = 0

    with db_session() as conn:
        # Ensure sample cards & members exist
        cards = [
            ("MEM-60D4-001", "member", "Thẻ SV Nguyễn Văn An"),
            ("MEM-51H9-002", "member", "Thẻ GV Trần Minh Khôi"),
            ("GUEST-001", "guest", "Thẻ Vãng Lai 01"),
            ("GUEST-002", "guest", "Thẻ Vãng Lai 02"),
        ]
        for uid, ctype, label in cards:
            execute_sql(
                conn,
                "INSERT IGNORE INTO cards (rfid_uid, card_type, label, is_locked, in_use) VALUES (%s, %s, %s, 0, 0)",
                (uid, ctype, label),
            )

        execute_sql(
            conn,
            """
            INSERT IGNORE INTO members (student_id, full_name, role, rfid_uid, registered_plate, vehicle_type, balance)
            VALUES
              ('24050094', 'Nguyễn Văn An', 'student', 'MEM-60D4-001', '60D4-11418', 'oto', 500000),
              ('24050127', 'Trần Minh Khôi', 'lecturer', 'MEM-51H9-002', '51H-988.21', 'oto', 500000)
            """,
        )

        # Clear old demo completed sessions if re-seeding? No, keep or avoid duplicate by checking count
        existing = query_all(conn, "SELECT DISTINCT DATE(time_out) AS d FROM parking_sessions WHERE status='completed'")
        existing_days = {str(r["d"]) for r in existing if r.get("d")}

        for days_ago in range(9, -1, -1):
            day_dt = (now - timedelta(days=days_ago)).replace(hour=7, minute=0, second=0, microsecond=0)
            day_str = day_dt.strftime("%Y-%m-%d")
            if day_str in existing_days and days_ago > 0:
                continue

            turns = random.randint(4, 8)
            for idx in range(turns):
                hour_in = random.randint(6, 17 if days_ago > 0 else max(6, now.hour - 2))
                min_in = random.randint(0, 55)
                t_in = day_dt.replace(hour=hour_in, minute=min_in)
                hours = random.randint(1, 5)
                t_out = t_in + timedelta(hours=hours, minutes=random.randint(5, 45))
                if t_out > now:
                    t_out = now - timedelta(minutes=5)

                is_member = random.random() < 0.55
                if is_member:
                    uid, stu_id = random.choice([("MEM-60D4-001", "24050094"), ("MEM-51H9-002", "24050127")])
                    ctype = "member"
                    pay_method = "wallet"
                    tx_type = "parking_fee_wallet"
                else:
                    uid, stu_id = random.choice([("GUEST-001", None), ("GUEST-002", None)]), None
                    uid = uid[0]
                    ctype = "guest"
                    pay_method = "cash"
                    tx_type = "parking_fee_cash"

                vtype = "xe_tai" if random.random() < 0.28 else "oto"
                plate = random.choice(PLATES_TAI if vtype == "xe_tai" else PLATES_OTO)
                fee = hours * TARIFF_VND_PER_HOUR[vtype]
                slot_id = (idx % 4) + 1

                execute_sql(
                    conn,
                    """
                    INSERT INTO parking_sessions
                      (rfid_uid, slot_id, card_type, vehicle_type, plate_in, plate_out, time_in, time_out, fee, payment_method, status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'completed')
                    """,
                    (
                        uid,
                        slot_id,
                        ctype,
                        vtype,
                        plate,
                        plate,
                        t_in.strftime("%Y-%m-%d %H:%M:%S"),
                        t_out.strftime("%Y-%m-%d %H:%M:%S"),
                        fee,
                        pay_method,
                    ),
                )

                tx_amount = -fee if pay_method == "wallet" else fee
                desc = f"{'Trừ ví' if pay_method == 'wallet' else 'Thu tiền mặt'} {plate} ({hours} giờ)"
                execute_sql(
                    conn,
                    """
                    INSERT INTO transactions (student_id, rfid_uid, tx_type, amount, description, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (stu_id, uid, tx_type, tx_amount, desc, t_out.strftime("%Y-%m-%d %H:%M:%S")),
                )

                added_sessions += 1
                total_added_rev += fee

    return added_sessions, total_added_rev


if __name__ == "__main__":
    cnt, rev = seed_10_days()
    print(f"Seeded {cnt} sessions, total revenue added: {rev:,} VND")
