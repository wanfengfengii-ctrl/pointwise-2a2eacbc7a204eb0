from collections import defaultdict
from dataclasses import dataclass

from app.feedback.receipts import list_scene_receipts
from app.rehearsal.sheets import list_issued_sheets


@dataclass(frozen=True)
class SheetCoverage:
    sheet_no: int
    round: int
    role: str
    version: int
    feedback_nos: tuple[int, ...]

    @property
    def reviewed(self):
        return bool(self.feedback_nos)

    def as_record(self):
        return {
            'sheet_no': self.sheet_no,
            'round': self.round,
            'role': self.role,
            'version': self.version,
            'reviewed': self.reviewed,
            'feedback_nos': list(self.feedback_nos),
        }


def collect_sheet_coverage(db, scene):
    receipts = list_scene_receipts(db, scene)
    by_sheet = defaultdict(list)
    for receipt in receipts:
        by_sheet[receipt['source']['sheet_no']].append(receipt['feedback_no'])
    coverage = [
        SheetCoverage(
            sheet_no=sheet['sheet_no'], round=sheet['round'], role=sheet['role'], version=sheet['version'],
            feedback_nos=tuple(by_sheet.get(sheet['sheet_no'], ())),
        )
        for sheet in list_issued_sheets(db, scene)
    ]
    return coverage, receipts
