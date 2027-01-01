"""Production layout boundaries with long histories and populated scroll areas."""
from webview_fixture import WebviewFixture, NATIVE
import json

with WebviewFixture(__file__) as harness:
    ARTIFACTS = harness.artifacts
    GLib = harness.GLib
    WebKit2 = harness.WebKit2
    checks = harness.checks
    js = harness.js
    manager = harness.manager
    pump = harness.pump
    route = harness.route
    server = harness.server
    test = harness.test
    view = harness.view
    window = harness.window

    extra = r"""
    bridge.startupUpdateAvailable=false;
    bridge.historyFixture=Array.from({length:18},(_,n)=>({id:n+1,game:'Long session fixture',started_unix:1789300000-n*86400,duration_seconds:8640,average_fps:67,timeline:Array.from({length:1800},(_,i)=>({elapsed_seconds:i*8640/1799,fps:i%37<4?0:110+Math.sin(i/12)*20,frame_time_ms:i%37<4?100:9+Math.sin(i/12),cpu_temperature_celsius:60+i%8,gpu_temperature_celsius:70+i%8,cpu_utilization_percent:i%100,gpu_utilization_percent:(i*3)%100}))}));
    bridge.clips=Array.from({length:18},(_,i)=>({file_name:`redunar-replay-long-capture-${i}.mkv`,title:`Capture ${i+1}`,game_name:'Local fixture',bytes:68000000,modified_unix_ns:String(1789300000000000000n-BigInt(i)*1000000000n),duration_seconds:30}));
    games.push(...Array.from({length:16},(_,i)=>({...games[1],id:String(i+3),name:`Installed fixture ${i+3}`})));
    window.layoutBounds=()=>{
     const owner=q('.window-content');
     check(owner.scrollWidth<=owner.clientWidth,'horizontal page overflow');
     check(qa('#workspace h1').length===1&&q('#workspace h1').getBoundingClientRect().width>0,'one visible page heading');
     const sidebar=q('.sidebar').getBoundingClientRect(),header=q('.window-titlebar').getBoundingClientRect();
     check(sidebar.top===header.bottom&&sidebar.bottom<=innerHeight,'native sidebar bounds');
    };
    window.plotBounds=()=>{
     const frame=q('.hp-plot').getBoundingClientRect(),svg=q('.hp-chart'),plot=svg.getBoundingClientRect();
     check(plot.height>0&&plot.top>=frame.top&&plot.bottom<=frame.bottom,'SVG fits plot frame');
     const traces=qa('.hp-chart > path[stroke-linejoin]');
     check(traces.length>0,'recorded series drawn');
     for(const element of [...traces,...qa('.hp-chart > text')]){
      const r=element.getBoundingClientRect();
      check(r.top>=plot.top-1&&r.bottom<=plot.bottom+1&&r.left>=plot.left-1&&r.right<=plot.right+1,'plot contains '+element.tagName+' '+element.textContent+' '+JSON.stringify(r)+' in '+JSON.stringify(plot));
     }
     return traces;
    };
    window.dialogBounds=(mustFit=true)=>{
     const dialog=q('#dialog'),style=getComputedStyle(dialog),footer=dialog.querySelector('.dialog-actions');
     const box=dialog.getBoundingClientRect(),actions=footer.getBoundingClientRect();
     check(dialog.open,'dialog open');
     const head=dialog.querySelector('.dialog-head'),body=q('#dialog-body');
     check(getComputedStyle(head).paddingLeft===getComputedStyle(body).paddingLeft,'heading and body align');
     check(dialog.scrollWidth<=dialog.clientWidth,'no horizontal dialog overflow');
     if(mustFit)check(dialog.scrollHeight<=dialog.clientHeight,'short dialog needs no vertical scrolling');
     check(actions.left>=box.left&&actions.right<=box.right,'actions inset inside dialog');
     const buttons=[...footer.querySelectorAll('button:not([hidden])')];
     const stacked=innerWidth<=480;
     check(buttons.length>=2,'dialog offers a choice');
     buttons.forEach((button,index)=>{
      const rect=button.getBoundingClientRect();
      check(rect.height>=40&&rect.left>=actions.left-1&&rect.right<=actions.right+1,'action target fits');
      if(index){
       const prev=buttons[index-1].getBoundingClientRect();
       check((stacked?prev.top-rect.bottom:rect.left-prev.right)>=9,'separate action targets');
      }
      check(button.scrollWidth<=button.clientWidth,'action label fits');
     });
     const center=(actions.left+actions.right)/2;
     const rects=buttons.map(button=>button.getBoundingClientRect());
     if(stacked)check(rects.every(rect=>Math.abs(center-(rect.left+rect.right)/2)<1),'centered stacked actions');
     else check(Math.abs(center-(rects[0].left+rects.at(-1).right)/2)<1,'centered action group');
     check(style.boxShadow!=='none'&&style.borderRadius==='16px','rounded dialog with shadow');
     check(getComputedStyle(q('#dialog-title')).fontSize==='20px'&&getComputedStyle(head).textAlign==='center','centered heading');
     check(getComputedStyle(footer).gap==='10px'&&getComputedStyle(footer).borderTopWidth==='0px','separate footer buttons');
     check(head.querySelector('button.dialog-close[type=button][data-close][aria-label]'),'named close button');
    };
    """
    manager.add_script(WebKit2.UserScript.new(extra,WebKit2.UserContentInjectedFrames.TOP_FRAME,WebKit2.UserScriptInjectionTime.START,None,None))

    capture = harness.snap

    try:
        window.resize(2560,1440)
        view.load_uri(f'http://127.0.0.1:{server.server_port}/#history')
        harness.wait_for("window.q&&q('.hp-chart > path[stroke-linejoin]')")
        js("""Promise.all([document.fonts.load('14px Space'),document.fonts.load('12px Plex')])
          .then(faces=>window.layoutFontsReady=faces.every(group=>group.some(face=>face.status==='loaded')));""")
        harness.wait_for("window.layoutFontsReady")
        test('Both bundled workspace fonts load', "check(window.layoutFontsReady,'Space and Plex loaded');")
        for width,height in [(2560,1440),(1920,1080),(1440,900),(1040,800),(640,720)]:
            window.resize(width,height);pump(400)
            test(f'History plot stays inside its frame at {width}px', """
              layoutBounds();
              const traces=plotBounds();
              const zero=qa('.hp-chart > text').find(label=>label.textContent==='0');
              const point=traces[0].getPointAtLength(0);
              check(zero&&Math.abs(point.y+4-zero.y.baseVal[0].value)<1,'zero FPS coincides with the zero grid line');
              check(traces.reduce((n,line)=>n+line.getAttribute('d').match(/[ML]/g).length,0)===1800,'all recorded observations retained');
            """)
        window.resize(2560,1440);pump(400)
        test('History reserves a scrollbar channel beside session borders', "const list=q('.hp-sessions'),row=list.querySelector('.hp-row'),viewport=list.getBoundingClientRect(),card=row.getBoundingClientRect();check(list.scrollHeight>list.clientHeight,'populated session rail');check(viewport.right-card.right>=4,'card inset beside scrollbar');list.scrollTop=list.scrollHeight;check(list.scrollTop>0,'native list scrolling');")
        capture('history-wide-populated')
        js("q('.hp-plot').scrollIntoView({block:'start'})")
        capture('history-wide-plot')
        for metric in ['frame-time','temperature','utilization','fps']:
            js("click('[data-plot-metric="+metric+"]')");pump(650)
            test('History '+metric+' keeps its plot and ticks inside the frame', "plotBounds();check(q('[data-plot-metric="+metric+"]').getAttribute('aria-pressed')==='true','metric selected');")
        for width,height in [(2560,1440),(1280,900),(640,800)]:
            window.resize(width,height);pump(350)
            for page in ['overview','library','global','replay','settings','history']:
                route(page);pump(300)
                test(f'{page} keeps shared shell and page bounds at {width}px', 'layoutBounds();')
                if width==1280:capture(page+'-populated')
        window.resize(1440,1000);pump(400);route('library')
        test('Library keeps the complete game row clear of its scrollbar', "click('#choose-game');const list=q('#library-list'),row=list.querySelector('.pick-entry');check(list.scrollHeight>list.clientHeight,'populated game rail');check(list.getBoundingClientRect().right-row.getBoundingClientRect().right>=21.9,'game card clear of overlay scrollbar');check(q('#game-picker').getBoundingClientRect().right-list.getBoundingClientRect().right>=14,'inset scrollbar');click('#choose-game');")
        route('replay')
        test('The video meets the rounded editor header with square top corners', "const stage=getComputedStyle(q('.native-video-stage'));check(stage.borderTopLeftRadius==='0px'&&stage.borderTopRightRadius==='0px','square video corners');check(parseFloat(getComputedStyle(q('.editor')).borderTopLeftRadius)>0,'editor shell stays rounded');const list=q('.clip-list'),row=list.querySelector('.clip-card');check(list.scrollHeight>list.clientHeight,'populated clip rail');check(list.getBoundingClientRect().right-row.getBoundingClientRect().right>=21.9,'clip card clear of overlay scrollbar');")
        capture('replay-square-video')
        window.resize(640,720);pump(350)
        test('Replay exposes filters when the browser spans the page', "check(q('.clip-filter-panel').open&&!q('.clip-filter-panel summary').getClientRects().length,'filters visible without a disclosure');")
        window.resize(360,720);pump(350)
        test('Replay restores the disclosure when the browser narrows', "check(!q('.clip-filter-panel').open&&q('.clip-filter-panel summary').getBoundingClientRect().height>0,'compact filters');check(!bridge.errors.length,bridge.errors.join('; '));")
        window.resize(1440,1000);pump(350)
        for action,label in [('delete-selected-clip','trash'),('edit-clip-filename','filename'),('compress-selected-clip','compression')]:
            js("click('[data-action="+action+"]')");pump(350)
            test(label+' dialog fits without either scrollbar', "dialogBounds();check(document.activeElement===q('#dialog-title'),'neutral initial focus');")
            if label=='compression':
                test('Compression uses the same shell and footer as other dialogs', "const dialog=q('#dialog');check(Math.abs(dialog.getBoundingClientRect().width-520)<1,'compression section width');check(getComputedStyle(dialog).borderTopLeftRadius==='16px','shared shell radius');")
            capture(label+'-dialog')
            window.resize(360,320);pump(350)
            test(label+' dialog has only vertical overflow in a short window', 'dialogBounds(false);')
            js("q('#dialog-error').hidden=false;q('#dialog-error').textContent='Cannot save '+('f'.repeat(240))+'.mkv';")
            test(label+' dialog wraps long failure details without horizontal scrolling', 'dialogBounds(false);')
            capture(label+'-dialog-short')
            test(label+' closes from the header', "click('#dialog .dialog-close');check(!q('#dialog').open,'dialog closed');")
            window.resize(1440,1000);pump(350)
        test('Layout checks leave no uncaught application error', "check(bridge.errors.length===0,bridge.errors.join('; '));")
        (ARTIFACTS/'layout-checks.json').write_text(json.dumps(checks,indent=2)+'\n')
        print(f'PASS: {len(checks)} layout checks. Screenshots: {ARTIFACTS}')
    finally:
        harness.close()
