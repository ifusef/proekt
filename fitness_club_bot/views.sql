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