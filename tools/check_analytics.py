"""Exercise production analytics guards without sending any real analytics.

All page/assets and the Cloudflare module are intercepted locally. Install
Playwright and its Chromium browser, or supply an installed browser executable.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
import mimetypes
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SDK = 'https://static.cloudflareinsights.com/beacon.min.js'
TOKEN = '007b6c670f084ff98899a883aaeab84b'
PRODUCTION = 'https://kyttmacmanus.github.io/career-timeline/'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'test-results/analytics.json')
    parser.add_argument('--browser-executable',type=Path)
    args=parser.parse_args()
    output=args.output.resolve()
    assert output.is_relative_to((ROOT/'test-results').resolve()),'Generated QA belongs in ignored test-results'
    report=dict(started_utc=datetime.now(timezone.utc).isoformat(),passed=False,cases=[],failures=[],real_analytics_requests=0)
    cases=[
        ('production',PRODUCTION,{},True),
        ('ordinary-queries',PRODUCTION+'index.html?view=all&year=2025&v=review#timeline',{},True),
        ('single-loader',PRODUCTION,{'twice':True},True),
        ('sdk-unavailable',PRODUCTION,{'blocked':True},True),
        ('webdriver',PRODUCTION,{'webdriver':True},False),
        ('do-not-track',PRODUCTION,{'dnt':'1'},False),
        ('global-privacy-control',PRODUCTION,{'gpc':True},False),
        ('explicit-opt-out',PRODUCTION+'?analytics=off',{},False),
        ('other-project','https://kyttmacmanus.github.io/usgrids-2020-atlas/',{},False),
        ('other-host','https://example.org/career-timeline/',{},False),
        ('local-preview','http://127.0.0.1:8768/career-timeline/',{},False),
        ('http-upgraded-by-hsts','http://kyttmacmanus.github.io/career-timeline/',{'hsts':True},True),
        ('unknown-route',PRODUCTION+'not-a-page',{},False),
    ]
    with sync_playwright() as playwright:
        executable=args.browser_executable
        default_edge=Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe')
        if executable is None and default_edge.is_file():executable=default_edge
        browser=playwright.chromium.launch(headless=True,**({'executable_path':str(executable)} if executable else {}))
        for name,url,options,expected in cases:
            print('Checking analytics '+name,flush=True)
            context=browser.new_context(viewport={'width':390,'height':844})
            context.add_init_script("Object.defineProperty(navigator,'webdriver',{get:()=>"+('true' if options.get('webdriver') else 'false')+"});")
            if options.get('dnt'):context.add_init_script("Object.defineProperty(navigator,'doNotTrack',{get:()=> '1'});")
            if options.get('gpc'):context.add_init_script("Object.defineProperty(navigator,'globalPrivacyControl',{get:()=>true});")
            observed={'sdk':[],'unexpected':[],'errors':[]}
            origin=urlsplit(url)
            def route(request_route):
                request=request_route.request
                if request.url==SDK:
                    observed['sdk'].append(request.url)
                    if options.get('blocked'):request_route.abort()
                    else:request_route.fulfill(status=200,content_type='application/javascript',headers={'Access-Control-Allow-Origin':'*'},body='window.__careerAnalyticsStubLoaded=(window.__careerAnalyticsStubLoaded||0)+1;')
                    return
                target=urlsplit(request.url)
                if target.netloc==origin.netloc:
                    raw=unquote(target.path)
                    if '/assets/' in raw:relative='assets/'+raw.split('/assets/',1)[1]
                    else:relative='index.html'
                    path=(ROOT/relative).resolve()
                    if path.is_relative_to(ROOT) and path.is_file():
                        request_route.fulfill(status=200,content_type=mimetypes.guess_type(path.name)[0] or 'application/octet-stream',body=path.read_bytes())
                        return
                observed['unexpected'].append(request.url)
                request_route.abort()
            context.route('**/*',route)
            page=context.new_page();page.on('pageerror',lambda error:observed['errors'].append(str(error)))
            result={'name':name,'expected_sdk':expected,'passed':False}
            try:
                page.goto(url,wait_until='networkidle')
                if options.get('twice'):page.add_script_tag(content=(ROOT/'assets/analytics.js').read_text(encoding='utf-8'))
                page.wait_for_timeout(100)
                assert len(observed['sdk'])==(1 if expected else 0),observed
                assert not observed['unexpected'] and not observed['errors'],observed
                if options.get('hsts'):assert page.url.startswith('https:'),'GitHub Pages HSTS should upgrade the HTTP navigation'
                assert page.locator('h1').count()==1 and page.locator('.timeline-item').count()>0
                if expected:
                    tag=page.locator('#career-cloudflare-beacon')
                    assert tag.count()==1 and tag.get_attribute('type')=='module'
                    assert json.loads(tag.get_attribute('data-cf-beacon'))=={'token':TOKEN,'spa':False}
                    assert tag.get_attribute('referrerpolicy')=='origin'
                if options.get('blocked'):
                    page.locator('[data-view="all"]').click()
                    page.select_option('#year-filter','2025')
                    assert page.locator('.timeline-item').count()>0
                result['passed']=True
            except Exception as error:report['failures'].append({'name':name,'error':str(error)})
            result['sdk_requests']=len(observed['sdk'])
            report['cases'].append(result)
            context.close()
        # github.io is HSTS-preloaded, so an HTTP navigation upgrades before JS.
        # Exercise the protocol guard directly with a synthetic HTTP location.
        page=browser.new_page()
        blocked=page.evaluate('''source => {
          let appended=0;
          const fakeDocument={getElementById:()=>null,createElement:()=>({setAttribute:()=>{}}),head:{append:()=>appended++}};
          new Function('location','navigator','window','document',source)(
            {protocol:'http:',hostname:'kyttmacmanus.github.io',pathname:'/career-timeline/',search:''}, {}, {}, fakeDocument);
          return appended===0;
        }''',(ROOT/'assets/analytics.js').read_text(encoding='utf-8'))
        report['cases'].append({'name':'direct-http-protocol-guard','passed':blocked,'sdk_requests':0})
        if not blocked:report['failures'].append({'name':'direct-http-protocol-guard','error':'HTTP context appended analytics'})
        page.close()
        browser.close()
    report['passed']=not report['failures'] and all(row['passed'] for row in report['cases'])
    report['finished_utc']=datetime.now(timezone.utc).isoformat()
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'passed':report['passed'],'cases':len(report['cases']),'failures':report['failures'],'real_analytics_requests':0}))
    return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
