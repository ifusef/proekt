import os
os.environ["PGCLIENTENCODING"] = "WIN1251"

import psycopg2
from psycopg2.extras import RealDictCursor


DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "dbname": "fitness_club_db",
    "user": "postgres",
    "password": "1234",
    "client_encoding": "WIN1251",
}


def get_connection():
    return psycopg2.connect(**DB_CONFIG)


def get_tables():
    sql = """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'public'
          AND table_type = 'BASE TABLE'
        ORDER BY table_name;
    """
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql)
            return [row["table_name"] for row in cur.fetchall()]


if __name__ == "__main__":
    tables = get_tables()
    print("РўР°Р±Р»РёС†С‹:", tables)


def get_schedule():
    sql = """
        SELECT slot_id, workout_type, trainer_name, hall_name, start_time, booked_count, free_spots
        FROM v_schedule_availability
        WHERE status = 'scheduled' AND free_spots > 0
        ORDER BY start_time;
    """
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql)
            return cur.fetchall()


def book_slot(telegram_id: int, slot_id: int) -> str:
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT user_id, is_banned, ban_reason FROM users WHERE telegram_id = %s;",
                (telegram_id,),
            )
            user = cur.fetchone()
            if not user:
                return "РџРѕР»СЊР·РѕРІР°С‚РµР»СЊ РЅРµ РЅР°Р№РґРµРЅ"
            if user["is_banned"]:
                return f"Р”РѕСЃС‚СѓРї Р·Р°Р±Р»РѕРєРёСЂРѕРІР°РЅ: {user['ban_reason'] or 'Р±РµР· СѓРєР°Р·Р°РЅРёСЏ РїСЂРёС‡РёРЅС‹'}"

            cur.execute(
                """
                SELECT membership_id, remaining_visits
                FROM memberships
                WHERE user_id = %s AND status = 'active' AND valid_until >= CURRENT_DATE AND remaining_visits > 0
                ORDER BY valid_until ASC
                LIMIT 1
                FOR UPDATE;
                """,
                (user["user_id"],),
            )
            membership = cur.fetchone()
            if not membership:
                return "РќРµС‚ Р°РєС‚РёРІРЅРѕРіРѕ Р°Р±РѕРЅРµРјРµРЅС‚Р° СЃ РґРѕСЃС‚СѓРїРЅС‹РјРё РїРѕСЃРµС‰РµРЅРёСЏРјРё"

            cur.execute(
                "SELECT free_spots, status FROM v_schedule_availability WHERE slot_id = %s;",
                (slot_id,),
            )
            slot = cur.fetchone()
            if not slot or slot["status"] != "scheduled":
                return "РўСЂРµРЅРёСЂРѕРІРєР° РЅРµРґРѕСЃС‚СѓРїРЅР°"
            if slot["free_spots"] <= 0:
                return "РЎРІРѕР±РѕРґРЅС‹С… РјРµСЃС‚ РЅРµС‚"

            cur.execute(
                """
                INSERT INTO bookings (slot_id, user_id, membership_id, status)
                VALUES (%s, %s, %s, 'booked');
                """,
                (slot_id, user["user_id"], membership["membership_id"]),
            )

            new_visits = membership["remaining_visits"] - 1
            new_status = "exhausted" if new_visits == 0 else "active"
            cur.execute(
                """
                UPDATE memberships
                SET remaining_visits = %s, status = %s
                WHERE membership_id = %s;
                """,
                (new_visits, new_status, membership["membership_id"]),
            )

            conn.commit()
            return "Р—Р°РїРёСЃСЊ РїРѕРґС‚РІРµСЂР¶РґРµРЅР°, РїРѕСЃРµС‰РµРЅРёРµ СЃРїРёСЃР°РЅРѕ"


if __name__ == "__main__":
    print("РўР°Р±Р»РёС†С‹:", get_tables())
    print("Р Р°СЃРїРёСЃР°РЅРёРµ:", get_schedule())
    print("РўРµСЃС‚ Р·Р°РїРёСЃРё:", book_slot(100001, 1))
    print("РўРµСЃС‚ Р±Р°РЅР°:", book_slot(100003, 1))


def ensure_user(telegram_id: int, full_name: str) -> None:
    sql = """
        INSERT INTO users (telegram_id, full_name, role, is_banned)
        VALUES (%s, %s, 'member', FALSE)
        ON CONFLICT (telegram_id) DO UPDATE
        SET full_name = EXCLUDED.full_name;
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (telegram_id, full_name or "РџРѕР»СЊР·РѕРІР°С‚РµР»СЊ"))
            conn.commit()


def get_user_role(telegram_id: int) -> str | None:
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT role, is_banned FROM users WHERE telegram_id = %s;",
                (telegram_id,),
            )
            row = cur.fetchone()
            if not row:
                return None
            return row["role"]


def get_schedule_by_type(workout_type: str | None = None):
    sql = """
        SELECT slot_id, workout_type, trainer_name, hall_name, start_time, booked_count, free_spots
        FROM v_schedule_availability
        WHERE status = 'scheduled'
          AND free_spots > 0
          AND (%s IS NULL OR LOWER(workout_type) = LOWER(%s))
        ORDER BY start_time;
    """
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, (workout_type, workout_type))
            return cur.fetchall()


def create_slot(type_name: str, trainer_name: str, hall_name: str, start_time_str: str, max_participants: int) -> str:
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT type_id FROM workout_types WHERE LOWER(name) = LOWER(%s);", (type_name,))
            w_type = cur.fetchone()
            if not w_type:
                return f"РќР°РїСЂР°РІР»РµРЅРёРµ '{type_name}' РЅРµ РЅР°Р№РґРµРЅРѕ"

            cur.execute("SELECT trainer_id FROM trainers WHERE LOWER(full_name) = LOWER(%s);", (trainer_name,))
            trainer = cur.fetchone()
            if not trainer:
                return f"РўСЂРµРЅРµСЂ '{trainer_name}' РЅРµ РЅР°Р№РґРµРЅ"

            cur.execute(
                """
                INSERT INTO schedule_slots (type_id, trainer_id, hall_name, start_time, max_participants, status)
                VALUES (%s, %s, %s, %s, %s, 'scheduled')
                RETURNING slot_id;
                """,
                (w_type["type_id"], trainer["trainer_id"], hall_name, start_time_str, max_participants),
            )
            slot = cur.fetchone()
            conn.commit()
            return f"РЎРѕР·РґР°РЅ СЃР»РѕС‚ ID {slot['slot_id']}"


def update_slot_capacity(slot_id: int, max_participants: int) -> str:
    if max_participants <= 0:
        return "Р›РёРјРёС‚ РјРµСЃС‚ РґРѕР»Р¶РµРЅ Р±С‹С‚СЊ Р±РѕР»СЊС€Рµ 0"
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                UPDATE schedule_slots
                SET max_participants = %s
                WHERE slot_id = %s
                RETURNING slot_id, max_participants;
                """,
                (max_participants, slot_id),
            )
            row = cur.fetchone()
            if not row:
                return f"РЎР»РѕС‚ ID {slot_id} РЅРµ РЅР°Р№РґРµРЅ"
            conn.commit()
            return f"Р”Р»СЏ СЃР»РѕС‚Р° ID {row['slot_id']} СѓСЃС‚Р°РЅРѕРІР»РµРЅ Р»РёРјРёС‚ РјРµСЃС‚: {row['max_participants']}"


def grant_membership(telegram_id: int, tariff_name: str) -> str:
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT user_id FROM users WHERE telegram_id = %s;", (telegram_id,))
            user = cur.fetchone()
            if not user:
                return f"РџРѕР»СЊР·РѕРІР°С‚РµР»СЊ СЃ telegram_id {telegram_id} РЅРµ РЅР°Р№РґРµРЅ"

            cur.execute(
                "SELECT tariff_id, visits_count, duration_days FROM tariff_plans WHERE LOWER(name) = LOWER(%s);",
                (tariff_name,),
            )
            tariff = cur.fetchone()
            if not tariff:
                return f"РўР°СЂРёС„ '{tariff_name}' РЅРµ РЅР°Р№РґРµРЅ"

            cur.execute(
                """
                INSERT INTO memberships (user_id, tariff_id, remaining_visits, valid_until, status)
                VALUES (%s, %s, %s, CURRENT_DATE + %s, 'active')
                RETURNING membership_id, remaining_visits, valid_until;
                """,
                (user["user_id"], tariff["tariff_id"], tariff["visits_count"], tariff["duration_days"]),
            )
            m = cur.fetchone()
            conn.commit()
            return (
                f"Р’С‹РґР°РЅ Р°Р±РѕРЅРµРјРµРЅС‚ #{m['membership_id']}: "
                f"{m['remaining_visits']} Р·Р°РЅСЏС‚РёР№ РґРѕ {m['valid_until']}"
            )


def set_user_ban(telegram_id: int, banned: bool, reason: str | None = None) -> str:
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            if banned:
                cur.execute(
                    """
                    UPDATE users
                    SET is_banned = TRUE,
                        ban_reason = %s,
                        banned_at = CURRENT_TIMESTAMP
                    WHERE telegram_id = %s
                    RETURNING telegram_id, full_name;
                    """,
                    (reason or "РќР°СЂСѓС€РµРЅРёРµ РїСЂР°РІРёР» РєР»СѓР±Р°", telegram_id),
                )
            else:
                cur.execute(
                    """
                    UPDATE users
                    SET is_banned = FALSE,
                        ban_reason = NULL,
                        banned_at = NULL
                    WHERE telegram_id = %s
                    RETURNING telegram_id, full_name;
                    """,
                    (telegram_id,),
                )
            row = cur.fetchone()
            if not row:
                return f"РџРѕР»СЊР·РѕРІР°С‚РµР»СЊ СЃ telegram_id {telegram_id} РЅРµ РЅР°Р№РґРµРЅ"
            conn.commit()
            return (
                f"РџРѕР»СЊР·РѕРІР°С‚РµР»СЊ {row['full_name']} ({row['telegram_id']}) Р·Р°Р±Р»РѕРєРёСЂРѕРІР°РЅ"
                if banned
                else f"Р‘Р»РѕРєРёСЂРѕРІРєР° СЃРЅСЏС‚Р° СЃ {row['full_name']} ({row['telegram_id']})"
            )


