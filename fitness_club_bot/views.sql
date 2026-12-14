CREATE OR REPLACE VIEW v_schedule_availability AS
SELECT
    s.slot_id,
    s.start_time,
    s.hall_name,
    wt.name AS workout_type,
    tr.full_name AS trainer_name,
    s.max_participants,
    COUNT(b.booking_id) FILTER (WHERE b.status IN ('booked', 'attended')) AS booked_count,
    s.max_participants - COUNT(b.booking_id) FILTER (WHERE b.status IN ('booked', 'attended')) AS free_spots,
    s.status
FROM schedule_slots s
JOIN workout_types wt ON wt.type_id = s.type_id
JOIN trainers tr ON tr.trainer_id = s.trainer_id
LEFT JOIN bookings b ON b.slot_id = s.slot_id
GROUP BY
    s.slot_id,
    s.start_time,
    s.hall_name,
    wt.name,
    tr.full_name,
    s.max_participants,
    s.status;

CREATE OR REPLACE VIEW v_trainer_ratings AS
SELECT
    tr.trainer_id,
    tr.full_name AS trainer_name,
    ROUND(AVG(r.rating)::numeric, 2) AS avg_rating,
    COUNT(r.review_id) AS reviews_count
FROM trainers tr
LEFT JOIN reviews r ON r.trainer_id = tr.trainer_id
GROUP BY tr.trainer_id, tr.full_name
ORDER BY avg_rating DESC NULLS LAST, tr.trainer_id;

CREATE OR REPLACE VIEW v_hall_utilization AS
SELECT
    s.hall_name,
    COUNT(s.slot_id) AS slots_count,
    COALESCE(SUM(s.max_participants), 0) AS total_capacity,
    COUNT(b.booking_id) FILTER (WHERE b.status IN ('booked', 'attended')) AS active_bookings,
    ROUND(
        COUNT(b.booking_id) FILTER (WHERE b.status IN ('booked', 'attended'))::numeric
        / NULLIF(SUM(s.max_participants), 0) * 100,
        1
    ) AS load_percent
FROM schedule_slots s
LEFT JOIN bookings b ON b.slot_id = s.slot_id
GROUP BY s.hall_name
ORDER BY s.hall_name;
