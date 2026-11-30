from tests.support import HttpCase, hint_positions, insert, line, starts


class RehearsalTests(HttpCase):
    def test_pause_reaches_next_round(self):
        self.make_release([line('甲', 2), line('乙', 3)])
        first = self.issue(1, 'first')
        record = self.feedback(first, 'pause')
        next_sheet = self.issue(2, 'next')
        self.assertEqual(starts(first), [0, 2])
        self.assertEqual(starts(next_sheet), [0, 3])
        self.assertEqual(next_sheet['rows'][0]['hints'], [record])
        self.assertEqual(self.issue(1, 'first'), first)
        self.assertEqual(self.read_sheet(first), first)

    def test_section_pause(self):
        self.make_release([line('甲', 2), line('乙', 3), line('丙', 1, section='return')])
        before = self.issue(1, 'first')
        self.feedback(before, 'confirmed')
        after = self.issue(2, 'next')
        self.assertEqual(starts(before), [0, 2, 5])
        self.assertEqual(starts(after), [0, 3, 6])
        self.assertEqual([row['pause_beats'] for row in after['rows']], [1, None, None])
        self.assertEqual(self.read_sheet(before), before)

    def test_pause_domain_and_confirmation_order(self):
        self.make_release([line('甲', 2, pause=2), line('乙', 3)])
        first = self.issue(1, 'first')
        note = self.feedback(first, 'unknown', pause=None)
        unconfirmed = self.issue(2, 'unconfirmed')
        self.assertIsNone(note['pause_beats'])
        self.assertEqual(unconfirmed['rows'][0]['hints'], [note])
        self.assertEqual(starts(unconfirmed), [0, 4])
        early = self.feedback(first, 'early', pause=1)
        self.assertEqual(starts(self.issue(3, 'one-beat')), [0, 3])
        latest = self.feedback(first, 'latest', pause=4)
        trailing = self.feedback(first, 'comment-only', pause=None)
        self.assertEqual(self.feedback(first, 'early', pause=1), early)
        for value in (False, 0, 5, 1.5, '1'):
            with self.subTest(value=value):
                self.feedback(first, 'bad-pause', pause=value, status=400, error='invalid_pause_beats')
        self.assertEqual(self.history(first), [note, early, latest, trailing])
        self.restart()
        next_sheet = self.issue(4, 'last-confirmed')
        self.assertEqual(starts(next_sheet), [0, 6])
        self.assertEqual(next_sheet['rows'][0]['pause_beats'], 4)
        self.assertEqual(next_sheet['rows'][1]['pause_beats'], None)

    def test_out_of_bounds_feedback(self):
        self.make_release([line('甲', 2), line('乙', 3, role='echo')], roles=['lead', 'echo'])
        lead = self.issue(1, 'lead')
        self.feedback(lead, 'bounds', position=2, status=400, error='sheet_position_out_of_bounds')
        self.assertEqual(self.history(lead), [])
        self.get('/feedback/1', status=404, error='feedback_not_found')
        echo = self.issue(1, 'echo', role='echo')
        record = self.feedback(echo, 'bounds')
        self.assertEqual(record['source']['sheet_position'], 1)
        self.assertEqual(record['source']['release_position'], 2)
        self.assertEqual(self.history(lead), [])

    def test_feedback_request_conflict(self):
        self.make_release([line('甲', 2), line('乙', 3)])
        sheet = self.issue(1, 'first')
        record = self.feedback(sheet, 'fixed')
        self.assertEqual(self.feedback(sheet, 'fixed'), record)
        self.feedback(sheet, 'fixed', pause=4, status=409, error='feedback_request_conflict')
        self.assertEqual(self.history(sheet), [record])
        self.assertEqual(self.receipt(record), record)
        self.assertEqual(self.issue(2, 'next')['rows'][0]['pause_beats'], 1)

    def test_old_sheet_follows_move(self):
        scenarios = (
            ('script', 'room', [{'op': 'move', 'from': 1, 'to': 2}, insert(1, line('请停', 2))], [3], [0, 2, 5]),
            ('other', 'other-room', [{'op': 'copy', 'from': 1, 'to': 3}], [1], [0, 3, 6]),
        )
        published = []
        for manuscript, scene, actions, expected_positions, expected_starts in scenarios:
            with self.subTest(scene=scene):
                initial = self.make_release([line('请停', 2), line('接读', 3)], manuscript=manuscript)
                first = self.issue(1, 'first', scene=scene)
                revised = self.revise(initial, actions)
                published.append(revised['lines'])
                receipt = self.feedback(first, f'feedback-{scene}')
                newest = self.issue(2, 'next', scene=scene)
                self.assertEqual(hint_positions(newest), expected_positions)
                self.assertEqual(starts(newest), expected_starts)
                self.assertEqual(starts(first), [0, 2])
                self.assertEqual(self.read_sheet(first), first)
                self.assertEqual(self.receipt(receipt)['source'], {
                    'sheet_no': first['sheet_no'], 'sheet_position': 1, 'scene': scene,
                    'manuscript': manuscript, 'version': 1, 'release_position': 1,
                })
        self.assertEqual(len(published), 2)
        self.assertEqual(published[0], published[1])

    def test_continuous_move_copy_and_stale_release(self):
        first_version = self.make_release([line('请停', 2), line('接读', 3)])
        first = self.issue(1, 'first')
        second = self.revise(first_version, [{'op': 'move', 'from': 1, 'to': 2}, insert(1, line('请停', 2))])
        stale = self.draft(base=second['version'])
        self.edit(stale, [{'op': 'annotate', 'position': 1, 'changes': {'read_beats': 10}}])
        third = self.revise(second, [{'op': 'move', 'from': 3, 'to': 2}, {'op': 'copy', 'from': 2, 'to': 4}])
        receipt = self.feedback(first, 'late-original')
        current_sheet = self.issue(2, 'moved-again')
        self.assertEqual(current_sheet['version'], 3)
        self.assertEqual(hint_positions(current_sheet), [2])
        self.assertEqual(starts(current_sheet), [0, 2, 5, 8])
        self.publish(stale, status=409, error='stale_base')
        self.assertEqual(self.current(), third)
        self.assertEqual(self.issue(3, 'after-conflict')['rows'], current_sheet['rows'])
        self.assertEqual(self.read_sheet(first), first)
        replaced = self.revise(third, [{'op': 'delete', 'position': 2}, insert(2, line('请停', 2))])
        self.assertEqual(replaced['lines'], third['lines'])
        self.assertEqual(hint_positions(self.issue(4, 'after-delete')), [])
        self.restart()
        self.assertEqual(self.history(first), [receipt])
        self.assertEqual(self.receipt(receipt), receipt)

    def test_deleted_line_history(self):
        initial = self.make_release([line('请停', 2), line('接读', 3)])
        first = self.issue(1, 'first')
        revised = self.revise(initial, [{'op': 'delete', 'position': 1}, insert(1, line('请停', 2))])
        self.assertEqual(revised['lines'], initial['lines'])
        record = self.feedback(first, 'older-sheet', pause=4)
        next_sheet = self.issue(2, 'next')
        self.assertEqual(hint_positions(next_sheet), [])
        self.assertEqual(starts(next_sheet), [0, 2])
        self.restart()
        self.assertEqual(self.read_sheet(first), first)
        self.assertEqual(self.history(first), [record])
        self.assertEqual(self.receipt(record), record)
        self.assertEqual(self.feedback(first, 'older-sheet', pause=4), record)
        self.assertEqual(self.read_sheet(next_sheet), next_sheet)

    def test_feedback_is_scoped_to_scene_and_drives_other_role_timing(self):
        self.make_release([line('首读', 2), line('接读', 3, role='echo')], roles=['lead', 'echo'])
        first = self.issue(1, 'lead')
        self.feedback(first, 'only-room', pause=4)
        local = self.issue(2, 'echo', role='echo')
        elsewhere = self.issue(2, 'echo', role='echo', scene='second-room')
        self.assertEqual(starts(local), [6])
        self.assertEqual(starts(elsewhere), [2])
        self.assertEqual(hint_positions(local), [])
        self.assertEqual(starts(self.schedule('echo')), [2])
