"""弹性试排的确定补偿口径与计划拍表求解。"""

from app.timing.durations import pause_increment
from app.timing.schedule import calculate_beat_rows


POLICY = (
    '就近补偿：可调空拍先保持原稿值；为守住接入拍与已交起拍，'
    '同一固定间隔内按稿序从后向前逐句压缩或扩张可调空拍，抵界再前移一句；'
    '任一固定间隔的可调总量补不足缺口即判无解。'
)


def original_starts(release):
    """按原稿停顿计算各句起拍。"""
    return {row['position']: row['start_beat'] for row in calculate_beat_rows(release)}


def solve_plan(release, anchors, elastic, confirmed, committed):
    """求解本轮计划空拍，无解返回 None。

    anchors 为接入句位到须守原稿起拍的映射，elastic 为可调句位到 (下限, 上限)
    的映射，confirmed 为已准停顿（试排回批采用的值），committed 为已交起拍。
    返回只需覆盖原稿值的句位到计划空拍的映射；其余句位沿用原稿。
    """
    lines = release['lines']
    fixed = dict(committed)
    fixed.update(anchors)
    planned = dict(confirmed)
    start_position, start_beat = 1, 0
    for boundary in sorted(fixed):
        base = 0
        slots = []
        for position in range(start_position, boundary):
            line = lines[position - 1]
            base += line['read_beats']
            if position in elastic:
                slots.append(position)
            else:
                base += pause_increment(planned.get(position, line['pause_beats']))
        required = fixed[boundary] - start_beat - base
        if not sum(elastic[slot][0] for slot in slots) <= required <= sum(elastic[slot][1] for slot in slots):
            return None
        delta = required
        for slot in slots:
            planned[slot] = pause_increment(lines[slot - 1]['pause_beats'])
            delta -= planned[slot]
        for slot in sorted(slots, reverse=True):
            if not delta:
                break
            lower, upper = elastic[slot]
            if delta < 0:
                take = min(-delta, planned[slot] - lower)
                planned[slot] -= take
                delta += take
            else:
                give = min(delta, upper - planned[slot])
                planned[slot] += give
                delta -= give
        if delta:
            return None
        start_position, start_beat = boundary, fixed[boundary]
    return planned
