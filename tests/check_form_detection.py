"""Dynamic visible-form detection with mocked extension messaging; no employer traffic."""
import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE=Path(__file__).resolve().parent.parent


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--executable',required=True);args=parser.parse_args()
    with sync_playwright() as runner:
        browser=runner.chromium.launch(headless=True,executable_path=args.executable)
        page=browser.new_page()
        page.route('**/*',lambda route:route.fulfill(status=200,content_type='text/html',body='<title>Fixture</title><main></main>'))
        page.add_init_script("window.messages=[];window.chrome={runtime:{getURL:path=>'chrome-extension://fixture/'+path,sendMessage:async message=>{window.messages.push(message);return {opened:false,available:true}},onMessage:{addListener:listener=>window.stopDetector=listener}}}")
        page.goto('https://employer.example.invalid/application')
        page.add_script_tag(content=(BASE/'extension/form-assistant.js').read_text())
        page.wait_for_timeout(650);assert page.evaluate('window.messages.filter(item=>item.type===\"roleatlas-form-detected\").length')==0
        page.locator('main').evaluate("node=>node.innerHTML='<form><h2>Contact us</h2><label>Name<input></label><label>Email<input type=email></label></form>'")
        page.wait_for_timeout(650);assert page.evaluate('window.messages.filter(item=>item.type===\"roleatlas-form-detected\").length')==0
        page.locator('main').evaluate("node=>node.innerHTML='<form><h2>Job application</h2><label>Name<input value=private-name></label><label>Email<input type=email value=private-email></label><label>Resume<input type=file></label></form>'")
        page.wait_for_function('window.messages.filter(item=>item.type==="roleatlas-form-detected").length===1')
        assert page.locator('#roleatlas-form-assistant').count()==1
        assert set(page.evaluate('window.messages.find(item=>item.type==="roleatlas-form-detected")'))=={'type','form_signature'}
        assert 'private' not in str(page.evaluate('window.messages'))
        page.locator('form').evaluate("node=>node.appendChild(document.createElement('span'))")
        page.wait_for_timeout(650);assert page.evaluate('window.messages.filter(item=>item.type===\"roleatlas-form-detected\").length')==1
        page.evaluate("window.stopDetector({type:'roleatlas-disable-detector'})")
        assert page.locator('#roleatlas-form-assistant').count()==0
        page.locator('main').evaluate("node=>node.innerHTML='<div data-automation-id=applyFlowPage><h2>My Information</h2><label>Given name<input name=firstName></label><label>Family name<input name=lastName></label></div>'")
        page.add_script_tag(content=(BASE/'extension/form-assistant.js').read_text())
        page.wait_for_function('window.messages.filter(item=>item.type==="roleatlas-form-detected").length===2')
        assert page.locator('#roleatlas-form-assistant').count()==1
        browser.close()
    print('PASS: dynamic application form prompts automatically, contact forms ignored, no values transmitted, no repeated mutation prompts, disable stops detection; browser-popup open is mocked separately')


if __name__=='__main__':main()
