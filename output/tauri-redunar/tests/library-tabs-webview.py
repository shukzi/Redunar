"""Library drafts and Steam checks in the launch settings dialog."""
from webview_fixture import WebviewFixture, NATIVE
import json

with WebviewFixture(__file__) as harness:
    ARTIFACTS = harness.artifacts
    WebKit2 = harness.WebKit2
    checks = harness.checks
    js = harness.js
    manager = harness.manager
    pump = harness.pump
    server = harness.server
    snap = harness.snap
    test = harness.test
    view = harness.view
    wait_for = harness.wait_for
    window = harness.window

    extra = r"""
    bridge.idle=true;bridge.automaticUpdates=false;
    bridge.catalog=structuredClone(games);
    bridge.catalog.push({...structuredClone(games[0]),id:'3',name:'Another Steam game',steam_app_id:730});
    bridge.holdSetup=true;bridge.setupRequests=[];
    const invoke=window.__TAURI_INTERNALS__.invoke;
    window.__TAURI_INTERNALS__.invoke=async(command,args={})=>{
     if(command==='save_game_profile'){if(bridge.failGameProfile)throw Error('Fixture game profile conflict');const result=await invoke(command,args);return {...result,games:[...result.games,bridge.catalog.find(g=>g.id==='3')]};}
     if(command!=='steam_setup_status')return invoke(command,args);
     const request={gameId:args.gameId};bridge.setupRequests.push(request);
     if(bridge.holdSetup)await new Promise(resolve=>request.release=resolve);
     const setup=await invoke(command,args),appId=args.gameId==='3'?730:42;
     return {...setup,app_id:appId,launch_options:`/usr/bin/redunar-steam-launch --app-id ${appId} -- %command%`};
    };
    window.nativeReads=()=>JSON.stringify(bridge.calls.filter(c=>['game_installation_statuses','game_banner','game_poster'].includes(c.command)));
    window.override=setGameField;
    window.editLaunch=()=>{
     click('.game-more summary');click('[data-action=edit-launch]');
     check(q('#dialog').open&&q('#edit-launch-form'),'launch settings open');
    };
    window.closeLaunch=()=>{
     click('#edit-launch-form [data-close]');
     check(!q('#dialog').open,'launch settings closed');
    };
    window.checkLibrary=()=>{
     check(!q('#workspace .steam-setup-card'),'no permanent Steam panel');
     check(bridge.setupRequests.length===0,'no automatic setup checks');
    };
    window.tabs=()=>{click('[data-library-tab=match]');click('[data-library-tab=profile]');};
    """
    manager.add_script(WebKit2.UserScript.new(extra,WebKit2.UserContentInjectedFrames.TOP_FRAME,WebKit2.UserScriptInjectionTime.START,None,None))
    try:
        view.load_uri(f'http://127.0.0.1:{server.server_port}/#library')
        wait_for("typeof q==='function'&&q('[data-game-field=overlay]')")
        test('Rapid tab changes retain the Library without reading Steam', """
            checkLibrary();
            const search=q('#game-search'),banner=q('[data-banner]'),before=nativeReads();
            tabs();tabs();
            check(nativeReads()===before,'no installation or artwork reads');
            check(search&&q('#game-search')===search&&banner&&q('[data-banner]')===banner,'surrounding view retained');
            const body=q('.game-detail > .detail-body');
            click('[data-library-tab=profile]');
            check(body&&q('.game-detail > .detail-body')===body,'active tab is a no-op');
            checkLibrary();
            override('overlay','Off');
        """)
        pump(300)
        test('Tab changes preserve search and unsaved actions', """
            click('#choose-game');
            const search=q('#game-search');
            search.value='Test';search.dispatchEvent(new Event('input',{bubbles:true}));
            click('#choose-game');
            window.bar=q('.game-save-bar');window.reads=nativeReads();
            tabs();
            check(q('#game-search')===search&&search.value==='Test','search retained');
            check(q('.game-save-bar')===bar&&!bar.hidden&&!q('[data-action=save-game]').disabled,'draft actions retained');
            check(!q('[data-game-field=overlay]').checked,'draft retained');
            check(nativeReads()===reads,'no native reads');checkLibrary();
        """)
        test('Per-game edits retain focus and reset restores inheritance', """
            override('captureMetrics','Off');
            check(!q('[data-game-field=overlay]').checked&&!q('[data-game-field=captureMetrics]').checked,'both drafts retained');
            check(document.activeElement===q('[data-game-field=captureMetrics]'),'edited control focus restored');
            check(!q('[data-action=reset-game]').disabled,'reset available');
            resetGame();
            check(q('[data-action=reset-game]').disabled&&q('.game-save-bar').hidden,'reset inherited draft');
            override('overlay','Off');
            check(nativeReads()===reads,'no extra native reads');checkLibrary();
        """)
        pump(200)
        test('Tabs retain focus and do not restart draft entry', "const tab=q('[data-library-tab=match]');tab.focus();tab.click();check(document.activeElement===tab,'tab focus retained');check(tab.getAttribute('aria-pressed')==='true','selected state updated');check(!bar.getAnimations().length,'no repeated bar animation');click('[data-library-tab=profile]');click('[data-action=discard-game]');check(q('[data-action=reset-game]').disabled&&q('.game-save-bar').hidden,'discard restores inheritance');")
        js("override('overlay','Off');bridge.failGameProfile=true;click('[data-action=save-game]')")
        wait_for("q('#toast').textContent.includes('Fixture game profile conflict')&&!q('[data-action=save-game]').disabled")
        test('Failed per-game save retains the draft for retry', """
            check(!q('[data-game-field=overlay]').checked&&!q('.game-save-bar').hidden,'failed draft retained');
            check(nativeReads()===reads,'failure no recheck');checkLibrary();
            bridge.failGameProfile=false;click('[data-action=save-game]');
        """)
        wait_for("q('.game-save-bar').hidden")
        test('Successful save updates the baseline for discard', """
            check(!q('[data-game-field=overlay]').checked,'saved override remains');
            check(nativeReads()===reads,'save no extra native reads');
            override('overlay','inherit');click('[data-action=discard-game]');
            check(!q('[data-game-field=overlay]').checked,'discard returns to committed value');
            window.dispatchEvent(new Event('focus'));checkLibrary();
        """)
        pump(300)
        test('Only opening launch settings requests Steam status', """
            checkLibrary();editLaunch();
            window.panel=q('#edit-launch-form .steam-setup-card');
            check(panel&&qa('.steam-setup-card').length===1,'one panel inside launch settings');
            check(bridge.setupRequests.length===1&&bridge.setupRequests[0].gameId==='1','one check for selected game');
            bridge.setupRequests[0].release();
        """)
        wait_for("q('#steam-launch-options')?.value.includes('--app-id 42')")
        js("bridge.holdSetup=false;bridge.steamSetup={available:true,configured:true,configuration_state:'configured'};window.dispatchEvent(new Event('focus'));")
        wait_for("q('[data-steam-configured]')")
        test('Focus refreshes the open launch settings', """
            check(bridge.setupRequests.length===2,'focus rechecked once');
            check(q('#edit-launch-form .steam-setup-card')===panel,'focus uses same panel');
            bridge.failSteamSetup=true;window.dispatchEvent(new Event('focus'));
        """)
        wait_for("q('.steam-setup-retry')&&!q('.steam-setup-retry').disabled")
        test('Failed checks explain the error and allow one pending retry', """
            check(panel.textContent.includes('Redunar cannot check Steam setup.')&&panel.textContent.includes('Fixture Steam setup unavailable'),'check error');
            const retry=q('.steam-setup-retry'),count=bridge.setupRequests.length;
            bridge.holdSetup=true;retry.click();retry.click();
            check(retry.disabled&&bridge.setupRequests.length===count+1,'one pending retry');
            bridge.failSteamSetup=false;bridge.setupRequests.at(-1).release();
        """)
        wait_for("q('[data-steam-configured]')")
        snap('library-tabs-steam-ready')
        test('Closing launch settings stops focus checks and invalidates pending results', """
            const count=bridge.setupRequests.length;
            window.dispatchEvent(new Event('focus'));
            check(bridge.setupRequests.length===count+1,'new focus request');
            window.closedRequest=bridge.setupRequests.at(-1);
            check(closedRequest.gameId==='1'&&closedRequest.release,'focus check pending');
            window.configuredRow=panel.querySelector('[data-steam-configured]');
            closeLaunch();
            window.dispatchEvent(new Event('focus'));tabs();
            check(bridge.setupRequests.at(-1)===closedRequest,'no check after close');
            bridge.steamSetup.configured=false;bridge.steamSetup.configuration_state='not-configured';
            closedRequest.release();
        """)
        pump(200)
        test('A late result cannot update a closed dialog', """
            check(!q('#dialog').open&&!q('#workspace .steam-setup-card'),'Library remains separate');
            check(!panel.isConnected||panel.querySelector('[data-steam-configured]')===configuredRow,'closed panel ignores changed status');
            check(bridge.setupRequests.at(-1)===closedRequest,'closed focus stays idle');
            editLaunch();window.oldRequest=bridge.setupRequests.at(-1);
            check(oldRequest!==closedRequest&&oldRequest.gameId==='1','reopened game check');
            closeLaunch();pickGame('3');tabs();
            check(bridge.setupRequests.at(-1)===oldRequest,'switching games does not check Steam');
            editLaunch();const current=bridge.setupRequests.at(-1);
            check(current.gameId==='3','fresh game request');current.release();
        """)
        wait_for("q('#steam-launch-options')?.value.includes('--app-id 730')")
        js("oldRequest.release()")
        pump(200)
        test('Out-of-order completion keeps the selected game command', """
            check(q('#steam-launch-options').value.includes('--app-id 730'),'late old result ignored');
            bridge.holdSetup=false;bridge.steamSetup={available:true,configured:false,configuration_state:'ambiguous',status:'Review the local Steam accounts'};
            window.dispatchEvent(new Event('focus'));
        """)
        wait_for("q('.steam-setup-notice')")
        test('Ambiguity is visible and direct games omit Steam setup', """
            check(q('.steam-setup-notice').textContent.includes('Review the local Steam accounts'),'ambiguity explained');
            closeLaunch();window.requestCount=bridge.setupRequests.length;
            pickGame('2');tabs();editLaunch();window.dispatchEvent(new Event('focus'));
            check(!q('.steam-setup-card'),'no Steam panel for direct game');
            closeLaunch();check(!q('[data-game-field=overlay]').checked,'direct custom profile retained');
        """)
        window.resize(640,800);pump()
        snap('library-tabs-direct-narrow')
        test('Narrow tab content fits without script errors', "check(bridge.setupRequests.length===requestCount,'direct game makes no Steam requests');check(document.documentElement.scrollWidth<=innerWidth,'no horizontal overflow');check(bridge.errors.length===0,bridge.errors.join('; '));")
        window.resize(1280,900);pump()
        js("override('captureMetrics','Off');pickGame('3');override('overlay','Off');bridge.catalogFailure=true;click('[data-action=reload-games]');")
        wait_for("q('#workspace [role=alert]')?.textContent.includes('Library could not refresh')")
        snap('library-refresh-failed-draft')
        test('Failed Library refresh retains selection and unsaved profile', "check(q('#choose-game').dataset.gameId==='3','selected game retained');check(q('[data-game-field=overlay]').checked===false&&!q('.game-save-bar').hidden,'draft retained during failure');bridge.catalogFailure=false;click('[data-action=reload-games]');")
        wait_for("!q('#workspace [role=alert]')&&q('#choose-game')?.dataset.gameId==='3'")
        test('Successful retry preserves drafts for both games and permits discard', "check(bridge.setupRequests.length===requestCount,'catalog refresh leaves Steam idle');check(q('[data-game-field=overlay]').checked===false&&!q('.game-save-bar').hidden,'selected draft survives retry');click('[data-action=discard-game]');check(q('[data-action=reset-game]').disabled&&q('.game-save-bar').hidden,'discard restores saved inheritance');pickGame('2');check(q('[data-game-field=captureMetrics]').checked===false&&!q('.game-save-bar').hidden,'other draft survives retry');click('[data-action=discard-game]');check(q('[data-game-field=captureMetrics]').checked&&q('.game-save-bar').hidden,'other draft reverts');")
        (ARTIFACTS/'library-tabs-checks.json').write_text(json.dumps(checks,indent=2)+'\n')
        print(f'PASS: {len(checks)} Library tab checks. Screenshots: {ARTIFACTS}')
    finally:
        harness.close()
