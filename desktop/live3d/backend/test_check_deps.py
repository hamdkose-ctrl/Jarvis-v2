import json
import tempfile
import unittest
from pathlib import Path
from check_deps import issues, repair, REQUIRED, install_dependencies
from unittest.mock import patch

class DepsTests(unittest.TestCase):
    def test_partial_install_repair_preserves_healthy_and_user_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            versions = {'electron': '45.5.0', 'three': '0.169.0'}
            for name, paths in REQUIRED.items():
                p = root / 'node_modules' / name
                p.mkdir(parents=True)
                (p / 'package.json').write_text(json.dumps({'version': versions[name]}))
                for rel in paths:
                    f = p / rel
                    f.parent.mkdir(parents=True)
                    f.write_bytes(b'data')
            (root / 'settings.json').write_text('keep')
            self.assertEqual(issues(root, versions), {})
            (root / 'node_modules/electron/dist/electron.exe').unlink()
            broken = issues(root, versions)
            self.assertEqual(list(broken), ['electron'])
            repair(root, broken)
            self.assertFalse((root / 'node_modules/electron').exists())
            self.assertTrue((root / 'node_modules/three/build/three.module.js').is_file())
            self.assertEqual((root / 'settings.json').read_text(), 'keep')
    def test_zero_size_three_and_wrong_version(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); p=root/'node_modules/three';(p/'build').mkdir(parents=True)
            (p/'package.json').write_text('{"version":"wrong"}')
            (p/'build/three.module.js').touch()
            result=issues(root, {'electron':'45.5.0','three':'0.169.0'})
            self.assertEqual(len(result['three']), 2)
    def test_link_is_not_removed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'node_modules').mkdir();outside=root/'outside';outside.mkdir()
            (outside/'keep').touch()
            try:
                (root/'node_modules/electron').symlink_to(outside, target_is_directory=True)
            except OSError as exc:
                self.skipTest(f'Symlink creation unavailable: {exc}')
            with self.assertRaises(ValueError):repair(root,{'electron':['missing']})
            self.assertTrue((outside/'keep').exists())
    def test_installs_missing_binary_without_reinstalling_healthy_packages(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); versions={'electron':'45.5.0','three':'0.169.0'}
            (root/'package.json').write_text(json.dumps({'dependencies':versions}))
            for name, paths in REQUIRED.items():
                p=root/'node_modules'/name;p.mkdir(parents=True)
                (p/'package.json').write_text(json.dumps({'version':versions[name]}))
                for rel in paths:
                    if name=='electron':continue
                    f=p/rel;f.parent.mkdir(parents=True);f.write_bytes(b'healthy')
            script=root/'node_modules/electron/install.js';script.write_text('// fixture')
            exe=root/'node_modules/electron/dist/electron.exe'
            def install(args, **kwargs):
                self.assertEqual(args,['node',str(script)])
                exe.parent.mkdir(parents=True);exe.write_bytes(b'binary')
            with patch('check_deps.shutil.which',side_effect=lambda name:name), patch('check_deps.subprocess.run',side_effect=install) as run:
                install_dependencies(root)
                self.assertEqual(run.call_count,1)
                install_dependencies(root)
                self.assertEqual(run.call_count,1)
            self.assertEqual(issues(root,versions),{})
            self.assertEqual((root/'node_modules/three/build/three.module.js').read_bytes(),b'healthy')

if __name__=='__main__':unittest.main(verbosity=2)

