from app.feedback.origin import resolve_sheet_origin
from app.feedback.pauses import parse_feedback_pause
from app.feedback.receipts import find_feedback_request, store_feedback_receipt
from app.storage import ContractError, identifier, label, ordinal


def submit_feedback(db, request_id, sheet_no, position, comment, pause_beats=None):
    identifier(request_id, 'request_id')
    ordinal(sheet_no, 'sheet_no')
    ordinal(position, 'position')
    label(comment, 'comment')
    pause_beats = parse_feedback_pause(pause_beats)
    previous = find_feedback_request(db, request_id)
    if previous is not None:
        source = previous['source']
        old_arguments = (source['sheet_no'], source['sheet_position'], previous['comment'], previous['pause_beats'])
        if old_arguments != (sheet_no, position, comment, pause_beats):
            raise ContractError(409, 'feedback_request_conflict', '回批请求号已用于不同参数。')
        return previous
    source = resolve_sheet_origin(db, sheet_no, position)
    return store_feedback_receipt(db, request_id, source, comment, pause_beats)
