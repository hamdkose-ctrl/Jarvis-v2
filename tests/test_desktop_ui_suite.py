"""Mandatory desktop checks against the checkout. Each historical fixture gets a separate process."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
UI=ROOT/'desktop/live3d'
BACKEND=UI/'backend'
PYTHON_CASES=('acceptance','agent_model','camera_transport','canonical_view','caption','chat','check_deps','daily','direct','files','install','legacy_tools','native_surface','office','phone','settings','settings_advanced','settings_personal','silent_caption','study','workspace')
JS_CASES=('garment-skin.mjs','mascot-layout.cjs','workspace-room.cjs','surface-switch.cjs','coach.cjs','design-system.cjs','bubble.cjs','camera.cjs','chat.cjs','compact-ui.cjs','context.cjs','daily.cjs','drop.cjs','face.mjs','files.cjs','final-lifecycle.cjs','math.cjs','motion.mjs','native-route.cjs','office-download.cjs','office-live.cjs','office-poll.cjs','office-state.mjs','office.cjs','parent.cjs','performance.mjs','phone-panel.cjs','phone.cjs','protocol.cjs','settings.cjs','study.cjs','unified-workspace.cjs')

class DesktopSuite(unittest.TestCase):
    def run_case(self,command,cwd):
        with tempfile.TemporaryDirectory(prefix='jarvis-ui-test-') as data:
            env=dict(os.environ,JARVIS_DATA_DIR=data,PYTHONUTF8='1',PYTHONIOENCODING='utf-8')
            env.pop('JARVIS_BOOT_MARKERS',None);env.pop('JARVIS_BOOT_ID',None)
            result=subprocess.run(command,cwd=cwd,env=env,capture_output=True,encoding='utf-8',errors='replace',timeout=90)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        return result.stdout+result.stderr

    def test_python_desktop_cases(self):
        # Existing isolated contract tests intentionally mock modules. Never import them
        # into the engine's unittest interpreter; bare helper imports resolve to production.
        bootstrap="import runpy,sys; from pathlib import Path; p=Path(sys.argv[1]); sys.path.insert(0,str(p.parent)); sys.path.insert(0,str(Path.cwd())); sys.path.append(str(Path.cwd()/'modules')); sys.argv=[str(p)]; runpy.run_path(str(p),run_name='__main__')"
        for name in PYTHON_CASES:
            with self.subTest(case=name):
                path=BACKEND/f'test_{name}.py'
                self.assertTrue(path.is_file(),str(path))
                output=self.run_case([sys.executable,'-X','utf8','-c',bootstrap,str(path)],ROOT)
                self.assertRegex(output,r'Ran [1-9][0-9]* tests?')

    def test_javascript_desktop_cases(self):
        node=shutil.which('node')
        if not node:
            candidate=Path(os.environ.get('CODEX_PRIMARY_RUNTIME_NODE') or Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe')
            node=str(candidate) if candidate.is_file() else None
        self.assertIsNotNone(node,'Node.js required for desktop validation')
        for name in JS_CASES:
            with self.subTest(case=name):
                path=UI/f'test-{name}'
                self.assertTrue(path.is_file(),str(path))
                self.run_case([node,str(path)],UI)

    def test_real_checkout_payload_and_no_source_patcher(self):
        from desktop.live3d.backend.deploy_ui import payload,deploy
        from modules import mascot_live3d,mascot_office,mascot_settings,agent_model,agent_workspace,phone_camera
        self.assertTrue(callable(mascot_live3d.start))
        self.assertTrue(callable(mascot_office.OfficeRequests))
        self.assertFalse((BACKEND/'install.py').exists())
        for module in (mascot_office,mascot_settings,agent_model,agent_workspace,phone_camera):
            self.assertEqual(Path(module.__file__).resolve().parent,ROOT/'modules')
            self.assertFalse((BACKEND/Path(module.__file__).name).exists())
        files=payload(map_required=True)
        self.assertEqual(files['world-map.js'],(ROOT/'webui/home-console-map.js').read_bytes())
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)
            self.assertEqual(deploy(target),len(files))
            self.assertEqual(deploy(target),0)
            self.assertFalse((target/'backend').exists())

if __name__=='__main__':unittest.main()
