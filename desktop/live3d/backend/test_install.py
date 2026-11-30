"""Test source patch behavior on the exact relevant source fragments; no installed checkout mutated."""
import unittest,tempfile,hashlib,json,threading
from pathlib import Path
from types import SimpleNamespace
from patch_fixture import patch_team,patch_brain,prepared,blob

TEAM='''def _validate(members):
    result=[]
    for item in members:
        if not isinstance(item,dict) or not {'id','name','tags','tools'}.issubset(item) or set(item)-{'id','name','tags','tools','enabled'}:
            raise ValueError('Uzman alanları id, name, tags ve tools olmalı.')
        entry={'id':item['id'],'name':item['name'].strip(),'tags':[t.strip() for t in item['tags']],'tools':list(item['tools'])}
        if 'enabled' in item:
            entry['enabled']=item['enabled']
        result.append(entry)
    return result

def save_members(owner, entries, expected_revision=None):
    with _LOCK:
        path = _path(owner)
        if expected_revision is not None and revision(members(owner))!=expected_revision:
            raise ValueError('Uzman dizini başka işlemde değişmiş; yenileyip tekrar kaydet.')
        entries = _validate(entries)
        path.parent.mkdir(parents=True,exist_ok=True)
        release_guard.atomic(path,json.dumps(entries,ensure_ascii=False).encode('utf-8'))
    return entries
'''
BRAIN='''def plan(owner, request):
    members=team_center.members(owner)
    public=[{'id':m['id'],'name':m['name'],'tags':m['tags'],'tools':m['tools']} for m in members if m.get('enabled',True)]
    return public

def catalog(owner):
    return [{'id':m['id'],'name':m['name'],'tools':m['tools'],'tags':m['tags']}
            for m in team_center.members(owner) if m.get('enabled',True)]
'''
class PatchTests(unittest.TestCase):
    def test_reverse_and_modified_source_rejection(self):
        for name,src,transform in [('team_center.py',TEAM,patch_team),('brain_delegate.py',BRAIN,patch_brain)]:
            patched=transform(src);self.assertEqual(transform(patched,reverse=True),src)
            with tempfile.TemporaryDirectory() as d:
                path=Path(d)/name;path.write_text(src,encoding='utf-8');old,new=prepared(path,blob(src.encode()),transform,'OFFICE_V40_DESCRIPTION');self.assertNotEqual(old,new)
                path.write_bytes(new);self.assertEqual(prepared(path,blob(src.encode()),transform,'OFFICE_V40_DESCRIPTION'),(new,new))
                path.write_bytes(new+b'\n# unrelated change\n')
                with self.assertRaises(ValueError):prepared(path,blob(src.encode()),transform,'OFFICE_V40_DESCRIPTION')
    def test_description_persists_and_flows_to_catalog(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'alice.json';base={'id':'research','name':'Araştırma','tags':['kaynak'],'tools':['research']}
            ns={'_LOCK':threading.RLock(),'_path':lambda owner:path,'json':json,'release_guard':SimpleNamespace(atomic=lambda p,b:p.write_bytes(b)),'members':lambda owner:json.loads(path.read_text()) if path.exists() else [base], 'revision':lambda rows:hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()}
            exec(patch_team(TEAM),ns);save=ns['save_members'];members=ns['members'];rev=ns['revision']
            stored=save('alice',[{**base,'description':' Kaynaklı rapor yaz. '}],rev(members('alice')))
            self.assertEqual(stored[0]['description'],'Kaynaklı rapor yaz.')
            with self.assertRaises(ValueError):save('alice',[{**base,'description':5}],rev(stored))
            with self.assertRaises(ValueError):save('alice',[{**base,'description':'x'*1001}],rev(stored))
            stored=save('alice',[{**base,'name':'Yeni isim'}],rev(stored))
            self.assertEqual(stored[0]['description'],'Kaynaklı rapor yaz.')
            planner={'team_center':SimpleNamespace(members=members)};exec(patch_brain(BRAIN),planner)
            self.assertEqual(planner['catalog']('alice')[0]['description'],'Kaynaklı rapor yaz.')
            self.assertEqual(planner['plan']('alice','hedef')[0]['description'],'Kaynaklı rapor yaz.')
            with self.assertRaises(ValueError):save('alice',[base],'stale')
            stored=save('alice',[{**base,'description':'','enabled':False}],rev(stored));self.assertEqual(stored[0]['description'],'');self.assertEqual(planner['catalog']('alice'),[])
    def test_map_copy_preserves_source_and_validates_identity(self):
        from unittest.mock import patch
        from patch_fixture import prepare_world_map,atomic
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'webui').mkdir();src=root/'webui'/'home-console-map.js';target=root/'world-map.js'
            data=b'window.JarvisHomeMap={mount(){}};\n';src.write_bytes(data)
            with patch('patch_fixture.WORLD_MAP_BASE',blob(data)):
                old,new=prepare_world_map(root,target);self.assertIsNone(old);self.assertEqual(new,data);atomic(target,new)
                self.assertEqual(prepare_world_map(root,target),(data,data));self.assertEqual(src.read_bytes(),data)
                src.write_bytes(data+b'// unexpected')
                with self.assertRaises(ValueError):prepare_world_map(root,target)
                self.assertEqual(target.read_bytes(),data)
if __name__=='__main__':unittest.main(verbosity=2)
