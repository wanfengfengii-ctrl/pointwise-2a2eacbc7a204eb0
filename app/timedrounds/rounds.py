"""弹性试排的开办与查轮。"""

from app.closeout.closing import read_close_status
from app.manuscript.releases import read_release
from app.rehearsal.rounds import ensure_round, read_scene
from app.storage import ContractError, identifier, ordinal
from app.timedrounds.plan import POLICY, original_starts, solve_plan
from app.timedrounds.store import (
    find_timed_round, list_commits, list_effective_pauses, read_timed_round, round_has_sheets, store_timed_round,
)
from app.timing.durations import pause_increment
from app.timing.schedule import calculate_beat_rows


def _parse_anchors(value, line_count):
    if not isinstance(value, list) or not value:
        raise ContractError(400, 'invalid_anchors', '接入句须为至少一个正式稿句位的数组。')
    positions = []
    for item in value:
        if type(item) is not int or not 1 <= item <= line_count:
            raise ContractError(400, 'invalid_anchors', '接入句句位须为正式稿内的正整数。')
        if item in positions:
            raise ContractError(400, 'invalid_anchors', '接入句句位不可重复。')
        positions.append(item)
    return positions


def _parse_elastic(value, release):
    if not isinstance(value, dict):
        raise ContractError(400, 'invalid_elastic', '可调空拍须为句位到可调区间的映射。')
    lines = release['lines']
    ranges = {}
    for key, bounds in value.items():
        if not isinstance(key, str) or not key.isascii() or not key.isdecimal():
            raise ContractError(400, 'invalid_elastic', '可调空拍句位须为十进制字符串。')
        position = int(key)
        if not 1 <= position <= len(lines):
            raise ContractError(400, 'invalid_elastic', '可调空拍句位须落在正式稿内。')
        if (
            not isinstance(bounds, list) or len(bounds) != 2
            or any(type(bound) is not int or not 1 <= bound <= 4 for bound in bounds)
            or bounds[0] > bounds[1]
        ):
            raise ContractError(400, 'invalid_elastic', '可调区间两端须为 1–4 整数且下限不大于上限。')
        if not bounds[0] <= pause_increment(lines[position - 1]['pause_beats']) <= bounds[1]:
            raise ContractError(400, 'invalid_elastic', '可调区间须包含该句原稿空拍。')
        ranges[position] = (bounds[0], bounds[1])
    return ranges


def build_round_result(db, scene, round_no):
    """查轮结果：全稿计划拍表、有效原执与固定起拍出处。"""
    timed = read_timed_round(db, scene, round_no)
    binding = read_scene(db, scene)
    release = read_release(db, binding['manuscript'], timed['version'])
    starts = original_starts(release)
    anchors = {position: starts[position] for position in timed['anchors']}
    confirmed, receipts = list_effective_pauses(db, scene, round_no)
    commits = list_commits(db, scene, round_no)
    committed = {position: item['start_beat'] for position, item in commits.items()}
    planned = solve_plan(release, anchors, timed['elastic'], confirmed, committed)
    if planned is None:
        raise ContractError(500, 'timed_plan_broken', '试排轮已存状态无解。')
    fixed_starts = [
        {
            'position': position,
            'start_beat': commits[position]['start_beat'] if position in commits else anchors[position],
            'anchor': position in anchors,
            'sheet_no': commits[position]['sheet_no'] if position in commits else None,
        }
        for position in sorted(set(anchors) | set(commits))
    ]
    return {
        'scene': scene,
        'round': round_no,
        'version': timed['version'],
        'policy': POLICY,
        'rows': calculate_beat_rows(release, planned),
        'pauses': receipts,
        'fixed_starts': fixed_starts,
    }


def get_timed_round(db, scene, round_no):
    identifier(scene, 'scene')
    ordinal(round_no, 'round')
    return build_round_result(db, scene, round_no)


def open_timed_round(db, scene, round_no, version, anchors, elastic):
    identifier(scene, 'scene')
    ordinal(round_no, 'round')
    ordinal(version, 'version')
    binding = read_scene(db, scene)
    release = read_release(db, binding['manuscript'], version)
    anchor_positions = _parse_anchors(anchors, len(release['lines']))
    elastic_ranges = _parse_elastic(elastic, release)
    if read_close_status(db, scene):
        raise ContractError(409, 'scene_closed', '场次已闭，不能开办试排轮。')
    if find_timed_round(db, scene, round_no) is not None:
        raise ContractError(409, 'timed_round_exists', '该轮已开办试排。')
    if round_has_sheets(db, scene, round_no):
        raise ContractError(409, 'round_has_issued_sheets', '该轮已有实领单，不能开办试排。')
    ensure_round(db, scene, round_no)
    store_timed_round(db, scene, round_no, version, anchor_positions, elastic_ranges)
    return build_round_result(db, scene, round_no)
