"""Library drafts and per-game Steam setup."""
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
    bridge.steamState={running:true,pending:[],saved:[[42,false],[730,false]]};
    bridge.holdSetup=true;bridge.setupRequests=[];
    const invoke=window.__TAURI_INTERNALS__.invoke;
    window.__TAURI_INTERNALS__.invoke=async(command,args={})=>{
     if(command==='save_game_profile'){if(bridge.failGameProfile)throw Error('Fixture game profile conflict');const result=await invoke(command,args);return {...result,games:[...result.games,bridge.catalog.find(g=>g.id==='3')]};}
     if(command==='steam_integration_state'&&bridge.delayState){
      bridge.delayState=false;
      const snapshot=await invoke(command,args);
      await new Promise(resolve=>bridge.releaseState=resolve);
      return snapshot;
     }
     if(command!=='steam_setup_status')return invoke(command,args);
     const request={gameId:args.gameId};bridge.setupRequests.push(request);
     if(bridge.holdSetup)await new Promise(resolve=>request.release=resolve);
     const setup=await invoke(command,args),appId=args.gameId==='3'?730:42;
     return {...setup,app_id:appId,launch_options:`/usr/bin/redunar-steam-launch --app-id ${appId} -- %command%`};
    };
    window.nativeReads=()=>JSON.stringify(bridge.calls.filter(c=>['game_installation_statuses','game_banner','game_poster'].includes(c.command)));
    window.override=setGameField;
    window.editLaunch=()=>{
     click('[data-action=edit-launch]');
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
    window.profileTab=name=>click('[data-game-settings-tab='+name+']');
    window.tabs=()=>{click('[data-library-tab=match]');profileTab('overlay');};
    window.openSteam=()=>click('.game-cover-actions > [data-action=manage-steam]:not([hidden])');
    """
    manager.add_script(WebKit2.UserScript.new(extra,WebKit2.UserContentInjectedFrames.TOP_FRAME,WebKit2.UserScriptInjectionTime.START,None,None))
    try:
        view.load_uri(f'http://127.0.0.1:{server.server_port}/#library')
        wait_for("typeof q==='function'&&q('[data-game-field=overlay]')")
        test('Rapid tab changes retain the Library without reading Steam', """
            checkLibrary();
            const search=q('#game-search'),banner=q('[data-banner]'),before=nativeReads();
            const tab=q('[data-game-settings-tab=metrics]'),line=q('.profile-tabs .selection-indicator');
            tab.focus();profileTab('metrics');
            const metric=q('[data-game-field=captureMetrics]');
            profileTab('metrics');
            check(metric&&metric.isConnected&&document.activeElement===tab,'active panel and focus retained');
            tabs();tabs();
            check(tab.isConnected&&line&&line.isConnected,'same tabs and highlight');
            check(getComputedStyle(q('.profile-tabs button.active'),'::after').content==='none','no second underline');
            check(getComputedStyle(line,'::after').width==='22px','fixed Library accent');
            check(nativeReads()===before,'no installation or artwork reads');
            check(search&&q('#game-search')===search&&banner&&q('[data-banner]')===banner,'surrounding view retained');
            click('[data-library-tab=match]');
            const body=q('.game-detail > .detail-body');
            click('[data-library-tab=match]');
            check(body&&q('.game-detail > .detail-body')===body,'active tab is a no-op');
            profileTab('overlay');checkLibrary();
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
        # Opening the picker queues poster reads. Let those finish before measuring edits.
        wait_for("new Set(bridge.calls.filter(c=>c.command==='game_poster').map(c=>c.args.gameId)).size===bridge.catalog.length")
        js('window.reads=nativeReads()')
        test('Per-game edits retain focus and reset restores inheritance', """
            profileTab('metrics');override('captureMetrics','Off');
            check(q('[data-game-settings-tab=overlay][data-unsaved]')&&q('[data-game-settings-tab=metrics][data-unsaved]')&&!q('[data-game-field=captureMetrics]').checked,'both drafts retained');
            check(document.activeElement===q('[data-game-field=captureMetrics]'),'edited control focus restored');
            check(!q('[data-action=reset-game]').disabled,'reset available');
            resetGame();
            check(q('[data-action=reset-game]').disabled&&q('.game-save-bar').hidden,'reset inherited draft');
            profileTab('overlay');override('overlay','Off');
            check(nativeReads()===reads,'no extra native reads');checkLibrary();
        """)
        wait_for("!bar.getAnimations().length")
        test('Tabs retain focus and do not restart draft entry', """
            const tab=q('[data-library-tab=match]');
            tab.focus();tab.click();
            check(document.activeElement===q('[data-library-tab=match][aria-selected=true]'),'detection focus retained');
            check(q('.game-save-bar')===bar&&!bar.getAnimations().length,'no repeated bar animation');
            const overlay=q('[data-game-settings-tab=overlay]');
            overlay.focus();overlay.click();
            check(document.activeElement===q('[data-game-settings-tab=overlay][aria-selected=true]'),'overlay focus retained');
            click('[data-action=discard-game]');
            check(q('[data-action=reset-game]').disabled&&q('.game-save-bar').hidden,'discard restores inheritance');
        """)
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
        test('Launch settings leave Steam setup separate', """
            checkLibrary();editLaunch();
            check(!q('#edit-launch-form .steam-setup-card'),'no inline Steam setup');
            closeLaunch();checkLibrary();openSteam();
        """)
        wait_for("bridge.setupRequests.length===1")
        test('Steam actions wait for a verified command for the selected game', """
            check(bridge.setupRequests[0].gameId==='1','selected game');
            window.manual=q('#manage-steam [data-steam-manual]');
            check(manual.disabled&&q('#manage-steam [type=submit]').disabled,'actions disabled while loading');
            manual.click();window.dispatchEvent(new Event('focus'));
            check(bridge.setupRequests.length===1,'no duplicate command request');
            click('#dialog [data-close]');
            bridge.setupRequests[0].release();
        """)
        wait_for("!document.body.classList.contains('native-busy')")
        test('Late command responses cannot enable a closed dialog', """
            check(!q('#dialog').open&&manual.disabled,'closed dialog ignored the response');
            tabs();check(bridge.setupRequests.length===1,'no request after close');
            bridge.failSteamSetup=true;bridge.holdSetup=false;openSteam();
        """)
        wait_for("q('[data-steam-unavailable]:not([hidden])')")
        test('A failed check explains the error and reopening retries once', """
            check(q('[data-steam-unavailable]').textContent.includes('Fixture Steam setup unavailable'),'check error');
            check(q('[data-steam-manual]').disabled&&q('#manage-steam [type=submit]').disabled,'failed check blocks both actions');
            click('#dialog [data-close]');
            bridge.failSteamSetup=false;openSteam();
        """)
        wait_for("q('#manage-steam [data-steam-manual]:enabled')")
        snap('library-tabs-steam-ready')
        test('Manual setup uses the verified game command', """
            check(bridge.setupRequests.length===3,'one request per open');
            click('[data-steam-manual]');
            check(q('#steam-launch-options').value.includes('--app-id 42'),'selected command');
            check(!bridge.calls.some(c=>c.command==='change_steam_integration'),'no automatic changes');
            click('#dialog [data-close]');
            bridge.delayState=true;window.dispatchEvent(new Event('focus'));
        """)
        wait_for("bridge.releaseState")
        js("bridge.steamState.saved=[[42,false],[730,null]];pickGame('3')")
        wait_for("q('.game-cover-actions > [data-action=manage-steam]')?.textContent==='Review Steam options'")
        js("bridge.releaseState()")
        pump(200)
        test('Out-of-order Steam state keeps the selected game and its custom options', """
            check(q('#choose-game').dataset.gameId==='3','selection retained');
            check(q('.game-cover-actions > [data-action=manage-steam]').textContent==='Review Steam options','late result ignored');
            openSteam();
        """)
        wait_for("q('#manage-steam [data-steam-manual]:enabled')")
        test('Custom options allow manual review only', """
            check(bridge.setupRequests.at(-1).gameId==='3','new game checked');
            check(!q('#manage-steam [type=submit]'),'no automatic replacement');
            click('[data-steam-manual]');
            check(q('#steam-launch-options').value.includes('--app-id 730'),'new command');
            click('#dialog [data-close]');window.requestCount=bridge.setupRequests.length;
            pickGame('2');tabs();editLaunch();window.dispatchEvent(new Event('focus'));
            check(!q('.game-cover-actions [data-action=manage-steam],.steam-setup-card'),'no Steam action for direct game');
            closeLaunch();check(!q('[data-game-field=overlay]').checked,'direct custom profile retained');
        """)
        window.resize(640,800);pump()
        snap('library-tabs-direct-narrow')
        test('Narrow tab content fits without script errors', "check(bridge.setupRequests.length===requestCount,'direct game makes no Steam requests');check(document.documentElement.scrollWidth<=innerWidth,'no horizontal overflow');check(bridge.errors.length===0,bridge.errors.join('; '));")
        window.resize(1280,900);pump()
        js("profileTab('metrics');override('captureMetrics','Off');pickGame('3');profileTab('overlay');override('overlay','Off');bridge.catalogFailure=true;click('[data-action=reload-games]');")
        wait_for("q('#workspace [role=alert]')?.textContent.includes('Library could not refresh')")
        wait_for("!q('[data-action=reload-games]').disabled")
        snap('library-refresh-failed-draft')
        test('Failed Library refresh retains selection and unsaved profile', "check(q('#choose-game').dataset.gameId==='3','selected game retained');check(q('[data-game-field=overlay]').checked===false&&!q('.game-save-bar').hidden,'draft retained during failure');bridge.catalogFailure=false;click('[data-action=reload-games]');")
        wait_for("!q('#workspace [role=alert]')&&q('#choose-game')?.dataset.gameId==='3'")
        test('Successful retry preserves drafts for both games and permits discard', "check(bridge.setupRequests.length===requestCount,'catalog refresh leaves Steam idle');check(q('[data-game-field=overlay]').checked===false&&!q('.game-save-bar').hidden,'selected draft survives retry');click('[data-action=discard-game]');check(q('[data-action=reset-game]').disabled&&q('.game-save-bar').hidden,'discard restores saved inheritance');pickGame('2');profileTab('metrics');check(q('[data-game-field=captureMetrics]').checked===false&&!q('.game-save-bar').hidden,'other draft survives retry');click('[data-action=discard-game]');check(q('[data-game-field=captureMetrics]').checked&&q('.game-save-bar').hidden,'other draft reverts');")
        (ARTIFACTS/'library-tabs-checks.json').write_text(json.dumps(checks,indent=2)+'\n')
        print(f'PASS: {len(checks)} Library tab checks. Screenshots: {ARTIFACTS}')
    finally:
        harness.close()
