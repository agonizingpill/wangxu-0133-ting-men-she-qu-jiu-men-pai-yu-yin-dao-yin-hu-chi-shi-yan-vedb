"""语音播放计数窗的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class PlaylistHealthTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-playback-counter', {'code': 'CNT-1', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-playback-counter', {'code': 'CNT-1'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'CNT-1', 'experiment': 'ARCH-2', 'window_end': 460, 'attempts': 3, 'errors': 3, 'reporter': 'south-poll', 'device': 'K-2'}
        payload['code'] = ' bad / internal '
        self.rejected('register-playback-counter', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-playback-counter')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-playback-counter', {'code': 'CNT-1', 'experiment': 'ARCH-2', 'window_end': 460, 'attempts': 3, 'errors': 3, 'reporter': 'south-poll', 'device': 'K-2'}, 'duplicate_code')
        history = self.call('revisions-playback-counter', {'code': 'CNT-1'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'CNT-1')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-playback-counter', {'code': 'CNT-1', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-playback-counter', {'code': 'CNT-1'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-playback-counter', {'code': 'CNT-1', 'if_revision': 1})
        self.assertNotIn('CNT-1', [row['code'] for row in self.call('browse-playback-counter')['items']])
        changes = self.call('revisions-playback-counter', {'code': 'CNT-1'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-playback-counter', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-playback-counter', {'experiment': 'ARCH-2'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'CNT-1' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-playback-counter', {'code': 'CNT-1', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-playback-counter', {'code': 'CNT-1'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-playback-counter', {'code': 'CNT-1', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-playback-counter', {'code': 'CNT-1'})['revisions']), 1)

    def test_small_sample_does_not_trip(self):
        result = self.call('check-playback-fuse', {'experiment': 'ARCH-2', 'at': 500})
        self.assertEqual(result['status'], 'insufficient')
        self.assertEqual(result['attempts'], 3)

    def test_future_counter_excluded(self):
        result = self.call('check-playback-fuse', {'experiment': 'ARCH-2', 'at': 440})
        self.assertEqual(result['attempts'], 0)
