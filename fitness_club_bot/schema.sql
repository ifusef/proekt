CREATE TABLE users (
    user_id SERIAL PRIMARY KEY,
    telegram_id BIGINT UNIQUE NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    phone VARCHAR(30),
    role VARCHAR(20) NOT NULL DEFAULT 'member' CHECK (role IN ('member', 'admin')),
    is_banned BOOLEAN NOT NULL DEFAULT FALSE,
    ban_reason TEXT,
    banned_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_ban_logic CHECK (
        (is_banned = FALSE AND ban_reason IS NULL AND banned_at IS NULL)
        OR (is_banned = TRUE)
    )
);

CREATE TABLE trainers (
    trainer_id SERIAL PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    specialization VARCHAR(120) NOT NULL,
    experience_years INT NOT NULL DEFAULT 0 CHECK (experience_years >= 0),
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE workout_types (
    type_id SERIAL PRIMARY KEY,
    name VARCHAR(100) UNIQUE NOT NULL,
    description TEXT
);

CREATE TABLE tariff_plans (
    tariff_id SERIAL PRIMARY KEY,
    name VARCHAR(100) UNIQUE NOT NULL,
    visits_count INT NOT NULL CHECK (visits_count > 0),
    duration_days INT NOT NULL CHECK (duration_days > 0),
    price NUMERIC(10, 2) NOT NULL CHECK (price >= 0)
);

CREATE TABLE memberships (
    membership_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    tariff_id INT NOT NULL REFERENCES tariff_plans(tariff_id),
    remaining_visits INT NOT NULL CHECK (remaining_visits >= 0),
    valid_until DATE NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'expired', 'exhausted', 'blocked')),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE schedule_slots (
    slot_id SERIAL PRIMARY KEY,
    type_id INT NOT NULL REFERENCES workout_types(type_id),
    trainer_id INT NOT NULL REFERENCES trainers(trainer_id),
    hall_name VARCHAR(100) NOT NULL,
    start_time TIMESTAMP NOT NULL,
    max_participants INT NOT NULL CHECK (max_participants > 0),
    status VARCHAR(20) NOT NULL DEFAULT 'scheduled' CHECK (status IN ('scheduled', 'cancelled', 'completed'))
);

CREATE TABLE bookings (
    booking_id SERIAL PRIMARY KEY,
    slot_id INT NOT NULL REFERENCES schedule_slots(slot_id) ON DELETE CASCADE,
    user_id INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    membership_id INT REFERENCES memberships(membership_id),
    status VARCHAR(20) NOT NULL DEFAULT 'booked' CHECK (status IN ('booked', 'attended', 'cancelled')),
    booked_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_user_slot UNIQUE (slot_id, user_id)
);

CREATE TABLE reviews (
    review_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    trainer_id INT NOT NULL REFERENCES trainers(trainer_id) ON DELETE CASCADE,
    booking_id INT UNIQUE REFERENCES bookings(booking_id) ON DELETE CASCADE,
    rating INT NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE OR REPLACE FUNCTION trg_check_booking_capacity()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_max INT;
    v_active_count INT;
    v_banned BOOLEAN;
BEGIN
    IF NEW.status IN ('booked', 'attended') THEN
        SELECT is_banned INTO v_banned
        FROM users
        WHERE user_id = NEW.user_id;

        IF COALESCE(v_banned, FALSE) THEN
            RAISE EXCEPTION 'Пользователь заблокирован и не может записываться';
        END IF;

        SELECT max_participants INTO v_max
        FROM schedule_slots
        WHERE slot_id = NEW.slot_id;

        SELECT COUNT(*) INTO v_active_count
        FROM bookings
        WHERE slot_id = NEW.slot_id
        AND status IN ('booked', 'attended')
        AND booking_id <> COALESCE(NEW.booking_id, -1);

        IF v_active_count >= v_max THEN
            RAISE EXCEPTION 'В слоте % нет свободных мест', NEW.slot_id;
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS check_booking_capacity ON bookings;
CREATE TRIGGER check_booking_capacity
BEFORE INSERT OR UPDATE OF status ON bookings
FOR EACH ROW
EXECUTE FUNCTION trg_check_booking_capacity();CREATE TABLE users (
    user_id SERIAL PRIMARY KEY,
    telegram_id BIGINT UNIQUE NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    phone VARCHAR(30),
    role VARCHAR(20) NOT NULL DEFAULT 'member' CHECK (role IN ('member', 'admin')),
    is_banned BOOLEAN NOT NULL DEFAULT FALSE,
    ban_reason TEXT,
    banned_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_ban_logic CHECK (
        (is_banned = FALSE AND ban_reason IS NULL AND banned_at IS NULL)
        OR (is_banned = TRUE)
    )
);

CREATE TABLE trainers (
    trainer_id SERIAL PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    specialization VARCHAR(120) NOT NULL,
    experience_years INT NOT NULL DEFAULT 0 CHECK (experience_years >= 0),
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE workout_types (
    type_id SERIAL PRIMARY KEY,
    name VARCHAR(100) UNIQUE NOT NULL,
    description TEXT
);

CREATE TABLE tariff_plans (
    tariff_id SERIAL PRIMARY KEY,
    name VARCHAR(100) UNIQUE NOT NULL,
    visits_count INT NOT NULL CHECK (visits_count > 0),
    duration_days INT NOT NULL CHECK (duration_days > 0),
    price NUMERIC(10, 2) NOT NULL CHECK (price >= 0)
);

CREATE TABLE memberships (
    membership_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    tariff_id INT NOT NULL REFERENCES tariff_plans(tariff_id),
    remaining_visits INT NOT NULL CHECK (remaining_visits >= 0),
    valid_until DATE NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'expired', 'exhausted', 'blocked')),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE schedule_slots (
    slot_id SERIAL PRIMARY KEY,
    type_id INT NOT NULL REFERENCES workout_types(type_id),
    trainer_id INT NOT NULL REFERENCES trainers(trainer_id),
    hall_name VARCHAR(100) NOT NULL,
    start_time TIMESTAMP NOT NULL,
    max_participants INT NOT NULL CHECK (max_participants > 0),
    status VARCHAR(20) NOT NULL DEFAULT 'scheduled' CHECK (status IN ('scheduled', 'cancelled', 'completed'))
);

CREATE TABLE bookings (
    booking_id SERIAL PRIMARY KEY,
    slot_id INT NOT NULL REFERENCES schedule_slots(slot_id) ON DELETE CASCADE,
    user_id INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    membership_id INT REFERENCES memberships(membership_id),
    status VARCHAR(20) NOT NULL DEFAULT 'booked' CHECK (status IN ('booked', 'attended', 'cancelled')),
    booked_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_user_slot UNIQUE (slot_id, user_id)
);

CREATE TABLE reviews (
    review_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    trainer_id INT NOT NULL REFERENCES trainers(trainer_id) ON DELETE CASCADE,
    booking_id INT UNIQUE REFERENCES bookings(booking_id) ON DELETE CASCADE,
    rating INT NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE OR REPLACE FUNCTION trg_check_booking_capacity()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_max INT;
    v_active_count INT;
    v_banned BOOLEAN;
BEGIN
    IF NEW.status IN ('booked', 'attended') THEN
        SELECT is_banned INTO v_banned
        FROM users
        WHERE user_id = NEW.user_id;

        IF COALESCE(v_banned, FALSE) THEN
            RAISE EXCEPTION 'Пользователь заблокирован и не может записываться';
        END IF;

        SELECT max_participants INTO v_max
        FROM schedule_slots
        WHERE slot_id = NEW.slot_id;

        SELECT COUNT(*) INTO v_active_count
        FROM bookings
        WHERE slot_id = NEW.slot_id
        AND status IN ('booked', 'attended')
        AND booking_id <> COALESCE(NEW.booking_id, -1);

        IF v_active_count >= v_max THEN
            RAISE EXCEPTION 'В слоте % нет свободных мест', NEW.slot_id;
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS check_booking_capacity ON bookings;
CREATE TRIGGER check_booking_capacity
BEFORE INSERT OR UPDATE OF status ON bookings
FOR EACH ROW
EXECUTE FUNCTION trg_check_booking_capacity();
