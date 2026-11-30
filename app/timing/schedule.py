from app.manuscript.releases import read_current_release, read_release
from app.storage import ContractError
from app.timing.durations import pause_increment
from app.timing.roles import resolve_role, select_role_rows


def calculate_beat_rows(release, confirmed_pauses=None):
    confirmed_pauses = {} if confirmed_pauses is None else confirmed_pauses
    beat = 0
    rows = []
    for position, line in enumerate(release['lines'], 1):
        pause = confirmed_pauses.get(position, line['pause_beats'])
        rows.append({**line, 'position': position, 'start_beat': beat, 'pause_beats': pause})
        beat += line['read_beats'] + pause_increment(pause)
    return rows


def get_role_schedule(db, manuscript, role, version=None):
    if version is None:
        release = read_current_release(db, manuscript)
        if release is None:
            raise ContractError(404, 'release_not_found', '该稿件没有正式版。')
    else:
        release = read_release(db, manuscript, version)
    role = resolve_role(release['roles'], role)
    return {
        'manuscript': manuscript,
        'version': release['version'],
        'role': role,
        'sections': release['sections'],
        'rows': select_role_rows(calculate_beat_rows(release), role),
    }
