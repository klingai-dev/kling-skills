"""Offline unit and real local-media tests; production transport/credentials blocked."""
import argparse
import copy
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

from PIL import Image
import assemble
import download
import jobs
import media
import preflight
import review
import studio
import tts
import workflow


class Tests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.key_patch = patch('account.key_and_source', return_value=('offline-fixture-not-a-key', 'test'))
        self.key_patch.start()
        self.region_patch = patch('account.region', return_value='cn')
        self.region_patch.start()
        self.network_patch = patch('urllib.request.OpenerDirector.open', side_effect=AssertionError('network forbidden'))
        self.network_patch.start()

    def tearDown(self):
        self.network_patch.stop()
        self.region_patch.stop()
        self.key_patch.stop()
        self.directory.cleanup()

    def image(self, name='frame.png', size=(640, 360)):
        path = self.root / name
        Image.new('RGB', size, 'teal').save(path)
        return path

    def args(self, action='text-video'):
        prompt = self.root / 'prompt.txt'
        prompt.write_text('  Chinese palace clouds.\n', encoding='utf-8')
        return NS(action=action, prompt_file=str(prompt), state=str(self.root/'task.json'),
                  reference=[], duration=5, aspect_ratio='16:9', resolution='1080p',
                  dynamic_range='sdr', dry_run=False, submit_approved=None, remote_preflight_approved=False)

    def project(self):
        from world import draft
        p = draft('palace','offline')
        p['brief'].update(theme='offline technical fixture', sound='silent', spec={'width':640,'height':360,'fps':24})
        p['space'].update(camera_position='under eave', pressure_side='left', overflow_edges=['top','left'],
                          architecture_anchors=['dougong','column','jade rail'], rhythm='columns', anomaly='cloud gate',
                          people_position_action='one back-facing walker', cloud_opening='right', light_material='jade side light')
        p['shots'][0].update(camera_motion='slow lateral', environment_layers=['cloud'],
                            continuity={k:'unchanged' for k in workflow.CONTINUITY_FIELDS})
        return p

    def approve(self, p, stage):
        p['approvals'][stage] = {'fingerprint':workflow.token(p,stage), 'confirmed_by':'offline fixture'}

    def test_01_prompt_exact_and_settings(self):
        a = self.args()
        body = studio.build(a)
        self.assertEqual(body['prompt'], '  Chinese palace clouds.\n')
        self.assertEqual(body['settings']['resolution'],'1080p')
        self.assertEqual(body['settings']['dynamic_range'],'sdr')

    def test_02_prompt_limits_and_missing_reference(self):
        preflight.prompt_check('a'*50000,'image')
        with self.assertRaises(ValueError): preflight.prompt_check('a'*50001,'image')
        with self.assertRaises(ValueError): preflight.prompt_check('中'*4201,'image',8)
        with self.assertRaises(ValueError): preflight.prompt_check('use @missing','animate',ids=['start'])
        with self.assertRaises(ValueError): preflight.prompt_check('<Picture 1>','animate')

    def test_03_image_decode_size_ratio(self):
        preflight.image_check(self.image())
        with self.assertRaises(ValueError): preflight.image_check(self.image('tiny.png',(299,300)))
        with self.assertRaises(ValueError): preflight.image_check(self.image('ratio.png',(1000,300)))
        bad=self.root/'bad.png'; bad.write_bytes(b'\x89PNG\r\n\x1a\ninvalid')
        with self.assertRaises(ValueError): preflight.image_check(bad)

    def test_04_remote_requires_read_approval(self):
        with self.assertRaises(ValueError): preflight.image_value('https://example.com/a.png')
        with self.assertRaises(ValueError): preflight.video_value('https://example.com/a.mp4')
        with self.assertRaises(ValueError): preflight.https_url('http://example.com/a.png')

    def test_05_middle_frames_and_hdr(self):
        a=self.args('animate'); a.first=str(self.image()); a.middle=[a.first]; a.last=a.first
        body=studio.build(a)
        self.assertEqual([x.get('id') for x in body['contents'][1:]],['start','mid1','end'])
        a.resolution='720p'; a.dynamic_range='hdr'
        with self.assertRaises(ValueError): studio.build(a)

    def test_06_video_boundaries(self):
        row={'type':'video','bytes':1000,'format':'mov,mp4','width':1280,'height':720,'duration':5,'fps':24}
        preflight.video_info(row)
        for change in ({'width':699},{'duration':31},{'fps':23},{'bytes':300000001}):
            with self.assertRaises(ValueError): preflight.video_info({**row,**change})

    def test_07_review_only_then_one_post(self):
        a=self.args(); body=studio.build(a); calls=[]
        def transport(area,route,key,payload):
            calls.append(payload); return {'id':'fixture-task','status':'submitted'}
        preview=review.handle(a,body,[],studio.ROUTES[a.action],transport)
        self.assertEqual(calls,[])
        a.submit_approved=preview['review_id']
        result=review.handle(a,body,[],studio.ROUTES[a.action],transport)
        self.assertEqual(result['task_id'],'fixture-task'); self.assertEqual(len(calls),1)
        with self.assertRaises(FileExistsError): review.handle(a,body,[],studio.ROUTES[a.action],transport)
        self.assertEqual(len(calls),1)

    def test_08_changed_prompt_invalidates_approval(self):
        a=self.args(); body=studio.build(a)
        preview=review.handle(a,body,[],studio.ROUTES[a.action],lambda *a: self.fail('POST'))
        a.submit_approved=preview['review_id']; body['prompt']='changed'
        with self.assertRaises(ValueError): review.handle(a,body,[],studio.ROUTES[a.action],lambda *a:self.fail('POST'))

    def test_09_unknown_submission_preserved(self):
        a=self.args(); body=studio.build(a)
        with self.assertRaises(ValueError): jobs.submit_once(lambda *a: (_ for _ in ()).throw(TimeoutError()),
                                                           studio.ROUTES[a.action],'fixture',body,a,'cn')
        state=workflow.read(a.state)
        self.assertEqual(state['status'],'submission_unknown'); self.assertTrue(state['external_task_id'])
        with self.assertRaises(FileExistsError): jobs.submit_once(lambda *a:self.fail('POST'),
                                                                 studio.ROUTES[a.action],'fixture',body,a,'cn')

    def test_10_success_usage_recorded_before_download(self):
        state=self.root/'state.json'
        jobs.save(state,{'region':'cn','action':'text-video','task_id':'task','status':'submitted'},create=True)
        row={'id':'task','status':'succeeded','outputs':[{'type':'video','url':'https://example.com/out.mp4'}],
             'usage':{'output_duration':5},'billing':{'quota':'fixture'}}
        with patch('studio.api',return_value=[row]):
            result=studio.collect(NS(state=str(state),wait=0,task_id=None,output=None))
        saved=workflow.read(state)
        self.assertEqual(saved['status'],'succeeded'); self.assertEqual(saved['usage'],row['usage'])
        self.assertEqual(saved['billing'],row['billing']); self.assertTrue(result['billing_known'])

    def test_11_atomic_no_clobber(self):
        old=self.root/'old.mp4'; old.write_bytes(b'OLD')
        new=self.root/'new.mp4'; new.write_bytes(b'NEW')
        with self.assertRaises(ValueError): media.publish(new,old)
        self.assertEqual(old.read_bytes(),b'OLD')
        with self.assertRaises(ValueError): download.fetch_output('https://example.com/x',old)

    def test_12_mock_download_length_and_hash(self):
        class Response(io.BytesIO):
            status=200; chunked=False
            headers={'Content-Length':'6','Content-Type':'video/mp4','ETag':'"fixture"'}
        target=self.root/'out.mp4'
        with patch('urllib.request.urlopen',return_value=Response(b'MEDIA!')):
            info=download.fetch_output('https://example.com/x',target)
        self.assertEqual(target.read_bytes(),b'MEDIA!'); self.assertEqual(info['bytes'],6)

    def test_13_tts_catalog_exact_text_speed(self):
        text=self.root/'voice.txt'; text.write_text('  Hello.\n')
        catalog=self.root/'voices.json'; catalog.write_text(json.dumps([{'id':'fixture-voice','language':'en','verified_source':'offline fixture'}]))
        a=NS(text_file=str(text),speed=1.25,voice_id='fixture-voice',language='en',voice_catalog=str(catalog))
        body=tts.payload(a); self.assertEqual(body['text'],'  Hello.\n'); self.assertEqual(body['voice_speed'],1.3)
        a.language='zh'
        with self.assertRaises(ValueError): tts.payload(a)

    def test_14_tts_verified_recovery_not_post(self):
        state=self.root/'voice.json'; receipt=self.root/'receipt.json'
        jobs.save(state,{'action':'tts','region':'cn','task_id':'voice-task','status':'processing'},create=True)
        receipt.write_text(json.dumps({'data':{'task_id':'voice-task','task_status':'succeed',
            'task_result':{'audios':[{'id':'a','url':'https://example.com/a.mp3','duration':'2'}]},'final_unit_deduction':'1'}}))
        a=NS(state=str(state),output=None,recovery_receipt=str(receipt),receipt_verified=True)
        with patch('tts.api',side_effect=AssertionError('POST forbidden')):
            result=tts.collect(a)
        self.assertEqual(result['status'],'succeed'); self.assertEqual(workflow.read(state)['final_unit_deduction'],'1')
        a.receipt_verified=False
        with self.assertRaises(ValueError): tts.collect(a)

    def test_15_gate_and_changed_asset(self):
        p=self.project()
        workflow.gate(p,'space'); self.approve(p,'space')
        with self.assertRaises(ValueError): workflow.gate(p,'pilot')
        image=self.image(); info=media.probe(image,True); info['qc']={'status':'pass'}
        p['assets']['S01']={'keyframe':info}; workflow.gate(p,'pilot'); self.approve(p,'pilot')
        self.approve(p,'storyboard'); workflow.gate(p,'video','S01')
        Image.new('RGB',(640,360),'red').save(image)
        with self.assertRaises(ValueError): workflow.gate(p,'video','S01')

    def test_16_real_local_three_clip_assembly(self):
        p=self.project(); self.approve(p,'space')
        image=self.image(); info=media.probe(image,True); info['qc']={'status':'pass'}
        p['assets']['S01']={'keyframe':info}; self.approve(p,'pilot')
        base=copy.deepcopy(p['shots'][0])
        p['shots']=[{**copy.deepcopy(base),'id':f'S{i+1:02d}'} for i in range(3)]
        self.approve(p,'storyboard')
        for i,color in enumerate(('red','green','blue')):
            path=self.root/f'clip{i}.mp4'
            media.run_ffmpeg(['-f','lavfi','-i',f'color=c={color}:s=640x360:r=24:d=1',
                              '-c:v','libx264','-pix_fmt','yuv420p','-an','-n',str(path)])
            item=media.probe(path,True); item['qc']={'status':'pass'}
            p['assets'].setdefault(f'S{i+1:02d}',{})['video']=item
        p['timeline']={'items':[{'shot_id':f'S{i+1:02d}','in':0,'out':1} for i in range(3)],'sound':'silent','transition':'cut'}
        self.approve(p,'continuity')
        project=self.root/'project.json'; jobs.save(project,p,create=True)
        target=self.root/'assembly.mp4'
        preview=assemble.assemble(project,target,False)
        self.assertEqual(preview['status'],'awaiting_local_assembly_confirmation'); self.assertFalse(target.exists())
        result=assemble.assemble(project,target,True)
        self.assertAlmostEqual(result['media']['duration'],3,delta=0.2)
        self.assertEqual(result['media']['audio_streams'],0)
        with self.assertRaises(ValueError): assemble.assemble(project,target,True)
        # Time-line change invalidates continuity approval.
        changed=workflow.read(project); changed['timeline']['items'][1]['out']=0.5
        with self.assertRaises(ValueError): workflow.gate(changed,'assembly')
        # Video-only repair preserves keyframe, other shots, prior files and export.
        before_repair=workflow.read(project)
        request=self.root/'repair.json'; request.write_text(json.dumps({'scope':'video','keep':['keyframe'],
            'change':['motion'],'confirmed_by':'offline fixture'}))
        import sys
        with patch.object(sys,'argv',['workflow.py','revise','--project',str(project),'--shot-id','S02','--request',str(request)]):
            workflow.main()
        repaired=workflow.read(project)
        self.assertEqual(repaired['assets']['S01'],before_repair['assets']['S01'])
        self.assertEqual(repaired['assets']['S03'],before_repair['assets']['S03'])
        self.assertIn('video',repaired['assets']['S01']); self.assertNotIn('video',repaired['assets']['S02'])
        self.assertTrue(target.is_file()); self.assertEqual(len(repaired['exports']),1)
        self.assertEqual(repaired['shots'][1]['version'],2)

    def test_17_environment_audio_assembly(self):
        p=self.project(); p['brief']['sound']='environment'; self.approve(p,'space')
        frame=self.image(); image_info=media.probe(frame,True); image_info['qc']={'status':'pass'}
        p['assets']['S01']={'keyframe':image_info}; self.approve(p,'pilot'); self.approve(p,'storyboard')
        path=self.root/'audio-clip.mp4'
        media.run_ffmpeg(['-f','lavfi','-i','color=c=teal:s=640x360:r=24:d=1','-f','lavfi','-i',
            'sine=frequency=440:duration=1','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-shortest','-n',str(path)])
        info=media.probe(path,True); info['qc']={'status':'pass'}; p['assets']['S01']['video']=info
        p['timeline']={'items':[{'shot_id':'S01','in':0,'out':1}],'sound':'environment','transition':'cut'}
        self.approve(p,'continuity'); project=self.root/'p.json'; jobs.save(project,p,create=True)
        result=assemble.assemble(project,self.root/'audio-final.mp4',True)
        self.assertEqual(result['media']['audio_streams'],1)
        p['brief']['spec']['dynamic_range']='hdr'
        with self.assertRaises(ValueError): assemble.plan(p)

    def test_18_failed_status_saved_and_missing_billing_unknown(self):
        state=self.root/'state.json'; jobs.save(state,{'region':'cn','action':'image','task_id':'task'},create=True)
        with patch('studio.api',return_value=[{'id':'task','status':'failed','message':'fixture rejection'}]):
            with self.assertRaises(ValueError): studio.collect(NS(state=str(state),wait=0,task_id=None,output=None))
        row=workflow.read(state); self.assertEqual(row['status'],'failed'); self.assertFalse(row['billing_known'])
        self.assertEqual(row['message'],'fixture rejection')

    def test_20_failed_qc_is_recorded_and_blocks(self):
        p=self.project(); self.approve(p,'space')
        frame=self.image(); info=media.probe(frame,True); info['qc']={'status':'pending'}
        p['assets']['S01']={'keyframe':info}; project=self.root/'project.json'; jobs.save(project,p,create=True)
        report=self.root/'qc.json'; report.write_text(json.dumps({'sha256':info['sha256'],'reviewer':'offline fixture',
            'checks':{'world_structure':'fail','composition':'pass','people':'pass'}}))
        import sys
        with patch.object(sys,'argv',['workflow.py','qc','--project',str(project),'--shot-id','S01','--kind','keyframe','--report',str(report)]):
            workflow.main()
        saved=workflow.read(project); self.assertEqual(saved['assets']['S01']['keyframe']['qc']['status'],'fail')
        with self.assertRaises(ValueError): workflow.gate(saved,'pilot')

    def test_19_cancel_and_changed_account(self):
        a=self.args(); body=studio.build(a)
        first=review.handle(a,body,[],studio.ROUTES[a.action],lambda *a:self.fail('POST'))
        with patch('account.key_and_source',return_value=('changed-account','test')):
            a.submit_approved=first['review_id']
            with self.assertRaises(ValueError): review.handle(a,body,[],studio.ROUTES[a.action],lambda *a:self.fail('POST'))
        review.cancel(a.state)
        with self.assertRaises(ValueError): review.handle(a,body,[],studio.ROUTES[a.action],lambda *a:self.fail('POST'))


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--report')
    args=parser.parse_args()
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Tests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    summary={'tests_run':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),
             'skipped':len(result.skipped),'production_requests':0,'production_credentials_read':False,
             'scope':'offline mocks and real local color-card assembly; no Kling generation'}
    if args.report:
        Path(args.report).write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    raise SystemExit(0 if result.wasSuccessful() else 1)
