from collections import defaultdict

from app.feedback.pauses import select_confirmed_pause
from app.feedback.receipts import list_scene_receipts
from app.manuscript.lineage import index_release_positions, read_line_identity


def project_current_hints(db, scene, release):
    manuscript = release['manuscript']
    positions = index_release_positions(db, manuscript, release['version'])
    hints = defaultdict(list)
    for receipt in list_scene_receipts(db, scene):
        source = receipt['source']
        if source['manuscript'] != manuscript:
            continue
        identity = read_line_identity(db, manuscript, source['version'], source['release_position'])
        position = positions.get(identity)
        if position is not None:
            hints[position].append(receipt)
    confirmed = {}
    for position, receipts in hints.items():
        pause = select_confirmed_pause(receipts)
        if pause is not None:
            confirmed[position] = pause
    return dict(hints), confirmed
