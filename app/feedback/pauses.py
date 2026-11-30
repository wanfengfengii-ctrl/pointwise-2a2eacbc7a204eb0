from app.timing.durations import normalize_pause_beats


def parse_feedback_pause(value):
    return normalize_pause_beats(value)


def select_confirmed_pause(ordered_receipts):
    for record in reversed(ordered_receipts):
        if record['pause_beats'] is not None:
            return record['pause_beats']
    return None
