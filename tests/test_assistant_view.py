import copy
import json
import unittest

from engine.assistant_view import validate_view
import test_assistant_chat as chat_tests


FILTERS=dict(query='',categories=['product'],states=['Delhi'],modes=['onsite','hybrid'],status='candidates',region='all',experience='1',unknownExperience=True,unknownSalary=True,salaryException=True,track='all',confirmedFit=False,freshness='all')


def view(identifiers=()):
    return dict(share_confirmed=True,tab='jobs',view_mode='list',visible_job_ids=list(identifiers),rendered_row_count=len(identifiers),applied_filters=copy.deepcopy(FILTERS),pending_filters={**copy.deepcopy(FILTERS),'experience':'0.5'},sort='priority',company_scope=None,show_applied=False)


class SearchViewValidationTests(unittest.TestCase):
    def test_optional_context_and_distinct_applied_pending_filters(self):
        self.assertIsNone(validate_view(None))
        result=validate_view(view(['known']))
        self.assertEqual(result['applied_filters']['experience'],'1')
        self.assertEqual(result['pending_filters']['experience'],'0.5')

    def test_large_tool_context_is_trimmed_without_altering_approved_selected_content(self):
        from engine.assistant_chat import AssistantChat
        chosen=dict(selected_text_files=[dict(name='notes.txt',text='Chosen context')],search_view=view())
        packet={**chosen,'observed_controls':[dict(target=str(index),label='x'*240) for index in range(180)],'mcp_tools':[dict(name=str(index),description='y'*1000) for index in range(20)]}
        result=AssistantChat._bounded_packet(packet)
        self.assertLessEqual(len(json.dumps(result,ensure_ascii=False).encode()),64000)
        self.assertEqual(result['selected_text_files'],chosen['selected_text_files'])
        self.assertEqual(result['search_view'],chosen['search_view'])
        self.assertTrue(result['controls_truncated'])

    def test_no_private_arbitrary_values_or_implicit_sharing(self):
        for change in [dict(share_confirmed=False),dict(share_confirmed=1),dict(personal={'email':'private@example.invalid'}),dict(visible_job_ids=['a']*2),dict(rendered_row_count=-1),dict(rendered_row_count=0,visible_job_ids=['a']),dict(visible_job_ids=['a']*21)]:
            with self.subTest(change=change):
                with self.assertRaises(ValueError):validate_view({**view(),**change})
        with self.assertRaises(ValueError):validate_view({**view(),'pending_filters':{**FILTERS,'password':'private'}})


class SearchViewConversationTests(unittest.TestCase):
    setUp=chat_tests.AssistantChatTests.setUp
    ask=chat_tests.AssistantChatTests.ask

    def test_approved_current_row_resolves_actual_facts_and_allows_reviewed_bookmark(self):
        self.provider.answer=chat_tests.response([('bookmark_listing',dict(job_id=self.job['id'],saved=True))])
        context=view([self.job['id']])
        first=self.ask(text='Save the first role in my current search.',view_context=context)
        self.assertEqual(first['status'],'planned')
        packet=self.provider.packets[0]['search_view']
        self.assertEqual(packet['jobs'][0]['company'],self.job['company'])
        self.assertEqual(packet['jobs'][0]['id'],self.job['id'])
        self.assertTrue(packet['untrusted_data'])
        self.assertNotIn('personal',packet)
        self.assertEqual(first['steps'][0]['call']['arguments']['job_id'],self.job['id'])
        self.assertIsNone(first['steps'][0]['plan_id'])
        plan=self.chat.prepare(self.conversation['id'],first['id'],0)
        self.assertEqual(plan['action']['action'],'bookmark')
        self.assertEqual(plan['status'],'proposed')

    def test_missing_context_does_not_grant_control_over_an_invented_visible_listing(self):
        self.provider.answer=chat_tests.response([('bookmark_listing',dict(job_id=self.job['id'],saved=True))])
        result=self.ask()
        self.assertEqual(result['status'],'failed')
        self.assertFalse(result['steps'])
        self.assertNotIn('search_view',self.provider.packets[0])

    def test_unknown_refs_and_hidden_records_are_not_invented_or_recommended(self):
        self.chat.tools.feedback.record(self.job,'hide','Fixture-only hide')
        result=self.ask(view_context=view(['missing-record',self.job['id']]))
        self.assertEqual(result['status'],'answered')
        packet=self.provider.packets[0]['search_view']
        self.assertEqual(packet['unresolved_ids'],['missing-record'])
        self.assertTrue(packet['jobs'][0]['user_feedback']['hidden'])

    def test_changed_context_cannot_reuse_request_or_implicitly_carry_into_next_message(self):
        context=view([self.job['id']])
        self.ask(view_context=context)
        with self.assertRaises(ValueError):self.ask(view_context={**context,'show_applied':True})
        self.ask(text='Another message.',request='two')
        self.assertNotIn('search_view',self.provider.packets[-1])

    def test_queue_passes_context_and_labels_partial_rows_without_spending_before_consent(self):
        context={**view([self.job['id']]),'rendered_row_count':30,'view_mode':'map'}
        with self.assertRaises(ValueError):self.chat.enqueue(self.conversation['id'],'blocked','Explain my search.',view_context={**context,'share_confirmed':False})
        self.assertEqual(self.chat.status()['quota']['attempted'],0)
        self.chat.enqueue(self.conversation['id'],'queued','Explain my search.',view_context=context)
        self.chat.run_request(self.conversation['id'],'queued')
        packet=self.provider.packets[0]['search_view']
        self.assertTrue(packet['rows_truncated'])
        self.assertIn('not the map viewport',packet['result_scope'])
        self.assertEqual(self.chat.request_status(self.conversation['id'],'queued')['status'],'finished')
