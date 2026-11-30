from tests.support import HttpCase, insert, line, starts


class TimingTests(HttpCase):
    def test_publish_beats(self):
        release = self.make_release([line('开场', 2), line('应答', 3), line('合读', 1, section='return')])
        schedule = self.schedule(version=release['version'])
        self.assertEqual(starts(schedule), [0, 2, 5])
        self.assertEqual([row['read_beats'] for row in schedule['rows']], [2, 3, 1])
        self.assertEqual([row['pause_beats'] for row in schedule['rows']], [None, None, None])

    def test_section_role_clock(self):
        release = self.make_release(
            [line('首读', 2), line('应答', 3, role='echo'), line('跨段接读', 1, section='return')],
            roles=['lead', 'echo'],
        )
        lead = self.schedule('lead')
        echo = self.schedule('echo')
        self.assertEqual(starts(lead), [0, 5])
        self.assertEqual(starts(echo), [2])
        self.assertEqual([row['position'] for row in lead['rows']], [1, 3])
        self.assertEqual(release['sections'], [
            {'section': 'opening', 'first_position': 1, 'last_position': 2},
            {'section': 'return', 'first_position': 3, 'last_position': 3},
        ])
        self.assertEqual(echo['sections'], release['sections'])

    def test_invalid_timing(self):
        draft = self.draft(roles=['lead'])
        self.publish(draft, status=400, error='empty_manuscript')
        self.current(status=404, error='release_not_found')
        self.edit(draft, [insert(1, line('起拍', True))])
        self.publish(draft, status=400, error='invalid_read_beats')
        self.edit(draft, [{'op': 'annotate', 'position': 1, 'changes': {'read_beats': 2, 'pause_beats': 5}}])
        self.publish(draft, status=400, error='invalid_pause_beats')
        self.edit(draft, [{'op': 'annotate', 'position': 1, 'changes': {'pause_beats': None}}])
        release = self.publish(draft)
        self.assertEqual(release['version'], 1)
        self.schedule(version=99, status=404, error='release_not_found')
        self.schedule(role='absent', status=404, error='role_not_found')
        self.assertEqual(starts(self.schedule()), [0])

    def test_publish_rejects_split_section_and_unknown_assignment(self):
        original = self.make_release([line('甲', 2), line('乙', 3, section='middle')])
        draft = self.draft(base=original['version'])
        self.edit(draft, [insert(3, line('丙', 1))])
        self.publish(draft, status=400, error='invalid_sections')
        self.edit(draft, [{'op': 'annotate', 'position': 3, 'changes': {'section': 'closing', 'role': 'echo'}}])
        self.publish(draft, status=400, error='invalid_role_assignment')
        self.assertEqual(self.current(), original)
        self.edit(draft, [{'op': 'roles', 'roles': ['lead', 'echo']}])
        second = self.publish(draft)
        self.assertEqual(second['version'], 2)
        self.assertEqual(starts(self.schedule('echo')), [5])


class ReleaseTests(HttpCase):
    def test_stale_base(self):
        initial = self.make_release([line('甲', 2), line('乙', 3)])
        left = self.draft(base=1)
        right = self.draft(base=1)
        self.edit(left, [{'op': 'annotate', 'position': 1, 'changes': {'read_beats': 4}}])
        self.edit(right, [{'op': 'annotate', 'position': 1, 'changes': {'read_beats': 8}}])
        newest = self.publish(left)
        self.publish(right, status=409, error='stale_base')
        self.draft(base=1, status=409, error='stale_base')
        self.assertEqual(self.current(), newest)
        self.assertEqual(self.get('/manuscripts/script/releases/1'), initial)
        self.assertEqual(starts(self.schedule()), [0, 4])
        self.assertEqual(starts(self.schedule(version=1)), [0, 2])

    def test_draft_sequence_and_atomic_rejection(self):
        initial = self.make_release([line('甲', 2), line('乙', 3), line('丙', 1)])
        draft = self.draft(base=initial['version'])
        edited = self.edit(draft, [
            {'op': 'move', 'from': 1, 'to': 3},
            {'op': 'copy', 'from': 3, 'to': 2},
            {'op': 'delete', 'position': 3},
            insert(1, line('丁', 4)),
        ])
        self.assertEqual([row['text'] for row in edited['lines']], ['丁', '乙', '甲', '甲'])
        self.edit(draft, [insert(1, line('撤销本批', 1)), {'op': 'delete', 'position': 7}],
                  status=400, error='edit_position_out_of_bounds')
        self.assertEqual(self.get(f"/drafts/{draft['draft_id']}"), edited)
        self.assertEqual(self.current(), initial)
        published = self.publish(draft)
        self.assertEqual(published['lines'], edited['lines'])
        self.edit(draft, [insert(1, line('另起草稿', 1))], status=409, error='draft_published')

    def test_sample_keeps_manual_and_revised_manuscript(self):
        manual = self.make_release([line('手工读稿', 7)])
        self.restart(sample=True)
        sample = self.current('river')
        revised = self.revise(sample, [{'op': 'annotate', 'position': 1, 'changes': {'read_beats': 4}}])
        self.restart(sample=True)
        self.assertEqual(self.current('river'), revised)
        self.assertEqual(self.get('/manuscripts/river/releases/1'), sample)
        self.assertEqual(self.current(), manual)
        self.assertEqual(starts(self.schedule('echo', manuscript='river')), [4])
