"""Regression checks for common self-recovery policy. No live model, network or account calls."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from modules import goal_executor as goals


class GoalSelfRecoveryTests(unittest.TestCase):
    def test_public_source_selection_is_not_a_user_only_question(self):
        request='Son 7 gündeki Türkiye yapay zekâ gelişmelerini araştır ve raporu kaydet'
        self.assertTrue(goals._self_resolvable_question('Başka bir resmi haber veya akademik yayın kaynağı adı verin.',request))
        self.assertTrue(goals._self_resolvable_question('Eksik somut bilgi',request))
        self.assertFalse(goals._self_resolvable_question('Hangi kişiye göndermemi istiyorsun?',request))
        self.assertFalse(goals._self_resolvable_question('Bu dış gönderime izin veriyor musun?',request))

    def test_internal_planner_recovery_hints_do_not_leak_to_user(self):
        job={
            'request':'Türkiye yapay zekâ haberlerini araştır ve raporu dosyaya kaydet',
            'state':'paused','goals':[],
            'steps':[
                {'id':'s1','tool':'research','state':'failed','input':{},'depends':[]},
                {'id':'s2','tool':'research','state':'failed','input':{},'depends':[]},
                {'id':'s3','tool':'research','state':'failed','input':{},'depends':[]},
            ],
            'outputs':{
                's1':{'state':'failed','text':'Haber istenen tarih aralığının dışında; daha yeni kaynak seç.'},
                's2':{'state':'failed','text':'Bu adres haber dizini; data.headlines ile tekil haber bağlantısı seç.'},
                's3':{'state':'failed','text':'Bu haber adresi kayıtlı known_news_sources içinden gelmedi; URL yolu uydurma.'},
            },
            'feedback':['data operation=sources ve known_news_sources adresleriyle headlines kullan; URL yolu uydurma.'],
            'blocker':'Mevcut sonuçlar korundu; Jarvis başka doğrulanmış kaynakları kendi araçlarıyla denedi.',
        }
        text=goals.render(job)
        self.assertIn('Mevcut sonuçlar korundu',text)
        self.assertNotIn('data.headlines',text)
        self.assertNotIn('known_news_sources',text)
        self.assertNotIn('URL yolu uydurma',text)
        self.assertNotIn('daha yeni kaynak seç',text)

if __name__=='__main__':
    unittest.main()
