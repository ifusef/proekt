INSERT INTO workout_types (name, description) VALUES
    ('Силовая', 'Тренировки со свободными весами и тренажёрами'),
    ('Кардио', 'Интервальные и выносливостные нагрузки'),
    ('Растяжка', 'Мобильность суставов и расслабление мышц')
ON CONFLICT (name) DO NOTHING;

INSERT INTO trainers (full_name, specialization, experience_years, is_active) VALUES
    ('Артём Волков', 'Силовой тренинг и ОФП', 5, TRUE),
    ('Мария Соколова', 'Функциональный тренинг и растяжка', 4, TRUE);

INSERT INTO tariff_plans (name, visits_count, duration_days, price) VALUES
    ('Старт 8', 8, 30, 18000.00),
    ('Базовый 12', 12, 30, 24000.00)
ON CONFLICT (name) DO NOTHING;


INSERT INTO users (telegram_id, full_name, phone, role, is_banned, ban_reason, banned_at) VALUES
    (100001, 'Иван Климов', '+77010000001', 'member', FALSE, NULL, NULL),
    (100002, 'Админ Зала', '+77010000002', 'admin', FALSE, NULL, NULL),
    (100003, 'Нарушитель Тест', '+77010000003', 'member', TRUE, 'Частые неявки без отмены', CURRENT_TIMESTAMP)
ON CONFLICT (telegram_id) DO NOTHING;


INSERT INTO memberships (user_id, tariff_id, remaining_visits, valid_until, status)
SELECT u.user_id, t.tariff_id, t.visits_count, CURRENT_DATE + t.duration_days, 'active'
FROM users u
JOIN tariff_plans t ON t.name = 'Старт 8'
WHERE u.telegram_id = 100001
  AND NOT EXISTS (
      SELECT 1 FROM memberships m WHERE m.user_id = u.user_id AND m.status = 'active'
  );


INSERT INTO schedule_slots (type_id, trainer_id, hall_name, start_time, max_participants, status)
SELECT wt.type_id, tr.trainer_id, 'Зал 1', CURRENT_TIMESTAMP + INTERVAL '1 day', 12, 'scheduled'
FROM workout_types wt
JOIN trainers tr ON tr.full_name = 'Артём Волков'
WHERE wt.name = 'Силовая'
  AND NOT EXISTS (SELECT 1 FROM schedule_slots WHERE hall_name = 'Зал 1');

INSERT INTO schedule_slots (type_id, trainer_id, hall_name, start_time, max_participants, status)
SELECT wt.type_id, tr.trainer_id, 'Зал 2', CURRENT_TIMESTAMP + INTERVAL '2 days', 10, 'scheduled'
FROM workout_types wt
JOIN trainers tr ON tr.full_name = 'Мария Соколова'
WHERE wt.name = 'Растяжка'
  AND NOT EXISTS (SELECT 1 FROM schedule_slots WHERE hall_name = 'Зал 2');