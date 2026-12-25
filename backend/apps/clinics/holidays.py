from datetime import date

FIXED = {
    (1, 1), (1, 2), (3, 8), (3, 21), (3, 22), (3, 23), (5, 1), (5, 7), (5, 9),
    (7, 6), (8, 30), (10, 25), (12, 16), (12, 17),
}

MOVABLE = {
    date(2026, 5, 27), date(2026, 5, 28),
    date(2027, 5, 16), date(2027, 5, 17),
}


def is_holiday(day):
    return (day.month, day.day) in FIXED or day in MOVABLE
