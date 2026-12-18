INSERT INTO workout_types (name, description) VALUES
    ('Тренажёрный зал', 'Силовые и базовые тренировки на тренажёрах и со свободными весами'),
    ('Бокс', 'Техника ударов, работа в парах и на снарядах'),
    ('Плавание', 'Техника плавания и выносливость в бассейне'),
    ('Растяжка', 'Мобильность суставов и расслабление мышц'),
    ('Кроссфит', 'Высокоинтенсивные функциональные круговые тренировки')
ON CONFLICT (name) DO NOTHING;

INSERT INTO trainers (full_name, specialization, experience_years, is_active)
SELECT 'Артём Волков', 'Тренажёрный зал и кроссфит', 5, TRUE
WHERE NOT EXISTS (SELECT 1 FROM trainers WHERE full_name = 'Артём Волков');

INSERT INTO trainers (full_name, specialization, experience_years, is_active)
SELECT 'Мария Соколова', 'Растяжка и функциональный тренинг', 4, TRUE
WHERE NOT EXISTS (SELECT 1 FROM trainers WHERE full_name = 'Мария Соколова');

INSERT INTO trainers (full_name, specialization, experience_years, is_active)
SELECT 'Денис Орлов', 'Бокс и ударная техника', 6, TRUE
WHERE NOT EXISTS (SELECT 1 FROM trainers WHERE full_name = 'Денис Орлов');

INSERT INTO trainers (full_name, specialization, experience_years, is_active)
SELECT 'Анна Морозова', 'Плавание и аквафитнес', 7, TRUE
WHERE NOT EXISTS (SELECT 1 FROM trainers WHERE full_name = 'Анна Морозова');

INSERT INTO tariff_plans (name, visits_count, duration_days, price) VALUES
    ('Старт 8', 8, 30, 18000.00),
    ('Базовый 12', 12, 30, 24000.00),
    ('Безлимит 30', 30, 30, 38000.00)
ON CONFLICT (name) DO NOTHING;

INSERT INTO users (telegram_id, full_name, phone, role, is_banned, ban_reason, banned_at) VALUES
    (100001, 'Иван Климов', '+77010000001', 'member', FALSE, NULL, NULL),
    (1312386663, 'buu', NULL, 'admin', FALSE, NULL, NULL),
    (100003, 'Нарушитель Тест', '+77010000003', 'member', TRUE, 'Частые неявки без отмены', CURRENT_TIMESTAMP)
ON CONFLICT (telegram_id) DO UPDATE
SET role = EXCLUDED.role;

INSERT INTO memberships (user_id, tariff_id, remaining_visits, valid_until, status)
SELECT u.user_id, t.tariff_id, t.visits_count, CURRENT_DATE + t.duration_days, 'active'
FROM users u
JOIN tariff_plans t ON t.name = 'Старт 8'
WHERE u.telegram_id = 100001
AND NOT EXISTS (
SELECT 1 FROM memberships m WHERE m.user_id = u.user_id AND m.status = 'active'
);

INSERT INTO schedule_slots (type_id, trainer_id, hall_name, start_time, max_participants, status)
SELECT
    wt.type_id,
    tr.trainer_id,
    CASE gs.day_offset % 4
        WHEN 0 THEN 'Зал_1'
        WHEN 1 THEN 'Ринг_1'
        WHEN 2 THEN 'Бассейн'
        ELSE 'Зал_2'
    END,
    date_trunc('day', CURRENT_TIMESTAMP) + (gs.day_offset || ' days')::interval + INTERVAL '18 hours',
    CASE gs.day_offset % 4
        WHEN 2 THEN 8
        ELSE 12
    END,
    'scheduled'
FROM generate_series(0, 6) AS gs(day_offset)
JOIN workout_types wt ON wt.name = CASE gs.day_offset % 5
    WHEN 0 THEN 'Тренажёрный зал'
    WHEN 1 THEN 'Бокс'
    WHEN 2 THEN 'Плавание'
    WHEN 3 THEN 'Растяжка'
    ELSE 'Кроссфит'
END
JOIN trainers tr ON tr.full_name = CASE gs.day_offset % 4
    WHEN 0 THEN 'Артём Волков'
    WHEN 1 THEN 'Денис Орлов'
    WHEN 2 THEN 'Анна Морозова'
    ELSE 'Мария Соколова'
END
WHERE NOT EXISTS (
    SELECT 1
    FROM schedule_slots s
    WHERE s.start_time = date_trunc('day', CURRENT_TIMESTAMP) + (gs.day_offset || ' days')::interval + INTERVAL '18 hours'
    AND s.hall_name = CASE gs.day_offset % 4
        WHEN 0 THEN 'Зал_1'
        WHEN 1 THEN 'Ринг_1'
        WHEN 2 THEN 'Бассейн'
        ELSE 'Зал_2'
    END
);
