"""试验排他层的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class ExperimentLayersTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-experiment', {'code': 'ARCH-2', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-experiment', {'code': 'ARCH-2'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'ARCH-2', 'slot': 'entry-audio', 'base': 'VOX-S', 'treatment': 'VOX-T', 'start': 400, 'stop': 600, 'priority': 1, 'fraction': 10000, 'salt': 'december-audio-v2'}
        payload['code'] = ' bad / internal '
        self.rejected('register-experiment', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-experiment')['items']), 2)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-experiment', {'code': 'ARCH-2', 'slot': 'entry-audio', 'base': 'VOX-S', 'treatment': 'VOX-T', 'start': 400, 'stop': 600, 'priority': 1, 'fraction': 10000, 'salt': 'december-audio-v2'}, 'duplicate_code')
        history = self.call('revisions-experiment', {'code': 'ARCH-2'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'ARCH-2')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-experiment', {'code': 'ARCH-2', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-experiment', {'code': 'ARCH-2'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-experiment', {'code': 'ARCH-2', 'if_revision': 1})
        self.assertNotIn('ARCH-2', [row['code'] for row in self.call('browse-experiment')['items']])
        changes = self.call('revisions-experiment', {'code': 'ARCH-2'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-experiment', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-experiment', {'slot': 'entry-audio'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'ARCH-2' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-experiment', {'code': 'ARCH-2', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-experiment', {'code': 'ARCH-2'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-experiment', {'code': 'ARCH-2', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-experiment', {'code': 'ARCH-2'})['revisions']), 1)

    def test_winner_suppresses_other_layer_candidate(self):
        result = self.call('preview-experiment-layer', {'slot': 'entry-audio', 'at': 500, 'anonymous': 'HASH-51'})
        self.assertEqual(result['experiment'], 'ARCH-2')
        self.assertEqual(result['arm'], 'treatment')
        self.assertEqual(result['suppressed'], ['ARCH-3'])

    def test_interval_is_exclusive_at_end(self):
        result = self.call('preview-experiment-layer', {'slot': 'entry-audio', 'at': 600, 'anonymous': 'HASH-51'})
        self.assertEqual(result['status'], 'closed')
