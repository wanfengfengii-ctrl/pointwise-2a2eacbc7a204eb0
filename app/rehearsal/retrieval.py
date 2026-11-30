from app.feedback.receipts import list_sheet_receipts, read_feedback_receipt
from app.rehearsal.sheets import read_sheet


def get_original_sheet(db, sheet_no):
    return read_sheet(db, sheet_no)


def get_original_feedback(db, feedback_no):
    return read_feedback_receipt(db, feedback_no)


def get_sheet_feedback_history(db, sheet_no):
    read_sheet(db, sheet_no)
    return {'sheet_no': sheet_no, 'feedback': list_sheet_receipts(db, sheet_no)}
