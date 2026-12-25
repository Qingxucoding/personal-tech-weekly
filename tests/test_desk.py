"""Offline gates for the desktop review pack. All examples are synthetic."""
from pathlib import Path
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'skills/personal-tech-weekly/scripts'))
import desk
import editions
import evidence
import sample
import weekly as W


class Desktop(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir,Path.cwd())
        os.chdir(tmp.name)

    def test_fixed_sample_no_private_inputs(self):
        import public_sample as P
        self.assertEqual(len(set(P.PUBLIC)),12)
        with patch.object(P,'build_opener') as opened, self.assertRaises(ValueError):
            P.collect(sample.DATE)
        opened.assert_not_called()
        with patch.object(P.W,'today'),patch.object(P,'build_opener') as opened:
            opened.return_value.open.side_effect=OSError('SSL')
            self.assertEqual(P.collect(sample.DATE,consent=True),([],['tls']))
            self.assertEqual(opened.return_value.open.call_count,1)
            self.assertEqual(opened.return_value.open.call_args.args[0].full_url,
                'https://api.github.com/repos/'+P.PUBLIC[0])

    def test_fixed_sample_validates_source_and_exclusions(self):
        import public_sample as P
        from datetime import datetime,timezone
        d=datetime.now(desk.CN).date().isoformat()
        now=datetime.now(timezone.utc).isoformat()
        pool,edit=desk.demo()
        doc=pool['catalog'][0]['document'].copy()
        src=P.PUBLIC[0]
        doc['source']=evidence.endpoint(src)
        item=dict(full_name=src,html_url='https://github.com/'+src,archived=False,fork=False,
                  private=False,created_at=now,pushed_at=now,description='Spreadsheet tool',stargazers_count=5500)
        for key in ['archived','fork','private']:
            with self.assertRaises(ValueError):
                P.prepare(d,[(dict(item,**{key:True}),doc)],['test/sample:example'])
        for ref in ['test/sample:spreadsheets',src+':other','bad']:
            with self.assertRaises(ValueError):
                P.prepare(d,[(item,doc)],[ref])
        valid=P.prepare(d,[(item,doc)],['test/sample:example'])
        self.assertEqual(valid['sources'],['catalog'])
        self.assertFalse(desk.prepare(valid,valid['edit'])['reports'])
        with self.assertRaises(ValueError):
            desk.prepare(valid,dict(valid['edit'],reviews={src:dict(operations=['skill-install'])}))
        with self.assertRaises(ValueError):
            P.prepare(d,[(item,dict(doc,source='invalid'))],['test/sample:example'])
    def test_snapshot_and_reports(self):
        data=desk.prepare(*desk.demo(),synthetic=True)
        self.assertEqual(set(data['reports']),{'0','1','0,1'})
        self.assertNotIn('P02',data['reports']['0'])
        for text in data['reports'].values():
            self.assertNotIn('github.com',text)
            self.assertIn('虚构',text)
        self.assertNotIn('blob',json.dumps(data))
        self.assertEqual(list(Path.cwd().iterdir()),[])

    def test_no_eligible_document_or_failed_audit(self):
        pool,edit=desk.demo()
        for review in edit['reviews'].values():
            review['audit']['cost']='over'
        self.assertFalse(desk.prepare(pool,edit)['reports'])
        pool,edit=desk.demo()
        for review in edit['reviews'].values():
            review['rates']['fit']=2
        self.assertFalse(desk.prepare(pool,edit)['reports'])
        pool,edit=desk.demo()
        pool['avoid']=[r['family'] for r in edit['reviews'].values()]
        pool['source_id']=W.seal({k:v for k,v in pool.items() if k!='catalog'})
        self.assertFalse(desk.prepare(pool,edit)['reports'])

    def test_reject_changed_packets(self):
        for key in ('personal','manifest','catalog','issue','session','items','evidence_required'):
            pool,edit=desk.demo()
            if key=='catalog':
                pool[key][0]['document']['text']='edited'
            else:
                pool[key]={'personal':True,'issue':'2000-01-01','session':False,'evidence_required':False}.get(key,[])
            with self.assertRaises(ValueError,msg=key):
                desk.prepare(pool,edit)

    def test_no_possible_operation_and_audio(self):
        from edition_rank import operations
        self.assertIn('audio-events',operations('Audio event detection for language samples.'))
        self.assertIn('recommender',operations('Open source recommender system engine'))
        self.assertNotIn('recommender',operations('No recommender system'))
        self.assertNotIn('recommender',operations('Project recommendation list'))
        self.assertNotIn('audio-events',operations('No audio event detection.'))
        pool,edit=desk.demo()
        for row in pool['catalog']:
            row['capabilities']=[]
            row['description']='generic'
        pool['manifest']=[W.digest(r) for r in pool['catalog']]
        pool['source_id']=W.seal({k:v for k,v in pool.items() if k!='catalog'})
        self.assertFalse(desk.prepare(pool,edit)['reports'])

    def test_public_overlap_and_budgets(self):
        packets=sample.packets()
        def first_three(excluded):
            return list(evidence.targets(packets,sample.DATE,public_seen=excluded))[:3]
        public=['wave/studio','ship/roll']
        self.assertEqual(len(set(first_three([]))-set(public)),1)
        self.assertEqual(len(set(first_three([n.upper() for n in public]))-set(public)),3)
        self.assertEqual(evidence.MAX_DOCS,3)
        for flag in (False,True):
            args=argparse.Namespace(date=sample.DATE,edition='practice',pool=True,items=8,gems=0,
                evidence=True,seen=['wave/studio:audio-editor','ship/roll:container'],public_seen=flag)
            with patch.object(W,'today'),patch.object(W,'fetch',return_value=packets), \
                    patch.object(evidence,'collect',return_value={}) as collect:
                result=editions.prepare(args)
            collect.assert_called_once_with(packets,sample.DATE,public_seen=public if flag else [])
            self.assertFalse(set(public) & {r['full_name'] for r in result['catalog']})

    def test_no_requests_with_invalid_public_list(self):
        args=argparse.Namespace(date=sample.DATE,edition='practice',pool=True,items=8,gems=0,
            evidence=True,seen=['PRIVATE'],public_seen=True)
        with patch.object(W,'today'),patch.object(W,'fetch') as fetch, self.assertRaises(ValueError):
            editions.prepare(args)
        fetch.assert_not_called()

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_isolated_bundle_round_trip(self):
        data=desk.prepare(*desk.demo(),synthetic=True)
        src=desk.bundle()
        self.assertNotIn("require('node:",src)
        script="""
const {src,pack}=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const {invoke,simulate,card}=Function(src)();
const t=Date.parse(pack.date+'T07:00:00+08:00');
const meta={id:'a',hostId:'local',kind:'codex',updatedAt:t-86400000,title:'test'};
let mem=null;
const base={synthetic:true,now:()=>t,pack,self:'self',load:()=>mem,save:x=>{mem=JSON.parse(JSON.stringify(x))}};
(async()=>{
 const offer=await invoke({op:'offer',run:'mock',allowed:true},{...base,list:()=>({threads:[meta]})});
 if(offer.status!=='offered')throw Error('offer');
 const text='我需要降低本地推理显存占用。SYNTHETIC_PRIVATE';
 const reply=await invoke({op:'reply',run:'mock',noticeShown:true,reply:'1'},{...base,
    read:()=>({thread:meta,page:{hasMore:false},turns:[{id:'t',startedAt:t-86400000,
      completedAt:t-86400000+1,status:'completed',items:[{id:'u',type:'userMessage',content:[{type:'text',text}]}]}]})});
 if(mem!==null || reply.status!=='preview' || reply.markdown!==pack.reports['0,1'])throw Error('preview');
 if(card(pack,reply.markdown,'P02','expand').status!=='card')throw Error('expand');
 if(card(pack,reply.markdown,'P03','assess').status!=='stopped')throw Error('unknown id');
 if(card(pack,'other','P01','assess').status!=='stopped')throw Error('wrong report');
 for(const [i,status] of [['1','preview'],['2','no-candidates'],['3','no-intent']]){
   const sim={pack,load:base.load,save:base.save};
   const offered=await simulate({op:'offer',run:'mock',allowed:true},sim);
   if(offered.entries?.length!==3)throw Error('demo list');
   const result=await simulate({op:'reply',noticeShown:true,run:'mock',reply:i},sim);
   if(result.status!==status)throw Error('demo '+i+' '+result.status);
 }
 process.stdout.write(reply.markdown);
})();"""
        p=subprocess.run(['node','-e',script],input=json.dumps(dict(src=src,pack=data)).encode(),
                         capture_output=True,timeout=15)
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertIn(b'P02',p.stdout)
        self.assertNotIn(b'SYNTHETIC_PRIVATE',p.stdout)
        self.assertEqual(list(Path.cwd().iterdir()),[])


if __name__=='__main__':
    unittest.main()
