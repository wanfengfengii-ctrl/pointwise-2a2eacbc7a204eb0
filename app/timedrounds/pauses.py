"""弹性试排的停顿申请（试排回批）。"""

from app.closeout.closing import read_close_status
from app.manuscript.releases import read_release
from app.rehearsal.rounds import read_scene
from app.rehearsal.sheets import read_sheet
from app.storage import ContractError, identifier, ordinal
from app.timedrounds.plan import original_starts, solve_plan
from app.timedrounds.store import (
    find_timed_pause_request, find_timed_round, list_commits, list_effective_pauses, read_timed_round,
    store_timed_pause,
)
from app.timing.durations import normalize_pause_beats


def submit_timed_pause(db, scene, round_no, sheet_no, position, request_id, pause_beats):
    identifier(scene, 'scene')
    ordinal(round_no, 'round')
    ordinal(sheet_no, 'sheet_no')
    ordinal(position, 'position')
    identifier(request_id, 'request_id')
    pause_beats = normalize_pause_beats(pause_beats)
    if pause_beats is None:
        raise ContractError(400, 'invalid_pause_beats', '试排回批的停顿须为 1–4 整数拍。')
    timed = read_timed_round(db, scene, round_no)
    previous = find_timed_pause_request(db, request_id)
    if previous is not None:
        source = previous['source']
        same = (
            previous['scene'] == scene and previous['round'] == round_no
            and previous['pause_beats'] == pause_beats
            and source['sheet_no'] == sheet_no and source['sheet_position'] == position
        )
        if not same:
            raise ContractError(409, 'timed_pause_request_conflict', '试排回批请求号已用于不同参数。')
        return previous
    if read_close_status(db, scene):
        raise ContractError(409, 'scene_closed', '场次已闭，不能受理试排回批。')
    sheet = read_sheet(db, sheet_no)
    if position > len(sheet['rows']):
        raise ContractError(400, 'sheet_position_out_of_bounds', '句位超出原角色练读单。')
    if sheet['scene'] != scene:
        raise ContractError(409, 'timed_source_scene_mismatch', '原单须来自本场的较早普通轮。')
    if sheet['version'] != timed['version']:
        raise ContractError(409, 'timed_source_version_mismatch', '原单稿次须与试排轮固定稿次一致。')
    if sheet['round'] >= round_no or find_timed_round(db, scene, sheet['round']) is not None:
        raise ContractError(409, 'timed_source_round_mismatch', '原单须来自较早普通轮。')
    release_position = sheet['rows'][position - 1]['position']
    if release_position in timed['elastic']:
        raise ContractError(409, 'timed_target_elastic', '可调空拍只按开办登记的范围调整，不接受回批。')
    binding = read_scene(db, scene)
    release = read_release(db, binding['manuscript'], timed['version'])
    starts = original_starts(release)
    anchors = {anchor: starts[anchor] for anchor in timed['anchors']}
    confirmed, _ = list_effective_pauses(db, scene, round_no)
    confirmed[release_position] = pause_beats
    commits = list_commits(db, scene, round_no)
    committed = {committed_position: item['start_beat'] for committed_position, item in commits.items()}
    if solve_plan(release, anchors, timed['elastic'], confirmed, committed) is None:
        raise ContractError(409, 'timed_pause_unsolvable', '空拍范围内无法同时兑现停顿、接入拍与已交起拍，拍表保持。')
    return store_timed_pause(
        db, request_id, scene, round_no, timed['version'], sheet_no, position, release_position, pause_beats,
    )
