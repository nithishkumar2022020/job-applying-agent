"""Synthetic local PDF workspace workflow; no real candidate data or employers."""
import argparse
import os
import socket
import tempfile
import time
from pathlib import Path
from threading import Thread
from unittest.mock import patch

import uvicorn
from playwright.sync_api import sync_playwright
from seed_workspace import fixture_store


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--executable',required=True)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory)
        store,profile=fixture_store(root/'jobs.db')
        profile['personal']={'full_name':'Synthetic Candidate','email':'candidate@example.invalid'}
        profile['career_details']['current_notice_period_days']=0
        profile['skills_and_experience']['internship_months_minimum']=6
        with patch.dict(os.environ,ROLEATLAS_DISCOVERY_DB=str(store.path),ROLEATLAS_APPLICATIONS_DB=str(root/'applications.db'),ROLEATLAS_BACKGROUND='0'):
            from api import server
            original=server.load_config
            listener=socket.socket();listener.bind(('127.0.0.1',0))
            url='http://127.0.0.1:'+str(listener.getsockname()[1])
            service=uvicorn.Server(uvicorn.Config(server.app,log_level='error'))
            with patch.object(server,'load_config',side_effect=lambda name:profile if name=='profile' else original(name)):
                thread=Thread(target=service.run,kwargs={'sockets':[listener]},daemon=True);thread.start()
                for attempt in range(100):
                    if service.started:break
                    time.sleep(.05)
                try:
                    with sync_playwright() as runner:
                        browser=runner.chromium.launch(headless=True,executable_path=args.executable)
                        page=browser.new_page(viewport={'width':1440,'height':1000})
                        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
                        page.route('**/*',lambda route:route.continue_() if route.request.url.startswith(url) else route.abort())
                        page.goto(url);page.wait_for_selector('#results article.job')
                        page.locator('#results article.job').first.click(position={'x':6,'y':8})
                        page.locator('[data-prepare-documents]').click()
                        page.wait_for_function('!document.getElementById("documentsSeed").disabled')
                        page.evaluate('''() => {
                            const panel=document.querySelector('.document-workspace');
                            const originalScroll=panel.scrollIntoView;
                            let opens=0;
                            panel.scrollIntoView=()=>{opens+=1;};
                            try {
                                const jobId=document.getElementById('documentJob').value;
                                if(!jobId)throw new Error('Click hook did not select a job');
                                for(const [target,bubbles] of [[window,false],[document,false],[document,true]]){
                                    document.getElementById('documentJob').value='';
                                    const before=opens;
                                    const event=new CustomEvent('roleatlas-prepare-documents',{detail:{jobId},bubbles});
                                    target.dispatchEvent(event);
                                    if(opens!==before+1)throw new Error('Prepare event was ignored or handled twice');
                                    if(document.getElementById('documentJob').value!==jobId||state.tab!=='assistant')throw new Error('Prepare event did not open the selected job');
                                    target.dispatchEvent(event);
                                    if(opens!==before+1)throw new Error('Same event was handled again');
                                }
                                const before=opens;
                                for(const detail of [null,{}, {jobId:42},{jobId:' '}])window.dispatchEvent(new CustomEvent('roleatlas-prepare-documents',{detail}));
                                if(opens!==before)throw new Error('Malformed prepare event was handled');
                            } finally {panel.scrollIntoView=originalScroll;}
                        }''')
                        page.locator('#documentsSeed').click()
                        page.wait_for_selector('[data-document-fact]',state='attached')
                        assert not page.locator('[data-document-fact]:checked').count()
                        page.locator('.document-workspace > details > summary').click()
                        for checkbox in page.locator('[data-document-fact]').all():checkbox.check()
                        page.locator('#documentTruth').check();page.locator('#documentsConfirm').click()
                        page.wait_for_function('!document.getElementById("documentsPrepare").disabled')
                        page.locator('#documentsPrepare').click()
                        page.wait_for_selector('#documentReviewed')
                        assert page.locator('#documentDraft a[href$=".pdf"]').count()==2
                        assert page.locator('#documentsApprove').is_disabled()
                        page.locator('#documentReviewed').check();page.locator('#documentsApprove').click()
                        page.wait_for_selector('[data-doc-download]')
                        assert page.locator('[data-doc-download]').count()==3
                        assert 'Not submitted' in page.locator('#documentDraft').inner_text()
                        assert 'Work history is incomplete' in page.locator('#documentDraft').inner_text()
                        assert page.locator('.document-matrix').count()==1
                        saved_pair=page.locator('#documentHistory').input_value()
                        first_source=page.locator('.document-fact-source').first
                        first_source.locator('summary').click()
                        excerpt=first_source.locator('pre').text_content()
                        first_source.locator('textarea').fill('Synthetic Corrected Candidate')
                        page.locator('#documentTruth').check()
                        assert page.locator('#documentsConfirm').is_disabled()
                        assert page.locator('#documentsPrepare').is_disabled()
                        first_source.get_by_role('button',name='Save correction for review').click()
                        page.wait_for_function('document.getElementById("documentDraft").textContent.includes("Facts changed")')
                        assert page.locator('[data-document-fact]').first.is_checked() is False
                        assert page.locator('.document-fact-source').first.locator('pre').text_content()==excerpt
                        page.locator('#documentHistory').select_option(saved_pair)
                        page.wait_for_selector('.record-warning',state='attached')
                        assert page.locator('[data-doc-download]').count()==0
                        for checkbox in page.locator('[data-document-fact]').all():checkbox.check()
                        page.locator('#documentTruth').check();page.locator('#documentsConfirm').click()
                        page.wait_for_function('!document.getElementById("documentsPrepare").disabled')
                        page.locator('#documentsPrepare').click()
                        page.wait_for_selector('#documentReviewed')
                        page.locator('#documentReviewed').check();page.locator('#documentsApprove').click()
                        page.wait_for_selector('[data-doc-download]')
                        for theme in ('dark','light'):
                            page.evaluate('(theme)=>document.documentElement.dataset.theme=theme',theme)
                            for width in (1440,768,390):
                                page.set_viewport_size({'width':width,'height':1000})
                                page.locator('#documentDraft > details').last.locator('summary').first.click() if not page.locator('#documentDraft > details').last.evaluate('(element)=>element.open') else None
                                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'),(theme,width)
                        source_pair=page.locator('#documentHistory').input_value()
                        def supplied_resume_view(route):
                            response=route.fetch()
                            value=response.json()
                            value['resume_source']={'pages':2,'tailored':False,'facts_reconciled':False}
                            value['resume_rendering']='fresh_latex_compilation'
                            value['local_archive']={'path':'/private/fixture/job application documents/Synthetic Company/'+('version-'*20)+'/draft','status':'draft'}
                            route.fulfill(json=value)
                        page.route(url+'/api/documents/drafts/'+source_pair,supplied_resume_view)
                        page.locator('#documentHistory').select_option(source_pair)
                        page.get_by_text('Confirmed facts for cover letter and role analysis',exact=True).wait_for(state='attached')
                        assert 'not tailored to this job' in page.locator('#documentDraft').inner_text()
                        assert 'freshly compiled from your pinned LaTeX source' in page.locator('#documentDraft').inner_text()
                        assert 'Saved locally:' in page.locator('#documentDraft').inner_text()
                        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
                        assert 'not a claim-by-claim audit' in page.locator('#documentDraft').inner_text()
                        assert 'Resume omissions are shown in full' not in page.locator('#documentDraft').inner_text()
                        page.get_by_role('button',name='Revoke document approval').click()
                        page.wait_for_function('!document.querySelector("[data-doc-download]")')
                        assert 'revoked' in page.locator('#documentDraft').inner_text()
                        assert not errors,errors
                        browser.close()
                finally:
                    service.should_exit=True;thread.join(timeout=5);listener.close()
    print('PASS: synthetic PDF pair, source-preserving edit/reconfirmation, stale history, requirement matrix, approval/revoke, both themes/mobile; no external requests or submissions')


if __name__=='__main__':main()
