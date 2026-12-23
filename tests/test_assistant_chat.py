import copy
import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from api.assistant_chat import assistant_chat_router
from api.site_assistant import site_assistant_router
from engine.assistant_chat import AssistantChat
from engine.assistant_model import GeminiConversationProvider, ModelUnavailable, gate
from engine.discovery import DiscoveryStore
from engine.site_assistant import profile_revision
from test_discovery import PROFILE, SOURCE, job

CLOCK=datetime(2026,12,4,10,tzinfo=timezone.utc)


def response(calls=None,reply='Here is a plan for review.',clarify=False):
    return dict(reply=reply,needs_clarification=clarify,calls=[dict(tool=name,arguments_json=json.dumps(arguments)) for name,arguments in (calls or [])])


class Provider:
    def __init__(self):
        self.packets=[]
        self.answer=response(reply='Here is a useful draft. No actions have been performed.')

    def generate(self,model,packet):
        self.packets.append(copy.deepcopy(packet))
        if isinstance(self.answer,Exception):
            raise self.answer
        return copy.deepcopy(self.answer)


class AssistantChatTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.store=DiscoveryStore(Path(temporary.name)/'test.db')
        self.profile=copy.deepcopy(PROFILE)
        self.profile['personal']={'email':'private-candidate@example.invalid'}
        self.store.save_source(SOURCE,[job()],self.profile)
        self.job=self.store.snapshot(self.profile)['jobs'][0]
        self.provider=Provider()
        self.chat=AssistantChat(self.store,lambda:self.profile,self.provider,lambda:CLOCK)
        self.environment=patch.dict(os.environ,{'GEMINI_API_KEY':'fixture-server-key','GEMINI_MODEL':'gemini-3.5-flash-lite'})
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.chat.configure(dict(model='gemini-3.5-flash-lite',enabled=True,billing_disabled_confirmed=True,sharing_confirmed=True))
        self.conversation=self.chat.create()

    def ask(self,text='Help me write a clear project plan.',request='one',**kwargs):
        return self.chat.message(self.conversation['id'],request,text,**kwargs)

    def test_general_writing_persists_and_duplicate_request_does_not_call_twice(self):
        first=self.ask()
        self.assertEqual(first['status'],'answered')
        self.assertEqual(self.ask(),first)
        self.assertEqual(len(self.provider.packets),1)
        reloaded=AssistantChat(self.store,lambda:self.profile,self.provider,lambda:CLOCK)
        self.assertEqual(reloaded.get(self.conversation['id'])['turns'][0]['reply'],first['reply'])
        self.assertEqual(self.chat.status()['quota']['attempted'],1)
        with self.assertRaises(ValueError):self.ask('Different content with the same request ID.')
        self.assertEqual(len(self.provider.packets),1)

    def test_disabled_billing_sharing_model_and_expiry_gates_prevent_provider_calls(self):
        configuration=self.chat.status()['settings']
        for update in [dict(enabled=False),dict(billing_disabled_confirmed=False),dict(sharing_confirmed=False),dict(model='unknown-paid-model')]:
            with self.subTest(update=update):
                self.store.meta('assistant_chat_settings',{**configuration,**update})
                with self.assertRaises(ModelUnavailable):
                    self.ask(request=str(update))
        self.assertFalse(self.provider.packets)
        self.assertFalse(gate(configuration,datetime(2027,1,1,tzinfo=timezone.utc),key='fixture-key')['ready'])

    def test_model_switch_resets_confirmations_instead_of_upgrading(self):
        value=self.chat.configure(dict(model='different-model',enabled=True,billing_disabled_confirmed=True,sharing_confirmed=True))
        self.assertFalse(value['settings']['enabled'])
        self.assertFalse(value['settings']['billing_disabled_confirmed'])
        self.assertFalse(value['settings']['sharing_confirmed'])

    def test_strict_tools_reject_invented_shell_and_listing_ids(self):
        for index,calls in enumerate([[('run_shell',{'command':'anything'})],[('inspect_listing',{'job_id':'invented'})],
                                      [('website_control',{'target':'invented','operation':'click'})]]):
            self.provider.answer=response(calls)
            value=self.ask(request='invalid-'+str(index))
            self.assertEqual(value['status'],'failed')
            self.assertFalse(value['steps'])
        with self.store.connect() as connection:
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM site_assistant_plans').fetchone()[0],0)

    def test_skill_plan_is_not_executed_and_prepare_is_idempotent_across_threads(self):
        before=copy.deepcopy(self.profile)
        self.provider.answer=response([('change_skills',dict(mode='add',skills=['Kubernetes']))])
        turn=self.ask('Please include Kubernetes in my saved skill set.')
        self.assertEqual(self.profile,before)
        with ThreadPoolExecutor(max_workers=2) as pool:
            values=list(pool.map(lambda unused:self.chat.prepare(self.conversation['id'],turn['id'],0),range(2)))
        self.assertEqual(values[0]['id'],values[1]['id'])
        self.assertEqual(values[0]['action']['after'][-1],'Kubernetes')
        self.assertEqual(self.profile,before)
        with self.store.connect() as connection:
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM site_assistant_plans').fetchone()[0],1)

    def test_actual_execution_uses_existing_approval_route_and_preserves_profile(self):
        async def update(value,expected_revision):
            if expected_revision!=profile_revision(self.profile):raise HTTPException(409,'Profile changed')
            self.profile=value
        app=FastAPI();app.include_router(site_assistant_router(self.store,lambda:self.profile,update))
        self.provider.answer=response([('change_skills',dict(mode='add',skills=['Docker'])),('change_skills',dict(mode='add',skills=['Kubernetes']))])
        turn=self.ask('Add Docker, then add Kubernetes.')
        with self.assertRaises(ValueError):
            self.chat.prepare(self.conversation['id'],turn['id'],1)
        plan=self.chat.prepare(self.conversation['id'],turn['id'],0)
        client=TestClient(app)
        value=client.post('/api/site-assistant/execute',json={'plan_id':plan['id'],'confirmed':True})
        self.assertEqual(value.status_code,200,value.text)
        second=self.chat.prepare(self.conversation['id'],turn['id'],1)
        self.assertIn('Docker',second['action']['before'])
        self.assertIn('Kubernetes',second['action']['after'])
        self.assertNotIn('Kubernetes',self.profile['skills_and_experience']['skills'])
        self.assertEqual(self.profile['personal']['email'],'private-candidate@example.invalid')

    def test_followup_context_contains_actual_recorded_outcome_not_full_profile(self):
        self.provider.answer=response([('inspect_listing',{'job_id':self.job['id']})])
        turn=self.ask('Explain this listing.',job_id=self.job['id'])
        plan=self.chat.prepare(self.conversation['id'],turn['id'],0)
        claimed=self.chat.tools.claim(plan['id'])
        self.chat.tools.finish(claimed,dict(message='Stored listing inspected',job=self.job))
        self.provider.answer=response(reply='That fact is not supplied by the employer.')
        self.ask('Does that job disclose pay?',request='followup')
        packet=self.provider.packets[-1]
        self.assertTrue(any(item.get('status')=='completed' for item in packet['recent_context']))
        self.assertNotIn('private-candidate@example.invalid',json.dumps(packet))
        self.assertNotIn('personal',packet)

    def test_control_values_and_duplicate_references_are_not_uploaded(self):
        for controls in [[dict(target='query',value='secret')],[dict(target='query'),dict(target='query')]]:
            with self.assertRaises(ValueError):self.ask(controls=controls)
        self.assertFalse(self.provider.packets)

    def test_quota_attempts_fail_closed_without_automatic_provider_retry(self):
        self.provider.answer=ModelUnavailable('quota_exhausted')
        first=self.ask()
        self.assertEqual(first['status'],'failed')
        with self.assertRaises(ModelUnavailable):self.ask(request='next')
        self.assertEqual(len(self.provider.packets),1)
        self.assertTrue(self.chat.status()['quota']['provider_exhausted'])

    def test_api_does_not_enable_ai_or_execute_tools_by_creating_a_chat(self):
        app=FastAPI();app.include_router(assistant_chat_router(self.store,lambda:self.profile,self.provider))
        client=TestClient(app)
        conversation=client.post('/api/site-assistant/chat/conversations',json={})
        self.assertEqual(conversation.status_code,200)
        self.assertFalse(self.provider.packets)
        invalid=client.post('/api/site-assistant/chat/settings',json={'api_key':'not-accepted'})
        self.assertEqual(invalid.status_code,422)

    def test_delete_chat_removes_messages_but_does_not_reset_quota(self):
        self.ask()
        value=self.chat.delete(self.conversation['id'])
        self.assertTrue(value['deleted'])
        self.assertEqual(self.chat.listing(),[])
        self.assertEqual(self.chat.status()['quota']['attempted'],1)
        with self.assertRaises(ValueError):self.chat.get(self.conversation['id'])


class GeminiProviderTests(unittest.TestCase):
    def test_bounded_text_request_has_no_grounding_or_embedded_key(self):
        requests=[]
        def transport(request):
            requests.append(request)
            answer=response(reply='A factual draft.')
            return httpx.Response(200,json={'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':json.dumps(answer)}]}}]})
        with patch.dict(os.environ,{'GEMINI_API_KEY':'fixture-secret-key'}):
            value=GeminiConversationProvider(httpx.MockTransport(transport)).generate('gemini-3.5-flash-lite',{'request':'Draft a short note.'})
        self.assertEqual(value['reply'],'A factual draft.')
        payload=json.loads(requests[0].content)
        self.assertNotIn('tools',payload)
        self.assertNotIn('fixture-secret-key',requests[0].content.decode())
        self.assertEqual(requests[0].headers['x-goog-api-key'],'fixture-secret-key')


if __name__=='__main__':unittest.main()
