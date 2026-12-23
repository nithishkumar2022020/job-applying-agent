import copy
import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from threading import Event
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.assistant_chat import assistant_chat_router
from engine.assistant_chat import AssistantChat, MAX_LOCAL_READS, MAX_MODEL_ROUNDS
from engine.discovery import DiscoveryStore
from test_discovery import PROFILE, SOURCE, job

CLOCK=datetime(2026,12,5,10,tzinfo=timezone.utc)


def answer(calls=(),text='Here are the recorded facts.'):
    return dict(reply=text,needs_clarification=False,calls=[dict(tool=tool,arguments_json=json.dumps(arguments)) for tool,arguments in calls])


class SequenceProvider:
    def __init__(self,callback):
        self.callback=callback
        self.packets=[]

    def generate(self,model,packet):
        self.packets.append(copy.deepcopy(packet))
        return self.callback(len(self.packets),packet)


class ReasoningTests(unittest.TestCase):
    def test_control_snapshot_completeness_is_strict_metadata_not_private_values(self):
        control=dict(target='region',label='Office region',type='select',options=[dict(value='north',label='North')],options_total=125,options_truncated=True)
        self.assertEqual(AssistantChat.controls([control]),[control])
        for changed in [dict(control,value='private'),dict(control,options_total=0),dict(control,options_total=True),dict(control,options_truncated='yes')]:
            with self.assertRaises(ValueError):AssistantChat.controls([changed])

    def setUp(self):
        temporary=tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.store=DiscoveryStore(Path(temporary.name)/'jobs.db')
        self.profile=copy.deepcopy(PROFILE)
        self.store.save_source(SOURCE,[job()],self.profile)
        self.job=self.store.snapshot(self.profile)['jobs'][0]
        self.env=patch.dict(os.environ,{'GEMINI_API_KEY':'fixture-local-key','GEMINI_MODEL':'gemini-3.5-flash-lite'})
        self.env.start();self.addCleanup(self.env.stop)

    def assistant(self,callback):
        provider=SequenceProvider(callback)
        chat=AssistantChat(self.store,lambda:self.profile,provider,lambda:CLOCK)
        chat.configure(dict(enabled=True,billing_disabled_confirmed=True,sharing_confirmed=True,automatic_local_reads=True))
        return chat,provider,chat.create()

    def test_search_inspect_answer_uses_actual_results_and_counts_each_round(self):
        before=copy.deepcopy(self.profile)
        def model(round_number,packet):
            if round_number==1:return answer([('search_listings',{'query':'Python'})])
            if round_number==2:
                identifier=packet['observations'][0]['jobs'][0]['id']
                return answer([('inspect_listing',{'job_id':identifier})])
            self.assertEqual(packet['observations'][-1]['job']['id'],self.job['id'])
            return answer(text='The stored listing does not publish verified compensation.')
        chat,provider,conversation=self.assistant(model)
        turn=chat.message(conversation['id'],'one','Find a Python role and explain its requirements.')
        self.assertEqual(turn['status'],'answered')
        self.assertEqual(turn['model_rounds'],3)
        self.assertEqual(turn['local_reads'],2)
        self.assertEqual(len(turn['steps']),2)
        self.assertTrue(all(step['automatic'] and step['outcome']=='completed' for step in turn['steps']))
        self.assertEqual(chat.status()['quota']['attempted'],3)
        self.assertEqual(chat.message(conversation['id'],'one','Find a Python role and explain its requirements.'),turn)
        self.assertEqual(len(provider.packets),3)
        self.assertEqual(self.profile,before)

    def test_read_then_mutation_stops_for_review_without_changing_skills(self):
        chat,provider,conversation=self.assistant(lambda round_number,packet:answer([
            ('profile_summary',{}),('change_skills',{'mode':'add','skills':['Kubernetes']})]))
        turn=chat.message(conversation['id'],'one','Check my saved stack and propose adding Kubernetes.')
        self.assertEqual(turn['status'],'planned')
        self.assertEqual([step['index'] for step in turn['steps']],[0,1])
        self.assertEqual(turn['steps'][0]['outcome'],'completed')
        self.assertIsNone(turn['steps'][1]['plan_id'])
        self.assertNotIn('Kubernetes',self.profile['skills_and_experience']['skills'])
        plan=chat.prepare(conversation['id'],turn['id'],1)
        self.assertEqual(plan['status'],'proposed')
        self.assertEqual(len(provider.packets),1)

    def test_read_prefix_and_multiple_pending_steps_keep_contiguous_indices(self):
        chat,provider,conversation=self.assistant(lambda round_number,packet:answer([
            ('profile_summary',{}),('change_skills',{'mode':'add','skills':['Kubernetes']}),
            ('bookmark_listing',{'job_id':self.job['id'],'saved':True})]))
        turn=chat.message(conversation['id'],'one','Check my stack, propose Kubernetes and save this role.',job_id=self.job['id'])
        self.assertEqual([step['index'] for step in turn['steps']],[0,1,2])
        self.assertTrue(turn['steps'][0]['automatic'])
        self.assertTrue(all(step['plan_id'] is None for step in turn['steps'][1:]))
        self.assertNotIn('Kubernetes',self.profile['skills_and_experience']['skills'])

    def test_identical_reads_are_not_repeated_and_loop_is_bounded(self):
        chat,provider,conversation=self.assistant(lambda round_number,packet:answer([('profile_summary',{})]))
        turn=chat.message(conversation['id'],'one','Inspect my saved profile.')
        self.assertEqual(turn['status'],'limit_reached')
        self.assertEqual(turn['local_reads'],1)
        self.assertEqual(len(provider.packets),MAX_MODEL_ROUNDS)

    def test_five_local_read_budget_is_not_exceeded(self):
        chat,provider,conversation=self.assistant(lambda round_number,packet:answer([
            ('search_listings',{'query':str(round_number)+'-'+str(index)}) for index in range(3)]))
        turn=chat.message(conversation['id'],'one','Look up saved job records.')
        self.assertEqual(turn['status'],'limit_reached')
        self.assertEqual(turn['local_reads'],MAX_LOCAL_READS)
        self.assertEqual(len(turn['steps']),MAX_LOCAL_READS)

    def test_daily_quota_stops_next_round_but_preserves_completed_read(self):
        chat,provider,conversation=self.assistant(lambda round_number,packet:answer([('profile_summary',{})]))
        with self.store.connect() as connection:
            connection.execute('INSERT INTO assistant_chat_quota VALUES (?,19,0)',(CLOCK.date().isoformat(),))
        turn=chat.message(conversation['id'],'one','Read my saved skills.')
        self.assertEqual(turn['error_code'],'daily_budget')
        self.assertEqual(len(provider.packets),1)
        self.assertEqual(turn['steps'][0]['outcome'],'completed')
        self.assertEqual(chat.status()['quota']['attempted'],20)

    def test_revoked_consent_during_response_prevents_even_the_next_local_read(self):
        def model(round_number,packet):
            chat.configure({'enabled':False})
            return answer([('profile_summary',{})])
        chat,provider,conversation=self.assistant(model)
        turn=chat.message(conversation['id'],'one','Inspect my stack.')
        self.assertEqual(turn['error_code'],'settings_changed')
        self.assertFalse(turn['steps'])
        self.assertEqual(len(provider.packets),1)

    def test_queued_stop_uses_no_model_budget_and_restart_does_not_replay(self):
        chat,provider,conversation=self.assistant(lambda round_number,packet:answer())
        queued=chat.enqueue(conversation['id'],'one','Write a note.')
        self.assertTrue(queued['created'])
        chat.cancel_request(conversation['id'],'one')
        chat.run_request(conversation['id'],'one')
        self.assertEqual(chat.request_status(conversation['id'],'one')['status'],'cancelled')
        self.assertFalse(provider.packets)
        self.assertEqual(chat.status()['quota']['attempted'],0)
        chat.enqueue(conversation['id'],'two','Write another note.')
        with self.store.connect() as connection:
            row=connection.execute('SELECT data FROM assistant_chat_requests WHERE request_id=?',('two',)).fetchone()
            value=json.loads(row[0]);value['worker_pid']=-1
            connection.execute('UPDATE assistant_chat_requests SET data=? WHERE request_id=?',(json.dumps(value),'two'))
        self.assertEqual(chat.request_status(conversation['id'],'two')['status'],'interrupted')
        chat.run_request(conversation['id'],'two')
        self.assertFalse(provider.packets)

    def test_stop_during_inflight_model_response_prevents_next_operation(self):
        entered,release=Event(),Event()
        def model(round_number,packet):
            entered.set()
            if not release.wait(3):raise AssertionError('Fixture release missing')
            return answer([('profile_summary',{})])
        chat,provider,conversation=self.assistant(model)
        chat.enqueue(conversation['id'],'one','Inspect my saved profile.')
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(chat.run_request,conversation['id'],'one')
            self.assertTrue(entered.wait(3))
            chat.cancel_request(conversation['id'],'one');release.set()
            future.result(timeout=3)
        value=chat.request_status(conversation['id'],'one')
        self.assertEqual(value['status'],'cancelled')
        self.assertEqual(value['turn']['status'],'cancelled')
        self.assertFalse(value['turn']['steps'])
        self.assertEqual(len(provider.packets),1)

    def test_expired_queue_does_not_burst_after_laptop_sleep(self):
        chat,provider,conversation=self.assistant(lambda round_number,packet:answer())
        chat.enqueue(conversation['id'],'one','Write a note.')
        with self.store.connect() as connection:
            row=connection.execute('SELECT data FROM assistant_chat_requests').fetchone()
            value=json.loads(row[0]);value['created_at']='2000-01-01T00:00:00+00:00'
            connection.execute('UPDATE assistant_chat_requests SET data=?',(json.dumps(value),))
        chat.run_request(conversation['id'],'one')
        self.assertEqual(chat.request_status(conversation['id'],'one')['status'],'failed')
        self.assertFalse(provider.packets)

    def test_worker_nonce_prevents_pid_reuse_from_reviving_an_old_queue(self):
        chat,provider,conversation=self.assistant(lambda round_number,packet:answer())
        chat.enqueue(conversation['id'],'one','Write a note.')
        with self.store.connect() as connection:
            row=connection.execute('SELECT data FROM assistant_chat_requests').fetchone()
            value=json.loads(row[0]);value['worker_nonce']='old-runtime'
            connection.execute('UPDATE assistant_chat_requests SET data=?',(json.dumps(value),))
        chat.run_request(conversation['id'],'one')
        self.assertEqual(chat.request_status(conversation['id'],'one')['status'],'interrupted')
        self.assertFalse(provider.packets)

    def test_http_background_request_is_pollable_and_duplicate_start_is_not_reissued(self):
        entered,release=Event(),Event()
        def model(round_number,packet):
            entered.set();release.wait(3);return answer(text='A completed synthetic note.')
        chat,provider,conversation=self.assistant(model)
        app=FastAPI();app.include_router(assistant_chat_router(self.store,lambda:self.profile,provider,lambda:CLOCK))
        path='/api/site-assistant/chat/conversations/'+conversation['id']
        with TestClient(app) as client:
            body=dict(request_id='one',message='Write a note.')
            first=client.post(path+'/start',json=body)
            self.assertEqual(first.status_code,200,first.text)
            self.assertTrue(entered.wait(3))
            second=client.post(path+'/start',json=body)
            self.assertFalse(second.json()['created'])
            self.assertEqual(client.get(path+'/requests/one').json()['status'],'running')
            release.set()
            import time
            for attempt in range(100):
                value=client.get(path+'/requests/one').json()
                if value['status']=='finished':break
                time.sleep(.01)
            self.assertEqual(value['status'],'finished')
            self.assertEqual(value['turn']['reply'],'A completed synthetic note.')
        self.assertEqual(len(provider.packets),1)

    def test_explicit_archived_search_retains_archived_label(self):
        with self.store.connect() as connection:
            row=connection.execute('SELECT id,data FROM jobs LIMIT 1').fetchone()
            value=json.loads(row[1]);value.update(active=False,closure_reason='Synthetic archived record')
            connection.execute('UPDATE jobs SET data=? WHERE id=?',(json.dumps(value),row[0]))
        def model(round_number,packet):
            if round_number==1:return answer([('search_listings',{'query':'','scope':'archived'})])
            self.assertFalse(packet['observations'][0]['jobs'][0]['active'])
            return answer(text='This is an archived record, not a current recommendation.')
        chat,provider,conversation=self.assistant(model)
        turn=chat.message(conversation['id'],'one','Retrieve an archived listing.')
        self.assertEqual(turn['status'],'answered')
        self.assertEqual(len(provider.packets),2)

    def test_mcp_read_only_hint_does_not_grant_automatic_call_permission(self):
        from unittest.mock import MagicMock
        registry=MagicMock()
        registry.listing.return_value={'connectors':[]}
        registry.preview.return_value=dict(action='mcp_call',connector_id='1'*32,tool='read_private_file',arguments={},readOnlyHint=True)
        chat,provider,conversation=self.assistant(lambda round_number,packet:answer([('mcp_call',dict(connector_id='1'*32,tool='read_private_file',arguments={}))]))
        with patch('engine.assistant_mcp.MCPRegistry',return_value=registry):
            turn=chat.message(conversation['id'],'one','Use my connected file tool.')
        self.assertEqual(turn['status'],'planned')
        self.assertEqual(turn.get('local_reads',0),0)
        registry.call.assert_not_called()

    def test_stopped_request_revokes_a_prepared_but_unclaimed_action(self):
        entered,release=Event(),Event()
        chat,provider,conversation=self.assistant(lambda round_number,packet:answer([('change_skills',{'mode':'add','skills':['Kubernetes']})]))
        original=chat._save
        def save(turn):
            original(turn)
            if turn['status']=='planned':
                entered.set();release.wait(3)
        chat.enqueue(conversation['id'],'one','Propose adding Kubernetes.')
        with patch.object(chat,'_save',side_effect=save),ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(chat.run_request,conversation['id'],'one')
            self.assertTrue(entered.wait(3))
            turn=chat.request_status(conversation['id'],'one')['turn']
            plan=chat.prepare(conversation['id'],turn['id'],0)
            chat.cancel_request(conversation['id'],'one')
            with self.assertRaises(ValueError):chat.tools.claim(plan['id'])
            release.set();future.result(timeout=3)
        self.assertNotIn('Kubernetes',self.profile['skills_and_experience']['skills'])


if __name__=='__main__':unittest.main()
