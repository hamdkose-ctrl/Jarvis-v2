"""V63 PC acceptance: read-only evidence, user-confirmed physical tests, no merge or test fabrication."""
from pathlib import Path
import datetime,hashlib,json,os,statistics,subprocess,sys,time
from install import install,atomic
from verify_install import verify_files,HERE

CHECKS=(
 ('quick_chat','Maskot sag tik menusu, hizli mesaj, buyuk pencere kendiliginden acilmadan cevap; ses kapaliyken cevap balonu.'),
 ('voice','Gercek mikrofon/hoparlor; dinleme, agiz senkronu, sus/dur, uzun is sirasinda tekrar konusma.'),
 ('workspace','Sohbet, Dosyalar, Calisma, Gunluk gecisleri; ayni boyut, taslak/ek korunuyor; dosya ve not kaydi.'),
 ('vision','Ekran/kamera ac-kapat, canli onizleme ve alan secimi, PC yardimi.'),
 ('study','Hoca, konu anlatimi, matematik, sinav ve kaynaklar; video gercek oynatimi.'),
 ('agents_settings','Ajanlar hizli aciliyor, gorev durumu/iptal ve 3D ofis; Ayarlar okuma/kayit, yetenek izinleri.'),
 ('phone','Telefon eslestirme ve kamera; gercek baglanti.'),
 ('lifecycle','Pencereleri ac/kapat, tepsi, tekrar baslat, eski merkez normalde acilmiyor; cikista eski maskot kalmiyor.')
)
SOURCE_NAMES=('mascot_live3d','web_window','voice_runtime','screen_capture','team_center','brain_delegate','canonical_scheduler_dispatch','smart_router','specialist_orchestrator','task_workers','canonical_planning_queue','goal_state','canonical_plan_revision','goal_state_compat','phone','phone_pages','agent_model','agent_workspace','mascot_office','mascot_settings','phone_camera')

def git(root,*args):
    try:return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.DEVNULL,timeout=15).decode('utf-8','replace').strip()
    except (OSError,subprocess.SubprocessError):return None

def fingerprint(root,target):
    paths=[root/'modules'/f'{name}.py' for name in SOURCE_NAMES]+[root/'webui/home-console-map.js']
    manifest=json.loads((HERE/'backend/ui_manifest.json').read_text(encoding='utf-8'))
    paths += [target/rel for rel in manifest]+[target/'world-map.js']
    hashes=[hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
    head=git(root,'rev-parse','HEAD');dirty=git(root,'status','--porcelain','--untracked-files=normal')
    return {'git_head':head,'git_dirty':None if dirty is None else bool(dirty),'runtime_sha256':hashlib.sha256('\n'.join(hashes).encode()).hexdigest(),'files':len(hashes)}

def process_samples(target,ps,*,interval=2,count=4):
    # Only identify the managed Electron parent and its descendants; never write command lines.
    target=os.path.normcase(os.path.normpath(str(target)))
    rows=[]
    def roots():
        found=[]
        for p in ps.process_iter(['name','cmdline']):
            try:
                cmd=p.info.get('cmdline') or []
                if (p.info.get('name') or '').casefold()=='electron.exe' and '--jarvis-parent' in cmd and not any(x.startswith('--type=') for x in cmd) and any(os.path.normcase(os.path.normpath(x))==target for x in cmd):found.append(p)
            except (ps.Error,TypeError,ValueError):continue
        return found
    for _ in range(count):
        found=roots();procs={}
        for root in found:
            try:
                for p in [root]+root.children(recursive=True):procs[p.pid]=(p,p.create_time(),sum(p.cpu_times()[:2]))
            except ps.Error:continue
        started=time.monotonic();time.sleep(interval);elapsed=max(.001,time.monotonic()-started)
        rss=cpu=0;observed=0
        for p,created,ticks in procs.values():
            try:
                if p.create_time()!=created:continue
                rss+=p.memory_info().rss;cpu+=max(0,sum(p.cpu_times()[:2])-ticks);observed+=1
            except ps.Error:continue
        after=roots();same=len(found)==len(after)==1 and found[0].pid==after[0].pid
        rows.append({'managed_roots':len(found),'managed_roots_after':len(after),'stable_single_root':same,'processes_observed':observed,'rss_mib_sum':round(rss/1048576,2),'cpu_percent_one_core':round(cpu/elapsed*100,2)})
    return {'samples':rows,'stable_single_root':all(x['stable_single_root'] and x['processes_observed'] for x in rows),'median_rss_mib_sum':round(statistics.median(x['rss_mib_sum'] for x in rows),2),'median_cpu_percent_one_core':round(statistics.median(x['cpu_percent_one_core'] for x in rows),2),'logical_cores':ps.cpu_count(),'note':'Electron agaci RSS toplami; paylasilan bellek iki kez sayilabilir. CPU 100 = bir mantiksal cekirdek. Acilis suresi veya motorun tum RAM/CPU degeri degildir.'}

def outcome(report):
    if report.get('integrity')=='failed' or report.get('unchanged') is False or any(v=='failed' for v in report.get('physical',{}).values()):return 'failed'
    if report.get('idle_sample',{}).get('stable_single_root') is False:return 'failed'
    if report.get('integrity')=='passed' and report.get('unchanged') is True and report.get('idle_sample',{}).get('stable_single_root') is True and all(report.get('physical',{}).get(k)=='passed' for k,_ in CHECKS):return 'user_confirmed_pc_acceptance'
    return 'incomplete'

def watcher(root,local):
    head=git(root,'rev-parse','HEAD');dirty=git(root,'status','--porcelain','--untracked-files=normal')
    try:
        j=json.loads((local/'pc_test_watcher_last.json').read_text(encoding='utf-8'))
        same=bool(head and j.get('sha')==head)
        return {'sha':j.get('sha'),'status':j.get('status'),'validation_exit_code':(j.get('validation') or {}).get('exit_code'),'same_head':same,'clean_tree':dirty=='','same_clean_head_pass':bool(same and dirty=='' and j.get('status')=='passed' and (j.get('validation') or {}).get('exit_code')==0),'usable_for_ui_acceptance':False,'note':'Watcher sonucu ayri kanittir; kurulu Electron paketinin fiziksel kabulunu ispatlamaz.'}
    except (OSError,ValueError,AttributeError):return {'usable_for_ui_acceptance':False,'reason':'PC watcher sonucu okunamadi.'}

def main():
    if sys.platform!='win32':raise ValueError('Bu kabul araci gercek Windows PC icindir.')
    if len(sys.argv)>1:root=Path(sys.argv[1]).resolve()
    else:
        from tkinter import Tk,filedialog
        win=Tk();win.withdraw();selected=filedialog.askdirectory(title='Gercek Jarvis-v2 kaynak klasorunu sec');win.destroy()
        if not selected:raise ValueError('Kaynak klasoru secilmedi.')
        root=Path(selected).resolve()
    try:import psutil
    except ImportError:
        psutil=None
        py=root/'.venv/Scripts/python.exe'
        if py.is_file() and Path(sys.executable).resolve()!=py.resolve():
            return subprocess.call([str(py),str(Path(__file__).resolve()),str(root)])
    local=Path(os.environ['LOCALAPPDATA'])/'Jarvis/pc-acceptance';local.mkdir(parents=True,exist_ok=True)
    target=local.parent/'live3d';out=local/'ui_v63_latest.json'
    report={'schema':'jarvis-ui-v63-pc-acceptance','started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'integrity':'incomplete','physical':{},'windows_ci':'not_checked','merge_authorized':False,'evidence_kind':'local_install_and_user_confirmed_physical_tests'}
    def save():
        report['status']=outcome(report);atomic(out,(json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    save()
    try:
        install(root,verify_only=True);verify_files(target);report['integrity']='passed';report['before']=fingerprint(root,target);save()
        print('\nJARVIS normal baslatilmis ve maskot gorunur olsun. Tum arac pencerelerini kapatip maskotu bosta birakin.')
        input('Hazir olunca Enter: ')
        if psutil is None:
            report['idle_sample']={'reason':'psutil mevcut degil; olcum yapilmadi.'}
        else:
            print('8 saniye boyunca bosta maskot surecleri olculuyor...');report['idle_sample']=process_samples(target,psutil)
        save()
        print('\nHer grubu gercekten deneyin. E=hepsi basarili, H=en az bir hata, A=atla/denenmedi.')
        for key,description in CHECKS:
            print('\n'+description)
            while True:
                answer=input('[E/H/A]: ').strip().casefold()
                if answer in ('e','h','a'):break
            report['physical'][key]={'e':'passed','h':'failed','a':'not_tested'}[answer];save()
        report['after']=fingerprint(root,target);report['unchanged']=report['before']==report['after'];report['pc_watcher']=watcher(root,local)
    except (EOFError,KeyboardInterrupt):report['interrupted']=True
    except Exception as exc:
        if report['integrity']!='passed':report['integrity']='failed'
        report['error_type']=type(exc).__name__;print('Kabul durdu:',exc)
    finally:
        report['finished_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat();save();print('\nSONUC:',report['status'],'\nRAPOR:',out)
    return 0 if report['status']=='user_confirmed_pc_acceptance' else 1

if __name__=='__main__':
    try:sys.exit(main())
    except Exception as exc:print('KABUL BASLATILAMADI:',exc);sys.exit(1)
