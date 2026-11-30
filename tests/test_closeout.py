from tests.support import HttpCase, line


class CloseoutTests(HttpCase):
    def _two_roles(self):
        self.make_release([line('首读', 2), line('同场接读', 3, role='echo')], roles=['lead', 'echo', 'chorus'])

    def test_archive_with_unreviewed_sheet(self):
        self._two_roles()
        lead = self.issue(1, 'lead')
        echo = self.issue(1, 'echo', role='echo')
        receipt = self.feedback(lead, 'coaching')
        archive = self.close_room()
        self.assertEqual([row['sheet_no'] for row in archive['coverage']], [lead['sheet_no'], echo['sheet_no']])
        self.assertEqual([row['reviewed'] for row in archive['coverage']], [True, False])
        self.assertEqual(archive['feedback'], [receipt])
        self.assertEqual(archive['pending'], [
            {'kind': 'awaiting_feedback', 'sheet_no': echo['sheet_no'], 'round': 1, 'role': 'echo'},
        ])
        self.restart()
        self.assertEqual(self.read_archive(archive), archive)

    def test_coverage_uses_actual_sheet_numbers(self):
        self._two_roles()
        lead = self.issue(1, 'lead')
        later_lead = self.issue(2, 'lead-next')
        echo = self.issue(2, 'echo', role='echo')
        self.issue(2, 'chorus', role='chorus', status=409, error='no_role_lines')
        foreign = self.issue(1, 'external', scene='second-room')
        self.feedback(foreign, 'external')
        receipt = self.feedback(lead, 'reviewed', pause=None)
        archive = self.close_room()
        self.assertEqual([row['sheet_no'] for row in archive['coverage']], [lead['sheet_no'], later_lead['sheet_no'], echo['sheet_no']])
        self.assertEqual([row['feedback_nos'] for row in archive['coverage']], [[receipt['feedback_no']], [], []])
        self.assertEqual(archive['feedback'], [receipt])
        self.assertEqual([(row['sheet_no'], row['round'], row['role']) for row in archive['pending']], [
            (later_lead['sheet_no'], 2, 'lead'), (echo['sheet_no'], 2, 'echo'),
        ])

    def test_close_request_replay_and_conflict(self):
        self.close_room('absent', scene='unknown', status=404, error='scene_not_found')
        archive = self.close_room('absent')
        self.assertEqual(archive['coverage'], [])
        self.assertEqual(archive['pending'], [])
        self.assertEqual(self.close_room('absent'), archive)
        self.close_room('absent', scene='other-room', status=409, error='close_request_conflict')
        self.assertEqual(self.close_room('another'), archive)
        self.assertEqual(self.read_archive(archive), archive)
        self.get('/closeouts/999', status=404, error='archive_not_found')

    def test_issue_after_close(self):
        self._two_roles()
        first = self.issue(1, 'first')
        receipt = self.feedback(first, 'coaching')
        archive = self.close_room()
        self.restart()
        self.issue(1, 'new-request', status=409, error='scene_closed')
        self.assertEqual(self.issue(1, 'first'), first)
        self.assertEqual(self.read_sheet(first), first)
        self.assertEqual(self.receipt(receipt), receipt)
        self.assertEqual(self.read_archive(archive), archive)
        self.assertEqual(self.close_room(), archive)
        self.get('/sheets/2', status=404, error='sheet_not_found')

    def test_sample_keeps_historical_records(self):
        self.restart(sample=True)
        sheet = self.issue(1, 'sample', scene='morning')
        receipt = self.feedback(sheet, 'sample-review', pause=4)
        archive = self.close_room('sample-close', scene='morning')
        self.restart(sample=True)
        self.assertEqual(self.read_sheet(sheet), sheet)
        self.assertEqual(self.receipt(receipt), receipt)
        self.assertEqual(self.history(sheet), [receipt])
        self.assertEqual(self.read_archive(archive), archive)
        self.assertEqual(self.close_room('sample-close', scene='morning'), archive)
        self.issue(2, 'fresh-sample', scene='morning', status=409, error='scene_closed')

    def test_late_history_does_not_change_archive(self):
        self._two_roles()
        sheet = self.issue(1, 'first')
        archive = self.close_room()
        late = self.feedback(sheet, 'late')
        self.assertEqual(self.receipt(late), late)
        self.assertEqual(self.history(sheet), [late])
        self.assertEqual([item['sheet_no'] for item in archive['pending']], [sheet['sheet_no']])
        self.assertEqual(self.read_archive(archive), archive)
        self.assertEqual(self.close_room(), archive)
