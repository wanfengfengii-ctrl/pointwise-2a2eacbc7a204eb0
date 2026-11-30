from app.storage import ContractError


def validate_read_beats(value):
    if type(value) is not int or value < 1:
        raise ContractError(400, 'invalid_read_beats', '句长须为正整数拍。')
    return value


def normalize_pause_beats(value):
    if value is None:
        return None
    if type(value) is not int or not 1 <= value <= 4:
        raise ContractError(400, 'invalid_pause_beats', '停顿须为空或为 1–4 整数拍。')
    return value


def pause_increment(value):
    return normalize_pause_beats(value) or 0
