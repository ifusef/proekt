import psycopg2
from psycopg2.extras import RealDictCursor


DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "dbname": "fitness_club_db",
    "user": "postgres",
    "password": "123",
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


def ensure_user(telegram_id: int, full_name: str) -> None:
    sql = """
        INSERT INTO users (telegram_id, full_name, role, is_banned)
        VALUES (%s, %s, 'member', FALSE)
        ON CONFLICT (telegram_id) DO UPDATE
        SET full_name = EXCLUDED.full_name;
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (telegram_id, full_name or "Пользователь"))
            conn.commit()


def is_admin(telegram_id: int) -> bool:
    sql = "SELECT role FROM users WHERE telegram_id = %s;"
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, (telegram_id,))
            row = cur.fetchone()
            return bool(row and row["role"] == "admin")


def book_slot(telegram_id: int, slot_id: int) -> str:
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT user_id, is_banned, ban_reason FROM users WHERE telegram_id = %s;",
                (telegram_id,),
            )
            user = cur.fetchone()
            if not user:
                return "Пользователь не найден."
            if user["is_banned"]:
                return f"Доступ заблокирован: {user['ban_reason'] or 'без указания причины'}."

            cur.execute(
                "SELECT free_spots, status FROM v_schedule_availability WHERE slot_id = %s;",
                (slot_id,),
            )
            slot = cur.fetchone()
            if not slot or slot["status"] != "scheduled":
                return "Тренировка недоступна."
            if slot["free_spots"] <= 0:
                return "Свободных мест нет."

            cur.execute(
                """
                SELECT booking_id, status
                FROM bookings
                WHERE slot_id = %s AND user_id = %s;
                """,
                (slot_id, user["user_id"]),
            )
            existing = cur.fetchone()
            if existing and existing["status"] in ("booked", "attended"):
                return "Вы уже записаны на эту тренировку."

            cur.execute(
                """
                SELECT membership_id, remaining_visits
                FROM memberships
                WHERE user_id = %s
                  AND status = 'active'
                  AND valid_until >= CURRENT_DATE
                  AND remaining_visits > 0
                ORDER BY valid_until ASC
                LIMIT 1
                FOR UPDATE;
                """,
                (user["user_id"],),
            )
            membership = cur.fetchone()
            if not membership:
                return "Нет активного абонемента с доступными посещениями."

            if existing and existing["status"] == "cancelled":
                cur.execute(
                    """
                    UPDATE bookings
                    SET membership_id = %s,
                        status = 'booked',
                        updated_at = CURRENT_TIMESTAMP
                    WHERE booking_id = %s;
                    """,
                    (membership["membership_id"], existing["booking_id"]),
                )
            else:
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
                SET remaining_visits = %s,
                    status = %s
                WHERE membership_id = %s;
                """,
                (new_visits, new_status, membership["membership_id"]),
            )

            conn.commit()
            return f"Запись подтверждена! Остаток посещений по абонементу: {new_visits}."


def cancel_booking(telegram_id: int, slot_id: int) -> str:
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT user_id FROM users WHERE telegram_id = %s;", (telegram_id,))
            user = cur.fetchone()
            if not user:
                return "Пользователь не найден."

            cur.execute(
                """
                SELECT b.booking_id, b.status, b.membership_id, s.start_time
                FROM bookings b
                JOIN schedule_slots s ON s.slot_id = b.slot_id
                WHERE b.slot_id = %s AND b.user_id = %s
                FOR UPDATE OF b;
                """,
                (slot_id, user["user_id"]),
            )
            booking = cur.fetchone()
            if not booking:
                return "Запись на эту тренировку не найдена."
            if booking["status"] == "cancelled":
                return "Запись уже отменена."
            if booking["status"] == "attended":
                return "Нельзя отменить уже посещённую тренировку."

            cur.execute(
                """
                UPDATE bookings
                SET status = 'cancelled',
                    updated_at = CURRENT_TIMESTAMP
                WHERE booking_id = %s;
                """,
                (booking["booking_id"],),
            )

            if booking["membership_id"]:
                cur.execute(
                    """
                    SELECT membership_id, remaining_visits, valid_until, status
                    FROM memberships
                    WHERE membership_id = %s
                    FOR UPDATE;
                    """,
                    (booking["membership_id"],),
                )
                m = cur.fetchone()
                if m and m["valid_until"] >= CURRENT_DATE and m["status"] != "blocked":
                    new_visits = m["remaining_visits"] + 1
                    new_status = "active"
                    cur.execute(
                        """
                        UPDATE memberships
                        SET remaining_visits = %s,
                            status = %s
                        WHERE membership_id = %s;
                        """,
                        (new_visits, new_status, m["membership_id"]),
                    )

            conn.commit()
            return "Запись отменена, место освобождено и занятие возвращено."


def mark_attended(booking_id: int) -> str:
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT booking_id, status
                FROM bookings
                WHERE booking_id = %s
                FOR UPDATE;
                """,
                (booking_id,),
            )
            booking = cur.fetchone()
            if not booking:
                return f"Запись с ID {booking_id} не найдена."
            if booking["status"] == "cancelled":
                return "Нельзя отметить явку: запись отменена."
            if booking["status"] == "attended":
                return "Явка по этой записи уже отмечена."

            cur.execute(
                """
                UPDATE bookings
                SET status = 'attended',
                    updated_at = CURRENT_TIMESTAMP
                WHERE booking_id = %s;
                """,
                (booking_id,),
            )
            conn.commit()
            return f"Явка по записи #{booking_id} отмечена."


def grant_membership(telegram_id: int, tariff_name: str) -> str:
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT user_id FROM users WHERE telegram_id = %s;",
                (telegram_id,),
            )
            user = cur.fetchone()
            if not user:
                return f"Пользователь с Telegram ID {telegram_id} не найден в базе."

            cur.execute(
                """
                SELECT tariff_id, name, visits_count, duration_days
                FROM tariff_plans
                WHERE LOWER(name) = LOWER(%s)
                LIMIT 1;
                """,
                (tariff_name,),
            )
            tariff = cur.fetchone()
            if not tariff:
                return f"Тариф «{tariff_name}» не найден."

            cur.execute(
                """
                INSERT INTO memberships (user_id, tariff_id, remaining_visits, valid_until, status)
                VALUES (%s, %s, %s, CURRENT_DATE + %s, 'active')
                RETURNING membership_id, valid_until;
                """,
                (
                    user["user_id"],
                    tariff["tariff_id"],
                    tariff["visits_count"],
                    tariff["duration_days"],
                ),
            )
            created = cur.fetchone()
            conn.commit()
            return (
                f"Выдан тариф «{tariff['name']}» (ID абонемента: {created['membership_id']}, "
                f"посещений: {tariff['visits_count']}, до: {created['valid_until']})."
            )

def get_tariff_plans():
    sql = """
        SELECT tariff_id, name, visits_count, duration_days, price
        FROM tariff_plans
        ORDER BY tariff_id;
    """
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql)
            return cur.fetchall()


def buy_membership(telegram_id: int, tariff_id: int) -> str:
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT user_id, is_banned, ban_reason FROM users WHERE telegram_id = %s;",
                (telegram_id,),
            )
            user = cur.fetchone()
            if not user:
                return "Пользователь не найден."
            if user["is_banned"]:
                return f"Доступ заблокирован: {user['ban_reason'] or 'без указания причины'}."

            cur.execute(
                """
                SELECT tariff_id, name, visits_count, duration_days, price
                FROM tariff_plans
                WHERE tariff_id = %s;
                """,
                (tariff_id,),
            )
            tariff = cur.fetchone()
            if not tariff:
                return "Тариф не найден."

            cur.execute(
                """
                INSERT INTO memberships (user_id, tariff_id, remaining_visits, valid_until, status)
                VALUES (%s, %s, %s, CURRENT_DATE + %s, 'active')
                RETURNING membership_id, valid_until;
                """,
                (
                    user["user_id"],
                    tariff["tariff_id"],
                    tariff["visits_count"],
                    tariff["duration_days"],
                ),
            )
            created = cur.fetchone()
            conn.commit()
            return (
                f"✅ Абонемент «{tariff['name']}» оформлен!\n"
                f"Занятий: {tariff['visits_count']} | Действует до: {created['valid_until'].strftime('%d.%m.%Y')}"
            )

def ban_user(telegram_id: int, reason: str | None = None) -> str:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE users
                SET is_banned = TRUE,
                    ban_reason = %s,
                    banned_at = NOW()
                WHERE telegram_id = %s;
                """,
                (reason, telegram_id),
            )
            if cur.rowcount == 0:
                return f"Пользователь с Telegram ID {telegram_id} не найден."
            conn.commit()
            return f"Пользователь {telegram_id} заблокирован."


def unban_user(telegram_id: int) -> str:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE users
                SET is_banned = FALSE,
                    ban_reason = NULL,
                    banned_at = NULL
                WHERE telegram_id = %s;
                """,
                (telegram_id,),
            )
            if cur.rowcount == 0:
                return f"Пользователь с Telegram ID {telegram_id} не найден."
            conn.commit()
            return f"Блокировка с пользователя {telegram_id} снята."


def add_review(
    telegram_id: int,
    booking_id: int,
    rating: int,
    comment: str | None = None,
) -> str:
    if rating < 1 or rating > 5:
        return "Оценка должна быть от 1 до 5."

    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT user_id FROM users WHERE telegram_id = %s;", (telegram_id,))
            user = cur.fetchone()
            if not user:
                return "Пользователь не найден."

            cur.execute(
                """
                SELECT b.booking_id, b.user_id, b.status, s.trainer_id
                FROM bookings b
                JOIN schedule_slots s ON s.slot_id = b.slot_id
                WHERE b.booking_id = %s;
                """,
                (booking_id,),
            )
            booking = cur.fetchone()
            if not booking:
                return f"Запись #{booking_id} не найдена."
            if booking["user_id"] != user["user_id"]:
                return "Оставить отзыв можно только по своей записи."
            if booking["status"] != "attended":
                return "Отзыв доступен только после завершённого/посещённого занятия (статус attended)."

            cur.execute("SELECT review_id FROM reviews WHERE booking_id = %s;", (booking_id,))
            if cur.fetchone():
                return "Отзыв по этому посещению уже оставлен."

            cur.execute(
                """
                INSERT INTO reviews (user_id, trainer_id, booking_id, rating, comment)
                VALUES (%s, %s, %s, %s, %s);
                """,
                (user["user_id"], booking["trainer_id"], booking_id, rating, comment),
            )
            conn.commit()
            return f"Спасибо! Отзыв с оценкой {rating}/5 сохранён."


def get_trainer_ratings(trainer_id: int | None = None):
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            if trainer_id is not None:
                cur.execute(
                    """
                    SELECT trainer_id, trainer_name, avg_rating, reviews_count
                    FROM v_trainer_ratings
                    WHERE trainer_id = %s;
                    """,
                    (trainer_id,),
                )
            else:
                cur.execute(
                    """
                    SELECT trainer_id, trainer_name, avg_rating, reviews_count
                    FROM v_trainer_ratings;
                    """
                )
            return cur.fetchall()


def add_slot(
    type_id: int,
    trainer_id: int,
    hall_name: str,
    start_time_str: str,
    max_participants: int,
) -> str:
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                INSERT INTO schedule_slots (type_id, trainer_id, hall_name, start_time, max_participants, status)
                VALUES (%s, %s, %s, %s, %s, 'scheduled')
                RETURNING slot_id;
                """,
                (type_id, trainer_id, hall_name, start_time_str, max_participants),
            )
            created = cur.fetchone()
            conn.commit()
            return f"Тренировка добавлена, ID слота: {created['slot_id']}."


def set_cap(slot_id: int, max_participants: int) -> str:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE schedule_slots
                SET max_participants = %s
                WHERE slot_id = %s;
                """,
                (max_participants, slot_id),
            )
            if cur.rowcount == 0:
                return f"Слот с ID {slot_id} не найден."
            conn.commit()
            return f"Лимит участников для слота {slot_id} обновлён: {max_participants}."
        

def get_workout_types():
    sql = """
        SELECT type_id, name, description
        FROM workout_types
        ORDER BY type_id;
    """
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql)
            return cur.fetchall()


def get_schedule_by_type(workout_type: str):
    sql = """
        SELECT slot_id, workout_type, trainer_name, hall_name, start_time, booked_count, free_spots
        FROM v_schedule_availability
        WHERE status = 'scheduled'
        AND free_spots > 0
        AND workout_type = %s
        ORDER BY start_time;
    """
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, (workout_type,))
            return cur.fetchall()


def get_slot_bookings(slot_id: int):
    sql = """
        SELECT b.booking_id, u.full_name, u.telegram_id, b.status
        FROM bookings b
        JOIN users u ON u.user_id = b.user_id
        WHERE b.slot_id = %s
        ORDER BY b.booking_id;
    """
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, (slot_id,))
            return cur.fetchall()


def get_user_profile(telegram_id: int) -> dict | None:
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT user_id, full_name, role, is_banned, ban_reason
                FROM users
                WHERE telegram_id = %s;
                """,
                (telegram_id,),
            )
            user = cur.fetchone()
            if not user:
                return None

            cur.execute(
                """
                SELECT tp.name AS tariff_name, m.remaining_visits, m.valid_until
                FROM memberships m
                JOIN tariff_plans tp ON tp.tariff_id = m.tariff_id
                WHERE m.user_id = %s
                  AND m.status = 'active'
                  AND m.valid_until >= CURRENT_DATE
                ORDER BY m.valid_until ASC
                LIMIT 1;
                """,
                (user["user_id"],),
            )
            membership = cur.fetchone()

            cur.execute(
                """
                SELECT b.booking_id, s.slot_id, wt.name AS workout_type, s.hall_name, s.start_time
                FROM bookings b
                JOIN schedule_slots s ON s.slot_id = b.slot_id
                JOIN workout_types wt ON wt.type_id = s.type_id
                WHERE b.user_id = %s
                  AND b.status = 'booked'
                  AND s.start_time >= CURRENT_TIMESTAMP
                ORDER BY s.start_time ASC;
                """,
                (user["user_id"],),
            )
            bookings = cur.fetchall()

            return {
                "user": user,
                "membership": membership,
                "bookings": bookings,
            }


def get_admin_ids() -> list[int]:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT telegram_id FROM users WHERE role = 'admin';")
            return [row[0] for row in cur.fetchall()]

def is_banned(telegram_id: int) -> tuple[bool, str | None]:
    sql = "SELECT is_banned, ban_reason FROM users WHERE telegram_id = %s;"
    with get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, (telegram_id,))
            row = cur.fetchone()
            if not row:
                return False, None
            return bool(row["is_banned"]), row["ban_reason"]
