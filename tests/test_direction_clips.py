"""旧址音卡的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class DirectionClipsTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-direction-clip', {'code': 'VOX-S', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-direction-clip', {'code': 'VOX-S'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'VOX-S', 'neighborhood': 'east', 'style': 'slow', 'asset': 'hall-east-slow.ogg', 'captions': 1, 'verified': 1, 'seconds': 37}
        payload['code'] = ' bad / internal '
        self.rejected('register-direction-clip', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-direction-clip')['items']), 2)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-direction-clip', {'code': 'VOX-S', 'neighborhood': 'east', 'style': 'slow', 'asset': 'hall-east-slow.ogg', 'captions': 1, 'verified': 1, 'seconds': 37}, 'duplicate_code')
        history = self.call('revisions-direction-clip', {'code': 'VOX-S'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'VOX-S')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-direction-clip', {'code': 'VOX-S', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-direction-clip', {'code': 'VOX-S'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-direction-clip', {'code': 'VOX-S', 'if_revision': 1})
        self.assertNotIn('VOX-S', [row['code'] for row in self.call('browse-direction-clip')['items']])
        changes = self.call('revisions-direction-clip', {'code': 'VOX-S'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-direction-clip', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-direction-clip', {'neighborhood': 'east'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'VOX-S' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-direction-clip', {'code': 'VOX-S', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-direction-clip', {'code': 'VOX-S'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-direction-clip', {'code': 'VOX-S', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-direction-clip', {'code': 'VOX-S'})['revisions']), 1)

    def test_approved_captioned_clip(self):
        result = self.call('resolve-direction-clip', {'code': 'VOX-S', 'neighborhood': 'east', 'style': 'slow'})
        self.assertEqual(result['status'], 'playable')

    def test_opposite_neighborhood_requires_sign(self):
        result = self.call('resolve-direction-clip', {'code': 'VOX-S', 'neighborhood': 'west', 'style': 'slow'})
        self.assertEqual(result['status'], 'use_static_sign')
