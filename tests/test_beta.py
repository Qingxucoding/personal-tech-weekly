"""Synthetic release checks, no external services, installed skills or real user data."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
NAME = 'personal-tech-weekly'
REVIEW = 'codex-progress-review'
SCRIPTS = ROOT/'skills'/NAME/'scripts'
sys.path[:0] = [str(ROOT), str(SCRIPTS)]
import build
import manage as M
import editions as E
import edition_store as S
import edition_demo
import practice_card
import manual
import sample
import weekly as W


class Sandbox(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        original = Path.cwd()
        self.addCleanup(os.chdir, original)
        os.chdir(tmp.name)
        self.target = Path(tmp.name)/'临时 skills'
        self.target.mkdir()

    def run_cli(self, *args, ok=True, data=b''):
        p = subprocess.run([sys.executable, '-B', *args], input=data, capture_output=True,
                           timeout=25, env={**os.environ, 'PYTHONUTF8':'1'})
        self.assertEqual(p.returncode==0, ok, p.stderr.decode('utf8','replace'))
        return p.stdout.decode('utf8'), p.stderr.decode('utf8')

    def action(self, name):
        return M.manage(name, self.target, True)


class Distribution(Sandbox):
    def test_dry_run_and_unmanaged(self):
        M.manage('install', self.target)
        self.assertEqual(list(self.target.iterdir()), [])
        (self.target/REVIEW).mkdir()
        for action in ('install','upgrade','uninstall'):
            with self.assertRaises(ValueError):
                self.action(action)
        self.assertFalse((self.target/NAME).exists())

    def test_upgrade_verify_remove(self):
        sentinel = self.target/'other'
        sentinel.write_bytes(b'untouched')
        self.action('install')
        self.action('verify')
        for name in M.FILES:
            marker = self.target/name/M.MARK
            doc = json.loads(marker.read_text())
            doc['version'] = 'older-test'
            marker.write_text(json.dumps(doc))
        with self.assertRaises(ValueError):
            self.action('verify')
        self.action('upgrade')
        self.action('verify')
        self.action('uninstall')
        self.assertEqual(list(self.target.iterdir()), [sentinel])
        self.assertEqual(sentinel.read_bytes(), b'untouched')

    def test_refuse_changes_and_extra_files(self):
        self.action('install')
        extra = self.target/REVIEW/'unexpected'
        extra.write_bytes(b'local')
        with self.assertRaises(ValueError):
            self.action('upgrade')
        extra.unlink()
        changed = self.target/NAME/'SKILL.md'
        changed.write_bytes(b'local')
        for action in ('upgrade','uninstall','verify'):
            with self.assertRaises(ValueError):
                self.action(action)
        self.assertEqual(changed.read_bytes(), b'local')

    def test_reject_hardlink_and_lock(self):
        self.action('install')
        link = Path('copy')
        os.link(self.target/NAME/'SKILL.md', link)
        with self.assertRaises(ValueError):
            self.action('uninstall')
        link.unlink()
        with M.lock(self.target), self.assertRaises(FileExistsError):
            self.action('upgrade')
        self.action('verify')

    def test_redirect(self):
        link = Path('redirect')
        try:
            link.symlink_to(self.target,target_is_directory=True)
        except OSError:
            if os.name != 'nt':
                raise
            subprocess.run(['cmd.exe','/d','/c','mklink','/J',str(link),str(self.target)],
                           capture_output=True,check=True)
        try:
            with self.assertRaises(ValueError):
                M.manage('install',link,True)
            self.assertEqual(list(self.target.iterdir()),[])
        finally:
            if link.is_symlink():
                link.unlink()
            else:
                link.rmdir()

    def test_second_skill_failure_rolls_back(self):
        self.action('install')
        original = Path.rename
        def fail(path, target):
            if path.parent.name=='new' and path.name==REVIEW:
                raise OSError('simulated')
            return original(path, target)
        with patch.object(Path,'rename',fail), self.assertRaises(OSError):
            self.action('upgrade')
        self.action('verify')
        self.assertEqual(set(p.name for p in self.target.iterdir()), set(M.FILES))

    def test_zip_independent_install_and_reproducibility(self):
        data = build.archive()
        self.assertEqual(data, build.archive())
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for n in z.namelist():
                self.assertTrue(n.startswith(build.NAME+'/'))
                self.assertFalse(set(Path(n).parts)&{'.git','..','data','__pycache__','host.cjs','desktop.cjs'})
            z.extractall('包')
        repo = Path('包')/build.NAME
        cmd = [repo/'manage.py','install','--target',self.target,'--apply']
        self.run_cli(*cmd)
        self.action('verify')
        self.assertEqual(repo.resolve().parent, (Path.cwd()/'包').resolve())
        repo.rename(repo.with_name('detached'))
        entry = self.target/NAME/'scripts'
        md, _ = self.run_cli(entry/'editions.py','demo')
        self.assertEqual(md.count('离线样例'),2)
        self.assertEqual(md.count('### '),8)
        if shutil.which('node'):
            out,_ = self.run_cli(entry/'manual.py','--demo')
            self.assertEqual(json.loads(out)['status'],'review-pending')
        self.action('uninstall')

    def test_checksums_and_no_overwrite(self):
        path = Path('dist')
        expected = build.build(path)
        output = path/(build.NAME+'.zip')
        self.assertEqual(hashlib.sha256(output.read_bytes()).hexdigest(),expected)
        self.assertEqual(build.build(path),expected)
        output.write_bytes(b'keep')
        with self.assertRaises(ValueError):
            build.build(path)
        self.assertEqual(output.read_bytes(),b'keep')


class Runtime(Sandbox):
    def plan(self, practice=True, seen=(), evidence=False):
        args = argparse.Namespace(date=sample.DATE,edition='practice' if practice else 'base',
            pool=practice,evidence=evidence,items=8,gems=5,seen=seen)
        calls=[]
        def fake(cmd):
            self.assertEqual(Path(cmd[2]).parent,SCRIPTS)
            calls.append(cmd)
            return json.dumps(sample.packets()[cmd[-1]])
        with patch.object(W,'today'), patch.object(W,'run',side_effect=fake), \
                patch('evidence.collect',return_value={}) as docs:
            result = E.prepare(args)
        self.assertEqual([cmd[-1] for cmd in calls], ['weekly','new','active'])
        self.assertEqual(docs.call_count,int(evidence))
        return result

    def test_base_heat_survives_json_number_normalization(self):
        packets=sample.packets()
        packets['active']['items'][0].update(full_name='example/fixture',
            html_url='https://github.com/example/fixture',stargazers_count=9999)
        with patch.object(sample,'packets',return_value=packets):
            plan=self.plan(False)
        row=next(r for r in plan['items'] if r['full_name']=='example/fixture')
        self.assertEqual(row['heat'],2)
        raw=json.dumps(plan)
        normalized=json.loads(raw,parse_float=lambda s:int(float(s)) if float(s).is_integer() else float(s))
        W.verify_draft(normalized)
        normalized['items'][0]['stargazers_count']+=1
        with self.assertRaises(ValueError):
            W.verify_draft(normalized)

    def test_displayed_actions_reference_current_edition(self):
        for practice in (False,True):
            plan=edition_demo.fixture(practice,[])
            md,index=E.render(plan)
            footer=md.split('---')[-1]
            self.assertIn(index[0]['id'],footer)
            self.assertNotIn('A01' if practice else 'P01',footer)
            if practice:
                self.assertNotIn('收藏',footer)

    def test_application_scenes_in_both_editions(self):
        for practice in (False,True):
            md,index=E.render(edition_demo.fixture(practice,[]))
            self.assertEqual(md.count('**应用场景**'),sum(r['id'][0]!='C' for r in index))
            self.assertNotIn('何时值得试',md)

    def test_editorial_length_limits(self):
        for name,limit in [('viz/axis',600),('bridge/tools',320),('bench/meter',500)]:
            plan=edition_demo.fixture(name=='bench/meter',[])
            note=plan['edit']['entries'][name]
            size,extra=divmod(limit,6)
            for i,k in enumerate(('use','features','difference','scene','why','caveat')):
                note[k]='文'*(size+(i<extra))
            E.render(plan)
            note['features']+='字'
            with self.assertRaises(ValueError):
                E.render(plan)
        plan=edition_demo.fixture(False,[])
        gem=plan['edit']['entries']['paper/reader']
        gem['brief']='文'*150
        E.render(plan)
        gem['brief']+='字'
        with self.assertRaises(ValueError):
            E.render(plan)

    def test_cards_keep_summary_until_scene_is_known(self):
        plan=edition_demo.fixture(False,[])
        for action in ('expand','assess'):
            data=dict(issue=plan['issue'],id='A01',repo='viz/axis',source='preview',
                      ref=plan,action=action)
            for task in (None,'未核实','论文再版时统一整组插图的字号。'):
                if task:
                    data['facts']=dict(repo=data['repo'],checked=plan['date'],source='readme',
                                       reference='合成说明',task=task)
                card=practice_card.build(data,plan['date'],E.resolve_project)
                self.assertEqual(card['status'],'incomplete')
                self.assertIn('**原稿限制**',card['markdown'])
                self.assertEqual('**原周报摘要**' in card['markdown'],'task' in card['missing'])
                if 'task' not in card['missing']:
                    self.assertIn('**应用场景**　'+task,card['markdown'])

    def test_unclassified_projects_have_a_precise_quota_reason(self):
        reviews=[dict(name='test/'+str(i),family='test-'+str(i),score=85-i,
                      domain='其他',agent=False,low=False,featured=True) for i in range(3)]
        with patch('edition_rank.evaluate',return_value=reviews):
            rows=E.choose(edition_demo.fixture(False,[]))['rows']
        self.assertEqual(rows[-1]['id'],'C01')
        self.assertIn('未分类',rows[-1]['reason'])

    def test_public_collector_paths_and_output(self):
        p=self.plan(False)
        W.verify_draft(p)
        self.assertTrue(p['items'])
        self.assertFalse(p['personal'] or p['session'])
        out,_=self.run_cli(SCRIPTS/'search_public.py','--date',sample.DATE,'--url-only')
        self.assertTrue(out.startswith('https://api.github.com/search/repositories?'))
        self.assertNotIn('topic',out)
        self.assertTrue((SCRIPTS/'fetch_trending.py').is_file())

    def test_snapshot_dedup_and_integrity(self):
        p=self.plan(seen=['viz/axis:charting'])
        self.assertNotIn('viz/axis',[r['full_name'] for r in p['catalog']])
        self.assertFalse(any(r['cluster']=='charting' for r in p['catalog']))
        self.assertTrue(p.pop('prior'))
        with self.assertRaises(ValueError):
            W.verify_draft(p)
        p['items']=p.pop('catalog')[:1]
        W.verify_draft(p)
        p['items'][0]['heat']=999
        with self.assertRaises(ValueError):
            W.verify_draft(p)

    def test_no_evidence_no_recommendation(self):
        p=self.plan(evidence=True)
        p['items']=p.pop('catalog')[:1]
        self.assertEqual(E.choose(p)['reason'],'review-pending')
        r=p['items'][0]
        p['edit']['reviews'][r['full_name']]=dict(verified=True,docs='ok',maintenance='ok',usability='ok')
        self.assertEqual(E.choose(p)['reason'],'no-qualified')
        with self.assertRaises(ValueError):
            E.render(p)

    def test_old_private_flags_not_available(self):
        out,err=self.run_cli(SCRIPTS/'manual.py','--offline','PRIVATE_TEST',ok=False)
        self.assertNotIn('PRIVATE_TEST',out+err)
        for flag in ('--personal','--session','--target','--focus'):
            self.run_cli(SCRIPTS/'editions.py','plan','--date',sample.DATE,'--edition','base',flag,ok=False)

    def image(self, name, **changes):
        return dict(dict(repo=name,commit='a'*40,path='docs/demo.png',score=85,
                         caption='检查模型载入和生成阶段的显存占用曲线。',bytes=2048,
                         mode='embed',license='LICENSE'),**changes)

    def test_illustrated_editions_no_reranking_or_summary_change(self):
        for practice in (False,True):
            plan=edition_demo.fixture(practice,[])
            original,index=E.render(plan)
            rank=E.choose(plan)
            for item in index:
                name=item['repo']
                plan['edit']['entries'][name]['image']=self.image(name,path='demo.gif')
            md,new_index=E.render(plan)
            self.assertEqual(rank,E.choose(plan))
            self.assertEqual(index,new_index)
            self.assertEqual(md.count('!['),len(index))
            for item in index:
                name=item['repo']
                self.assertIn('https://raw.githubusercontent.com/'+name+'/'+'a'*40+'/demo.gif)',md)
                self.assertIn('https://github.com/'+name+'/blob/'+'a'*40+'/LICENSE)',md)
                self.assertEqual(practice_card.original(md,item['id'],name),
                                 practice_card.original(original,item['id'],name))
            self.assertFalse(W.DATA.exists())

    def test_invalid_image_preserves_text(self):
        plan=edition_demo.fixture(False,[])
        before=E.render(plan)
        name='viz/axis'
        entry=plan['edit']['entries'][name]
        for change in (dict(path='../x.png'),dict(path='https://example.org/demo.jpg'),
                       dict(path='logo.png'),dict(path='a.svg'),dict(path='x.png?key=y'),
                       dict(path='x.png)\\n![x](foo.png'),dict(path='a%2fb.png'),
                       dict(commit='main'),dict(repo='other/repo'),dict(score=69),
                       dict(license='../LICENSE'),dict(mode='unknown'),dict(caption='\n# title'),
                       dict(bytes=True),dict(bytes=0),dict(score=101)):
            entry['image']=self.image(name,**change)
            self.assertEqual(before,E.render(plan),change)
        for invalid in (None,42,[],{'mode':'embed'}):
            entry['image']=invalid
            self.assertEqual(before,E.render(plan))

    def test_source_only_and_limits(self):
        plan=edition_demo.fixture(False,[])
        name='viz/axis'
        for path,limit in [('view.webp',1048576),('demo.gif',3145728),('sample.jpeg',1048576)]:
            for mode,size,embed in [('link',1,False),('embed',limit,True),('embed',limit+1,False)]:
                plan['edit']['entries'][name]['image']=self.image(name,path=path,mode=mode,bytes=size,score=70)
                md,_=E.render(plan)
                self.assertEqual('![' in md,embed)
                self.assertIn('https://github.com/'+name+'/blob/'+'a'*40+'/'+path+')',md)

    def test_readme_candidates_are_same_repo_only(self):
        import illustrations
        doc=('![a](./media/demo.png) <img src="test.JPG"> ![b](media/demo.png)\n'
             '![x](https://raw.githubusercontent.com/viz/axis/main/charts/fig.webp)\n'
             '![a](https://github.com/viz/axis/blob/main/test.gif) ![x](icons/logo.png)\n'
             '<img src="//example.org/track.png"> ![x](../bad.png) ![x](bad.svg)\n'
             '![x](https://raw.githubusercontent.com/other/axis/main/pic.png)\n'
             '![ui](.github/screenshots/view.png) ![x](https://github.com/viz/axis/blob/../pic.png)')
        self.assertEqual(illustrations.candidates('viz/axis',doc),
                         ['media/demo.png','test.JPG','charts/fig.webp','test.gif','.github/screenshots/view.png'])

    def test_legacy_archive_is_still_readable(self):
        plan=edition_demo.fixture(False,[])
        md,rows=E.render(plan)
        self.assertNotIn('raw.githubusercontent.com',md)
        dest=S.location(plan['issue'],'base')
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(S.bundle(md,plan['date'],'base',rows).encode())
        self.assertEqual(S.read(plan['issue'],'base',with_text=True)[1],md)
        entry=rows[0]
        self.assertTrue(practice_card.original(md,entry['id'],entry['repo'])['task'])

    def test_public_archive_confirmation_and_private_block(self):
        plan=edition_demo.fixture(False,[])
        plan['session']=False
        plan['source_id']=W.seal(plan)
        plain_md,plain_rows=E.render(plan)
        old=W.digest(S.bundle(plain_md,plan['date'],'base',plain_rows))
        plan['edit']['entries']['viz/axis']['image']=self.image('viz/axis')
        md,rows=E.render(plan)
        token=W.digest(S.bundle(md,plan['date'],'base',rows))
        self.assertNotEqual(token,old)
        with self.assertRaises(ValueError):
            S.publish(md,plan,rows,old)
        with self.assertRaises(ValueError):
            S.publish(md,plan,rows,'wrong')
        self.assertFalse(S.ROOT.exists())
        S.publish(md,plan,rows,token)
        self.assertEqual(S.read(plan['issue'],'base',with_text=True)[1],md)
        self.assertEqual(S.read(plan['issue'],'base')['rows'],rows)
        private=edition_demo.fixture(True,rows)
        draft,index=E.render(private)
        with self.assertRaises(ValueError):
            S.publish(draft,private,index,W.digest(S.bundle(draft,private['date'],'practice',index)))
        self.assertFalse(S.location(plan['issue'],'practice').exists())

    def test_card_is_read_only(self):
        plan=edition_demo.fixture(True,[])
        data=dict(issue=plan['issue'],id='P02',repo='bench/meter',source='preview',
                  ref=plan,action='result',outcome='blocked',reason='permission')
        card=practice_card.build(data,plan['date'],E.resolve_project)
        self.assertFalse(card['written'] or card['executed'])
        self.assertEqual(card['status'],'acknowledged')
        self.assertFalse(W.DATA.exists())

    @unittest.skipUnless(shutil.which('node'),'Node.js required for local preview')
    def test_synthetic_local_match_to_reviewed_preview(self):
        from datetime import datetime, time, timezone
        from email.utils import format_datetime
        from ranking import CN
        from evidence import endpoint
        # The CLI checks today's Shanghai date. All content is synthetic.
        now = datetime.now(CN).date()
        checked = format_datetime(datetime.combine(now,time(12),CN).astimezone(timezone.utc),usegmt=True)
        plan = edition_demo.fixture(True,[])
        plan.update(date=str(now),issue=S.monday(str(now)),evidence_required=True)
        plan['edit']['entries']['bench/meter']['image']=self.image('bench/meter')
        for row in plan['items']:
            name = row['full_name']
            row.update(pushed=str(now),capabilities=[],domains=['推理与部署'],sources=['active'])
            row['document']=dict(source=endpoint(name),blob='a'*40,checked=checked,archived=False,
                                 fork=False,text='合成示例显存监测及量化\n准备本地运行环境\n对照两次推理结果')
            plan['edit']['reviews'][name].update(domain='推理与部署',audit=dict(
                blob='a'*40,feature_line=1,setup_line=2,usage_line=3,cost='within',
                path='usable',dependencies='合成环境',cost_basis='使用已有硬件',limitation='仅合成演示'))
        plan['manifest']=[W.digest(r) for r in plan['items']]
        plan['source_id']=W.seal(plan)
        plan['catalog']=plan.pop('items')
        script="""
        const {match}=require(process.argv[1]);
        const {preview}=require(process.argv[2]);
        const {pool,text}=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
        const {draft}=match(pool,text);
        preview(draft,{python:process.argv[3]}).then(r=>{
          console.log(JSON.stringify({status:r.status,counts:r.counts,
                       image:r.markdown?.includes('raw.githubusercontent.com/bench/meter/'),
                       clean:!!r.markdown && !r.markdown.includes('PRIVATE_TEST')}));
        });"""
        data=json.dumps(dict(pool=plan,text='我需要降低本地推理显存占用，请推荐工具。PRIVATE_TEST')).encode()
        proc=subprocess.run(['node','-e',script,manual.MATCHER,SCRIPTS/'private-preview.cjs',sys.executable],
                            input=data,timeout=20,capture_output=True,check=True)
        result=json.loads(proc.stdout)
        self.assertEqual(result['status'],'preview',result)
        self.assertEqual(result['counts']['selected'],2)
        self.assertTrue(result['clean'])
        self.assertTrue(result['image'])
        self.assertEqual(proc.stderr,b'')
        self.assertEqual(list(Path('.').iterdir()), [Path(self.target.name)])

    def test_failure_before_reading_input(self):
        with patch.object(sys,'argv',['manual.py','--public']), patch.object(manual.shutil,'which',return_value='node'), \
                patch.object(manual,'collect',side_effect=ValueError), patch.object(manual,'read_request') as read:
            with self.assertRaises(SystemExit):
                manual.main()
            read.assert_not_called()

    @unittest.skipUnless(shutil.which('node'),'Node.js required for manual matching')
    def test_manual_anonymous_pipe(self):
        for data,status in [(b'','no-material'),(b'PRIVATE_TEST','no-intent'),
                            ('我需要绘制论文图表。PRIVATE_TEST'.encode(),'review-pending')]:
            out,err=self.run_cli(SCRIPTS/'manual.py','--offline',data=data)
            self.assertNotIn('PRIVATE_TEST',out+err)
            self.assertNotIn('full_name',out)
            self.assertEqual(json.loads(out)['status'],status)
        out,err=self.run_cli(SCRIPTS/'manual.py','--offline',data=b'PRIVATE_TEST'*500,ok=False)
        self.assertNotIn('PRIVATE_TEST',out+err)
        self.assertEqual(list(Path('.').iterdir()), [Path(self.target.name)])


if __name__=='__main__':
    unittest.main()
