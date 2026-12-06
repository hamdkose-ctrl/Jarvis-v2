import ast
import inspect
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch


class SystemRuntimeGateTests(unittest.TestCase):
    """Verified system-state changes use the existing durable worker boundary.

    Volume, mute and brightness participate only when their real readback
    contract confirms the requested system state. Media keys remain excluded.
    """

    def setUp(self):
        sys.modules.setdefault('pyautogui', SimpleNamespace())

    def runtime(self):
        return SimpleNamespace(profile=SimpleNamespace(slug='alice'), _cur_source='',
                               pc_profile=lambda: SimpleNamespace(slug='alice'))

    def job(self):
        return {'owner': 'alice', 'id': 'job-1', 'request': 'Sesi yüzde 40 yap',
                'outputs': {}, 'state': 'running'}

    def identity(self):
        return {'version': 1, 'owner': 'alice', 'job_id': 'job-1', 'task_id': 's1',
                'capability': 'system', 'risk': 'local_destructive',
                'replay_safe': False, 'attempt': 1, 'outcome': 'pending',
                'request': 'Sesi yüzde 40 yap'}

    def step(self):
        return {'id': 's1', 'tool': 'system',
                'input': {'operation': 'volume', 'level': 40}, 'depends': [],
                'state': 'running'}

    def test_unapproved_volume_does_not_call_system_adapter(self):
        from modules import specialist_orchestrator
        artifact = {'state': 'approval', 'approval_schema': 'runtime_prepare_approval.v1'}
        with patch('modules.runtime_execution_gate.plan_task', return_value={'phase': 'prepare'}), \
             patch('modules.runtime_prepare_approval.prepare', return_value=artifact) as prepare, \
             patch('modules.runtime_execution_gate.accept_prepare_result', side_effect=lambda _plan, output: output), \
             patch('modules.goal_tools.execute') as execute:
            output = specialist_orchestrator.execute_step(
                self.runtime(), self.job(), self.step(), self.identity())
        self.assertEqual(output, artifact)
        prepare.assert_called_once_with(self.identity(), 'system', self.step()['input'])
        execute.assert_not_called()

    def test_approved_volume_records_intent_receipt_and_commits_fenced_result(self):
        from modules import specialist_orchestrator
        approval = {'state': 'approval', 'approval_schema': 'runtime_prepare_approval.v1'}
        clean = {'state': 'done', 'text': 'Ses seviyesi: 40',
                 'receipt': {'service': 'system_control', 'remote_id': 'volume:40'}}
        fenced = {**clean, '_worker_result': {'schema': 'worker_result.v1'}}
        enriched = {**self.identity(), 'command_id': 's1:1'}
        expected = {'owner': 'alice', 'job_id': 'job-1', 'step_id': 's1', 'command_id': 's1:1'}
        step = self.step()
        with patch('modules.runtime_prepare_approval.accept', return_value=True) as accept, \
             patch('modules.runtime_execution_gate.plan_task', return_value={'phase': 'execute'}), \
             patch('modules.runtime_worker_result.durable_identity', return_value=True), \
             patch('modules.runtime_worker_result.prepare', return_value=(enriched, expected)), \
             patch('modules.effect_recovery_runtime.required', return_value=True), \
             patch('modules.effect_recovery_runtime.record_intent') as record_intent, \
             patch('modules.worker_result_hook.execute', return_value=fenced) as execute, \
             patch('modules.effect_recovery_runtime.record_receipt') as record_receipt, \
             patch('modules.runtime_worker_result.accept_and_commit', return_value=clean) as commit:
            output = specialist_orchestrator.execute_step(
                self.runtime(), self.job(), step, self.identity(), approval=approval)
        accept.assert_called_once_with(approval, self.identity(), 'system', self.step()['input'])
        self.assertIsNone(execute.call_args.kwargs['approval'])
        record_intent.assert_called_once_with(expected)
        record_receipt.assert_called_once_with(expected, fenced)
        commit.assert_called_once_with(fenced, expected)
        self.assertEqual(output, clean)

    def test_receipt_required_done_without_receipt_is_not_committed(self):
        from modules import effect_journal, specialist_orchestrator
        approval = {'state': 'approval', 'approval_schema': 'runtime_prepare_approval.v1'}
        fenced = {'state': 'done', 'text': 'Ses seviyesi değişti',
                  '_worker_result': {'schema': 'worker_result.v1'}}
        enriched = {**self.identity(), 'command_id': 's1:1'}
        expected = {'owner': 'alice', 'job_id': 'job-1', 'step_id': 's1', 'command_id': 's1:1'}
        with patch('modules.runtime_prepare_approval.accept', return_value=True), \
             patch('modules.runtime_execution_gate.plan_task', return_value={'phase': 'execute'}), \
             patch('modules.runtime_worker_result.durable_identity', return_value=True), \
             patch('modules.runtime_worker_result.prepare', return_value=(enriched, expected)), \
             patch('modules.effect_recovery_runtime.required', return_value=True), \
             patch('modules.effect_recovery_runtime.record_intent'), \
             patch('modules.worker_result_hook.execute', return_value=fenced), \
             patch('modules.effect_recovery_runtime.record_receipt') as record_receipt, \
             patch('modules.runtime_worker_result.accept_and_commit') as commit:
            with self.assertRaisesRegex(effect_journal.ContractViolation, 'receipt'):
                specialist_orchestrator.execute_step(
                    self.runtime(), self.job(), self.step(), self.identity(), approval=approval)
        record_receipt.assert_not_called()
        commit.assert_not_called()

    def test_volume_and_mute_return_only_verified_state_receipts(self):
        from modules import goal_tools, system_control
        identity = {'owner': 'alice', 'job_id': 'job-1', 'task_id': 's1'}
        with patch.object(system_control, 'set_volume', return_value=True), \
             patch.object(system_control, 'current_volume', return_value=40):
            volume = goal_tools.execute(self.runtime(), 'system',
                                        {'operation': 'volume', 'level': 40}, {}, identity)
        self.assertEqual(volume['receipt'], {'service': 'system_control', 'remote_id': 'volume:40'})
        with patch.object(system_control, 'set_mute', return_value=True), \
             patch.object(system_control, 'is_muted', return_value=True):
            mute = goal_tools.execute(self.runtime(), 'system',
                                      {'operation': 'mute', 'on': True}, {}, identity)
        self.assertEqual(mute['receipt'], {'service': 'system_control', 'remote_id': 'mute:1'})

    def test_brightness_receipt_requires_real_driver_readback(self):
        from modules import goal_tools, system_control
        identity = {'owner': 'alice', 'job_id': 'job-1', 'task_id': 's1'}
        with patch.object(system_control, 'set_brightness', return_value=True):
            output = goal_tools.execute(self.runtime(), 'system',
                                        {'operation': 'brightness', 'level': 70}, {}, identity)
        self.assertEqual(output['receipt'], {'service': 'system_control', 'remote_id': 'brightness:70'})
        with patch.object(system_control, 'set_brightness', return_value=False):
            with self.assertRaisesRegex(ValueError, 'doğrulanamadı'):
                goal_tools.execute(self.runtime(), 'system',
                                   {'operation': 'brightness', 'level': 70}, {}, identity)

    def test_reconcile_reads_matching_volume_without_replaying_effect(self):
        from modules import goal_tools, system_control
        identity = self.identity()
        with patch.object(system_control, 'current_volume', return_value=40) as readback, \
             patch.object(system_control, 'set_volume') as set_volume:
            output = goal_tools.reconcile(
                self.runtime(), 'system', {'operation': 'volume', 'level': 40}, identity, None)
        self.assertTrue(output['reconciled'])
        self.assertEqual(output['receipt'], {'service': 'system_control', 'remote_id': 'volume:40'})
        readback.assert_called_once_with()
        set_volume.assert_not_called()

    def test_goal_executor_versions_only_readback_verifiable_system_operations(self):
        from modules import goal_executor
        job = {**self.job(), 'outputs': {}}
        volume = goal_executor._identity(job, self.step())
        brightness = goal_executor._identity(job, {**self.step(), 'input': {'operation': 'brightness', 'level': 70}})
        media = goal_executor._identity(job, {**self.step(), 'input': {'operation': 'media', 'action': 'next'}})
        self.assertEqual(volume['capability'], 'system')
        self.assertEqual(volume['risk'], 'local_destructive')
        self.assertFalse(volume['replay_safe'])
        self.assertEqual(brightness['capability'], 'system')
        self.assertNotIn('version', media)

    def test_brightness_match_requires_every_reported_display_to_match(self):
        from modules import system_control
        fake = SimpleNamespace(get_brightness=lambda: [70, 70])
        with patch.dict(sys.modules, {'screen_brightness_control': fake}):
            self.assertTrue(system_control.brightness_matches(70))
        mismatch = SimpleNamespace(get_brightness=lambda: [70, 69])
        with patch.dict(sys.modules, {'screen_brightness_control': mismatch}):
            self.assertFalse(system_control.brightness_matches(70))

    def test_direct_brightness_intent_does_not_claim_success_without_readback(self):
        from modules import engine_intents
        control = SimpleNamespace(set_brightness=lambda _level: False,
                                  session_state_memory=lambda: None)
        runtime = SimpleNamespace(system_control=control, _session=lambda: SimpleNamespace(pending_level=None))
        output = engine_intents.dispatch(
            runtime, 'level_set', {'property': 'brightness', 'level': 70},
            'Parlaklığı 70 yap', 'parlaklığı 70 yap')
        self.assertEqual(output, 'Ekran parlaklığını doğrulayamadım.')

    def test_close_app_effect_is_reachable_only_from_the_approval_branch(self):
        """PR3A: ham close-app grammar dalı emekli; öneri Core intent'ten, etki onay dalından yürür.

        Eskiden bu sınıf `engine_commands.handle` içindeki `(.+?) kapat` dalının AST gövdesini
        çalıştırıp doğruluyordu. Dal kalktı; aynı hüküm artık production zincirinde ölçülüyor
        (`tests/test_brain_pr3_raw_text_authority.py`). Buradaki ölçüm motor yüzeyinin kendisi:
        öneri üreticisi yalnız doğrulanmış `app_close` intent dalında durur, pencere etkisi tek
        ve `pending_confirm` sahibi içindedir."""
        from modules import engine_commands, engine_intents
        dispatch = ast.parse(inspect.getsource(engine_intents.dispatch))
        handle = ast.parse(inspect.getsource(engine_commands.handle))
        proposal = [node for node in ast.walk(dispatch)
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == 'request_close_app']
        self.assertEqual(len(proposal), 1)
        statement = next(node for node in ast.walk(dispatch) if isinstance(node, ast.Match))
        app_close = [case for case in statement.cases if ast.unparse(case.pattern) == "'app_close'"]
        self.assertEqual(len(app_close), 1)
        self.assertTrue(any(proposal[0] is row for row in ast.walk(app_close[0])))
        effect = [node for node in ast.walk(handle)
                  if isinstance(node, ast.Attribute) and node.attr == 'close_application']
        self.assertEqual(len(effect), 1)
        parent = {}
        for node in ast.walk(handle):
            for child in ast.iter_child_nodes(node):
                parent[child] = node
        gates = []
        cursor = effect[0]
        while cursor is not None:
            if isinstance(cursor, ast.If):
                gates.append(ast.unparse(cursor.test))
            cursor = parent.get(cursor)
        self.assertIn("runtime._session().pending_confirm", gates)
        self.assertIn("brain_entry.pending_answer_owned('pending_confirm')", gates)

    def test_media_rejection_is_not_reported_as_success(self):
        from modules import engine_intents
        from unittest.mock import Mock
        control = SimpleNamespace(media_control=Mock(return_value=False))
        runtime = SimpleNamespace(system_control=control)
        output = engine_intents.dispatch(runtime, 'media_action', {'action': 'next'},
                                         'Sonraki şarkı', 'sonraki şarkı')
        self.assertFalse(output.ok)
        control.media_control.assert_called_once_with('next')

    def test_brightness_native_setter_requires_driver_readback(self):
        from modules import system_control
        from unittest.mock import Mock
        driver = SimpleNamespace(set_brightness=Mock(), get_brightness=Mock(return_value=[70, 70]))
        with patch.dict(sys.modules, {'screen_brightness_control': driver}), \
             patch.object(system_control, '_permission_decision'), \
             patch('modules.pc_contracts.persist'):
            self.assertTrue(system_control.set_brightness(70))
            driver.set_brightness.assert_called_once_with(70)
            driver.get_brightness.return_value = [70, 69]
            self.assertFalse(system_control.set_brightness(70))
            driver.set_brightness.side_effect = OSError('driver failure')
            driver.get_brightness.reset_mock()
            self.assertFalse(system_control.set_brightness(70))
            driver.get_brightness.assert_not_called()


if __name__ == '__main__':
    unittest.main()
