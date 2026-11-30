from app.closeout.archive import find_scene_archive, read_archive, store_archive
from app.closeout.coverage import collect_sheet_coverage
from app.closeout.pending import build_pending_items
from app.closeout.requests import find_close_request, record_close_request
from app.rehearsal.rounds import read_scene
from app.storage import ContractError, identifier


def read_close_status(db, scene):
    return db.execute('SELECT 1 FROM archives WHERE scene = ?', (scene,)).fetchone() is not None


def close_scene(db, scene, request_id):
    identifier(scene, 'scene')
    identifier(request_id, 'request_id')
    previous = find_close_request(db, request_id)
    if previous is not None:
        if previous['scene'] != scene:
            raise ContractError(409, 'close_request_conflict', '闭场请求号已用于另一场次。')
        return read_archive(db, previous['archive_no'])
    read_scene(db, scene)
    archive = find_scene_archive(db, scene)
    if archive is None:
        coverage, receipts = collect_sheet_coverage(db, scene)
        archive = store_archive(db, scene, {
            'status': 'closed',
            'close_request_id': request_id,
            'coverage': [item.as_record() for item in coverage],
            'feedback': receipts,
            'pending': build_pending_items(coverage),
        })
    record_close_request(db, request_id, archive['archive_no'])
    return archive
