import sys
import unittest
from pathlib import Path
from urllib.error import HTTPError
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/personal-tech-weekly/scripts'))
import demand as D
from report import FIELDS,CHECKS

DAY='2026-12-24'
def fixture(i=1):
    name='demo/repo'+str(i)
    return dict(full_name=name,html_url='https://github.com/'+name,private=False,
        archived=False,fork=False,stargazers_count=2000,verified=True,topic='sheet' if i%2 else 'install',
        family='action-'+str(i),commit='a'*40,checked=DAY,pushed_at=DAY,lines=[1,20],
        verified_topics=['sheet' if i%2 else 'install'],review=dict.fromkeys(CHECKS,'ok'),
        rates=dict.fromkeys(D.COLUMNS['practice'].keys()-{'heat'},4),
        title='示例',license='MIT',license_path='LICENSE',cost='低',priority='先观察',
        **{'try':'示例'},**dict.fromkeys(FIELDS,'示例'*32))


class TestDemand(unittest.TestCase):
    def test_consent_and_vocabulary(self):
        calls=[]
        for data in (['sheet','private-name'],['sheet/abc'],[],['sheet']*5):
            with self.assertRaises(ValueError):D.search(data,consent=True,get=calls.append)
        with self.assertRaises(PermissionError):D.search(['sheet'],get=calls.append)
        self.assertEqual(calls,[])

    def test_queue(self):
        calls=[]
        def fetch(url):
            calls.append(url)
            return {'items':[fixture(),dict(fixture(2),private=True),dict(fixture(3),archived=True),
                dict(fixture(4),fork=True),dict(fixture(5),html_url='other')]}
        p=D.search(['install','sheet'],consent=True,get=fetch)
        self.assertEqual(len(p['items']),1)
        self.assertEqual(p['items'][0]['topics'],['install','sheet'])
        self.assertEqual(len(calls),6)
        self.assertTrue(all(u.startswith('https://api.github.com/search/repositories?') for u in calls))

    def test_stop_and_preserve(self):
        def pages(url):
            if 'q=excel+' in url:return {'items':[fixture()]}
            raise HTTPError(url,403,'denied',{},None)
        p=D.search(['sheet'],consent=True,get=pages)
        self.assertEqual((p['errors'],len(p['items']),p['requests']),(['403'],1,2))

    def test_diversity_and_exclusions(self):
        rows=[fixture(i) for i in range(14)]
        out=D.select(['sheet','install'],rows,seen=[('DEMO/REPO0','action-1')],checked=DAY)
        self.assertEqual(len(out),8)
        self.assertEqual([x['topic'] for x in out],['sheet','install']*4)
        self.assertFalse(any(x['full_name']=='demo/repo0' or x['family']=='action-1' for x in out))

    def test_no_padding(self):
        x=fixture()
        x['rates']['fit']=3
        rows=[x,dict(fixture(3),verified=False),dict(fixture(5),stargazers_count=500),
            dict(fixture(7),review={}),fixture(2)]
        self.assertFalse(D.select(['sheet'],rows,seen=[],checked=DAY))
        self.assertEqual(len(D.select(['sheet'],rows+[fixture(11),dict(fixture(13),family='action-11')],
            seen=[],checked=DAY)),1)

    def test_full_render(self):
        rows=[fixture(i) for i in range(8)]
        for i,r in enumerate(rows):
            r['image']=dict(repo=r['full_name'],path='demo.gif',commit=('b' if i==1 else 'a')*40,
                mode='embed',score=88,bytes=120,caption='demo',license='LICENSE')
        args=dict(seen=[],checked=DAY,lead='demo',issue='2026-12-21',origin='demo',incomplete=True)
        result=D.render(['install','sheet'],rows,**args)
        self.assertEqual(result['count'],8)
        self.assertEqual(result['markdown'].count('!['),7)
        self.assertIn('部分检索未完成',result['markdown'])
        self.assertEqual(D.render(['sheet'],[],**args)['status'],'no-qualified')

    def test_source_and_no_signal(self):
        empty=dict(status='no-signal',signals=[dict(coverage='partial',codes=[])])
        self.assertEqual(D.resolve(history=empty),{'status':'no-signal'})
        self.assertEqual(D.resolve(history=empty,direct=['sheet'])['origin'],'direct')
        for state in ['ambiguous','spent','stopped']:
            with self.assertRaises(ValueError):D.resolve(history={'status':state},direct=['sheet'])
        matched=dict(status='matched',signals=[dict(coverage='complete',codes=['install'])])
        self.assertEqual(D.resolve(history=matched)['origin'],'history')
        self.assertEqual(D.resolve(history=matched,direct=['sheet'])['origin'],'mixed')

    def test_pipeline(self):
        import subprocess,json,shutil
        if not shutil.which('node'):self.skipTest('node required')
        mod=Path(__file__).resolve().parents[1]/'skills/codex-progress-review/scripts/topics.cjs'
        js="""const {topics}=require(process.argv[1]);
const codes=topics([{role:'user',text:'我需要清洗 Excel。'}]);
console.log(JSON.stringify({status:'matched',signals:[{codes,coverage:'complete'}]}));"""
        history=json.loads(subprocess.check_output(['node','-e',js,str(mod)]))
        plan=D.resolve(history=history)
        self.assertEqual(plan['topics'],['clean'])
        x=dict(fixture(1),topic='clean',verified_topics=['clean'])
        pool=D.search(plan['topics'],consent=True,get=lambda url:dict(items=[x]))
        opts=dict(plan=plan,pool=pool,seen=[],checked=DAY,issue='2026-12-21',lead='demo')
        packet=D.preview(**opts,reviews=[x])
        self.assertIn('授权会话',packet['markdown'])
        self.assertEqual(packet['count'],1)
        with self.assertRaises(ValueError):D.preview(**opts,reviews=[fixture(3)])
        self.assertEqual(D.preview(**opts,reviews=[dict(x,verified_topics=['install'])])['count'],0)


    def test_real_size_readonly_cards(self):
        from unittest.mock import patch
        rows=[fixture(i) for i in range(8)]
        for r in rows:
            r['priority']='先观察。等待核对兼容性。'
            r['try']='只测试示例工作表'
        packet=D.render(['sheet','install'],rows,seen=[],checked=DAY,issue='2026-12-21',lead='demo',origin='demo')
        with patch('edition_store.read',side_effect=AssertionError),patch('demand.fetch',side_effect=AssertionError):
            for r in packet['ref']['rows'][5:]:
                args=dict(issue='2026-12-21',code=r['id'],repo=r['repo'],today=DAY)
                for action in ('expand','assess','test'):
                    c=D.card(packet,action=action,**args)
                    self.assertIn('只测试示例工作表',c['markdown'])
                    self.assertFalse(c['executed'] or c['written'])
                    if action=='assess':self.assertEqual(c['status'],'blocked')
                for change in [dict(issue='2026-12-14'),dict(repo='other/repo'),dict(code='P09')]:
                    with self.assertRaises(ValueError):D.card(packet,action='expand',**{**args,**change})
                with self.assertRaises(ValueError):D.card(packet,action='install',**args)

    def test_transport_stop_without_echo(self):
        from ssl import SSLError
        from urllib.error import URLError
        for err,key in [(TimeoutError(),'timeout'),(SSLError(),'tls'),
                        (URLError('Tunnel connection failed: secret.example'),'proxy'),
                        (HTTPError('private',429,'unused',{},None),'429')]:
            def fail(url):raise err
            pool=D.search(['sheet'],consent=True,get=fail)
            self.assertEqual(pool,dict(items=[],requests=1,errors=[key]))
            x=fixture()
            args=dict(plan=D.resolve(direct=['sheet']),reviews=[x],seen=[],issue='2026-12-21',lead='demo',checked=DAY)
            self.assertEqual(D.preview(**args,pool=pool,additions=[x])['status'],'collection-failed')
            self.assertEqual(D.preview(**args,pool=dict(items=[],errors=[]))['status'],'no-candidates')

    def test_only_selected_topics_count_for_provenance(self):
        hist=dict(status='matched',signals=[dict(coverage='partial',codes=['install'])])
        plan=D.resolve(history=hist,direct=['sheet'])
        x,y=fixture(1),fixture(2)
        batch=D.search(plan['topics'],consent=True,get=lambda url:dict(items=[x,y]))
        args=dict(plan=plan,pool=batch,seen=[],checked=DAY,issue='2026-12-21',lead='demo')
        for rows,origin in [([x],'direct'),([y],'history'),([x,y],'mixed')]:
            packet=D.preview(**args,reviews=rows)
            self.assertEqual(packet['origin'],origin)
            self.assertEqual('会话材料不完整' in packet['markdown'],origin!='direct')
        z=dict(x,verified_topics='sheet')
        self.assertEqual(D.preview(**args,reviews=[z])['status'],'no-qualified')


    def test_public_source_failure_is_not_empty_selection(self):
        import budget,ranking,subprocess
        for text,key in [('HTTP Error 429','rate'),('HTTP Error 403','access'),
                         ('Tunnel connection failed','proxy'),('CERTIFICATE_VERIFY_FAILED','tls')]:
            err=subprocess.CalledProcessError(1,'mock',stderr=text)
            self.assertEqual(budget.category(err),key)
        with self.assertRaises(ValueError):
            ranking.merge({},D.date.fromisoformat(DAY))

