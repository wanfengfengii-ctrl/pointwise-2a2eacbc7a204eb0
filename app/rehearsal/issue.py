from app.closeout.closing import read_close_status
from app.feedback.projection import project_current_hints
from app.manuscript.releases import read_current_release, read_release
from app.rehearsal.rounds import ensure_round, read_scene
from app.rehearsal.sheets import find_issued_request, store_sheet
from app.storage import ContractError, identifier, label, ordinal
from app.timedrounds.rounds import build_round_result
from app.timedrounds.store import find_timed_round, record_commits
from app.timing.roles import resolve_role, select_role_rows
from app.timing.schedule import calculate_beat_rows


def _issue_timed_sheet(db, scene, round_no, role, request_id, binding, timed):
    release = read_release(db, binding['manuscript'], timed['version'])
    role = resolve_role(release['roles'], role)
    result = build_round_result(db, scene, round_no)
    role_rows = select_role_rows(result['rows'], role)
    if not role_rows:
        raise ContractError(409, 'no_role_lines', '该角色在试排稿次没有领读行。')
    rows = [
        {**row, 'sheet_position': sheet_position, 'hints': []}
        for sheet_position, row in enumerate(role_rows, 1)
    ]
    sheet = store_sheet(db, scene, round_no, role, request_id, release, rows)
    record_commits(db, scene, round_no, sheet['sheet_no'], rows)
    return sheet


def issue_sheet(db, scene, round_no, role, request_id):
    identifier(scene, 'scene')
    identifier(request_id, 'request_id')
    ordinal(round_no, 'round')
    label(role, 'role')
    previous = find_issued_request(db, scene, round_no, role, request_id)
    if previous is not None:
        return previous
    binding = read_scene(db, scene)
    if read_close_status(db, scene):
        raise ContractError(409, 'scene_closed', '场次已闭，不能新发练读单。')
    timed = find_timed_round(db, scene, round_no)
    if timed is not None:
        return _issue_timed_sheet(db, scene, round_no, role, request_id, binding, timed)
    release = read_current_release(db, binding['manuscript'])
    if release is None:
        raise ContractError(409, 'no_formal_release', '场次稿件尚未定稿。')
    role = resolve_role(release['roles'], role)
    hints, confirmed = project_current_hints(db, scene, release)
    role_rows = select_role_rows(calculate_beat_rows(release, confirmed), role)
    if not role_rows:
        raise ContractError(409, 'no_role_lines', '该角色在当前正式稿没有领读行。')
    rows = [
        {**row, 'sheet_position': sheet_position, 'hints': hints.get(row['position'], [])}
        for sheet_position, row in enumerate(role_rows, 1)
    ]
    ensure_round(db, scene, round_no)
    return store_sheet(db, scene, round_no, role, request_id, release, rows)
