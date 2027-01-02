"""Production workspace interaction checks using isolated native-command fixtures."""
from webview_fixture import WebviewFixture, NATIVE
import json

with WebviewFixture(__file__) as harness:
    ARTIFACTS = harness.artifacts
    checks = harness.checks
    js = harness.js
    pump = harness.pump
    route = harness.route
    server = harness.server
    snap = harness.snap
    test = harness.test
    view = harness.view
    wait_for = harness.wait_for
    window = harness.window

    try:
        view.load_uri(f'http://127.0.0.1:{server.server_port}/?catalog=pending#overview')
        wait_for("typeof q==='function'&&q('#library-start-guide')&&typeof bridge.releaseCatalog==='function'")
        test('A pending catalog never displays first-game guidance',"check(q('#library-start-guide').hidden,'loading is not an empty library');check(!q('#steam-capture-guide'),'old Steam banner removed');bridge.catalogPending=false;bridge.releaseCatalog();")
        wait_for("!q('#library-start-guide').hidden")
        test('An empty loaded catalog has a neutral first-game action',"const guide=q('#library-start-guide');check(guide.querySelector('strong').textContent==='Add your first game','first-use title');check(guide.querySelector('p').textContent==='Open Library to find installed games or add a game.','launcher-neutral instruction');check(guide.querySelector('a').textContent==='Open Library'&&guide.querySelector('a').getAttribute('href')==='#library','library destination');")
        snap('overview-empty-library')
        window.resize(640,720);pump()
        test('First-game guidance fits a narrow window',"const guide=q('#library-start-guide').getBoundingClientRect(),button=q('#library-start-guide .button').getBoundingClientRect();check(button.left>=guide.left&&button.right<=guide.right,'action fits guide');check(document.documentElement.scrollWidth<=innerWidth+1,'no horizontal overflow');")
        snap('overview-empty-library-narrow')
        window.resize(1440,1000);pump()
        js("click('#library-start-guide a')");pump(400)
        test('First-game action opens the empty Library',"check(location.hash==='#library','Library opened');check(q('[data-action=add-game]')&&q('[data-action=scan-games]'),'add and scan available');bridge.catalog=games;click('[data-action=reload-games]');",400)
        route('overview')
        test('Saving catalog entries removes first-game guidance',"check(q('#library-start-guide').hidden,'saved games hide guidance');")
        view.load_uri(f'http://127.0.0.1:{server.server_port}/?catalog=failed#overview');pump(1800)
        test('A failed catalog read never displays first-game guidance',"check(q('#library-start-guide').hidden,'failure is not an empty library');")
        route('library')
        test('Library read failure remains visible and can recover to an empty catalog',"check(q('.empty-panel').textContent.includes('Fixture catalog unavailable'),'read failure explained');bridge.catalogFailure=false;click('[data-action=reload-games]');",400)
        route('overview')
        test('Recovered empty catalog displays guidance',"check(!q('#library-start-guide').hidden,'successful empty retry shows guidance');")
        view.load_uri(f'http://127.0.0.1:{server.server_port}/?catalog=populated#overview');pump(1800)
        test('An idle session with saved games has no first-game banner',"check(q('#library-start-guide').hidden,'idle populated library hides guidance');")
        view.load_uri(f'http://127.0.0.1:{server.server_port}/#overview');pump(1800)
        test('Startup update notice directs the user to Settings',"check(q('#toast .toast-message').textContent==='Update available. Open Settings to install it.','clear startup update action')")
        test('Real overview values and compact session footer',"check(q('#ram-used').textContent==='12.0 GiB','RAM');check(q('#session-timer').textContent==='32:18','timer');check(q('#session-captures').textContent==='3 clips saved','captures');check(q('.session-end').contains(q('[data-action=end-session]')),'timer adjacent to end');window.plot=q('#live-chart');click('[data-overview-view=fps]');check(q('#live-chart')===plot,'graph toggle does not remount page');check(q('#overview-chart-label').textContent==='Frame rate','FPS selector');")
        snap('overview')
        route('replay')
        js('bridge.replayUnavailable=true');wait_for("q('.capture-status-detail')?.textContent===fixtureResolutionRejection")
        test('Resolution rejection explains game resolution and recording rate',"check(q('.capture-status-detail').textContent.includes(\"Lower the game's resolution or recording frame rate\"),'actionable resolution/rate');check(!q('.capture-status-detail').textContent.includes('window size'),'fullscreen-independent copy');check(document.documentElement.scrollWidth<=innerWidth,'no page overflow');")
        snap('ultrawide-resolution-rejection')
        js('bridge.replayUnavailable=false');wait_for("q('.capture-status-heading').textContent==='Ready to save'")
        test('Save duration changes keep controls beside the shortcut at wide widths',"window.saveRow=q('.replay-capture-bar');window.saveButton=q('[data-action=save-replay]');window.saveSelect=q('#save-duration');window.saveButtonX=saveButton.getBoundingClientRect().left;window.saveSelectX=saveSelect.nextElementSibling.getBoundingClientRect().left;for(const option of saveSelect.options){saveSelect.value=option.value;saveSelect.dispatchEvent(new Event('change',{bubbles:true}));check(q('.replay-capture-bar')===saveRow&&q('[data-action=save-replay]')===saveButton,'controls stay mounted');check(Math.abs(saveButton.getBoundingClientRect().left-saveButtonX)<1,'save position stable');check(Math.abs(saveSelect.nextElementSibling.getBoundingClientRect().left-saveSelectX)<1,'duration position stable');check(q('#save-replay-shortcut').hidden===(option.value!=='30'),'only assigned duration shows shortcut');}saveSelect.value='30';saveSelect.dispatchEvent(new Event('change',{bubbles:true}));")
        js("qa('#toast .toast-dismiss').forEach(button=>button.click());q('.replay-capture-bar').scrollIntoView({block:'center'})");pump();snap('replay-save-assigned')
        js("q('#save-duration').value='120';q('#save-duration').dispatchEvent(new Event('change',{bubbles:true}))");snap('replay-save-unassigned')
        window.resize(640,950);pump()
        test('Compact save controls stay inside the card across durations',"const row=q('.replay-capture-bar').getBoundingClientRect(),button=q('[data-action=save-replay]'),select=q('#save-duration');const before=button.getBoundingClientRect();for(const option of select.options){select.value=option.value;select.dispatchEvent(new Event('change',{bubbles:true}));const rect=button.getBoundingClientRect();check(Math.abs(rect.left-before.left)<1&&Math.abs(rect.top-before.top)<1,'compact controls do not move '+option.value+' before '+JSON.stringify(before.toJSON())+' after '+JSON.stringify(rect.toJSON()));check(rect.left>=row.left&&rect.right<=row.right,'save button fits');check(q('.replay-shortcut-slot').getBoundingClientRect().right<=row.right,'shortcut fits');}check(document.documentElement.scrollWidth<=innerWidth,'no horizontal overflow');q('.replay-capture-bar').scrollIntoView({block:'center'});")
        pump();snap('replay-save-compact')
        window.resize(1440,1000);pump()
        js("bridge.replayWaiting=true");wait_for("q('.capture-status-heading').textContent==='Waiting for game video'")
        test('Waiting frame source uses pending styling and disables save',"check(q('.capture-summary').dataset.state==='pending','not a hardware error');check(q('[data-action=save-replay]').disabled,'no save without frames');")
        js("q('.window-content').scrollTo(0,0)");pump();snap('replay-waiting')
        js('bridge.replayFailure=true');wait_for("q('.capture-summary').dataset.state==='error'")
        test('Encoder failure remains visible over pending status',"check(q('.capture-status-detail').textContent.includes('video encoder failed'),'encoder error preserved');check(q('[data-action=save-replay]').disabled,'failed encoder cannot save');")
        snap('replay-encoder-failure')
        js('bridge.replayFailure=false;bridge.replayWaiting=false');wait_for("q('.capture-status-heading').textContent==='Ready to save'")
        route('overview')
        test('Overview keeps visibility in settings and onboarding out of a populated catalog',"check(!q('[data-action=session-overlay]'),'no duplicate live button');check(q('#library-start-guide').hidden,'saved library hides first-game guidance');")
        js('bridge.idle=true');wait_for("q('[data-action=end-session]').hidden")
        test('Ending a session does not restore onboarding for saved games',"check(q('#library-start-guide').hidden,'idle saved library has no onboarding');")
        snap('overview-library-configured')
        js('bridge.idle=false');wait_for("!q('[data-action=end-session]').hidden")
        route('library');pump(300)
        js("click('#choose-game')")
        wait_for("q('.game-cover-banner img')?.naturalWidth&&q('#library-list .selected img')?.naturalWidth")
        test('Library uses independent landscape and portrait artwork',"const banner=q('.game-cover-banner img'),poster=q('#library-list .selected img');check(banner?.naturalWidth===1200&&banner.naturalHeight===350,'wide banner received');check(poster?.naturalWidth===300&&poster.naturalHeight===450,'portrait retained in catalog');check(banner.src!==poster.src,'separate artwork caches');check(getComputedStyle(q('.game-cover-banner')).position==='absolute','banner is outside layout flow');const card=q('.game-cover').getBoundingClientRect();check(card.height<260,'image does not expand header');check(Math.abs(banner.getBoundingClientRect().width-card.width)<2,'banner spans header');")
        js("click('#choose-game')")
        test('Library inheritance uses the shared settings layout',"check(q('[data-action=reset-game]').disabled,'inheritance heading');check(!q('.profile-inheritance,.readiness-strip,.game-cover .pill'),'no duplicate status rows or launcher badge');check(!q('.game-setting-source'),'no row labels');check(q('.game-save-bar').hidden,'clean library has no action bar');check(!q('.detail-body .game-save-bar'),'bar outside settings panel');check(q('.overlay-settings-page'),'shared Global overlay controls');")
        # Geometry checks use the settled position; motion-webview covers entry.
        test('Library drafts use viewport actions and discard hides them',"setGameField('overlay','Off');const bar=q('.game-save-bar');bar.getAnimations().forEach(a=>a.finish());check(!bar.hidden,'dirty library bar visible');check(getComputedStyle(bar).position==='fixed','viewport bar');check(Math.abs(innerHeight-bar.getBoundingClientRect().bottom-16)<1,'bottom aligned');check(bar.getBoundingClientRect().left>=q('.sidebar').getBoundingClientRect().right,'sidebar stays usable');click('[data-action=discard-game]');check(q('.game-save-bar').hidden,'discard hides bar');")
        snap('library-banner')
        test('Dirty Library actions follow both sidebar widths without losing the draft',"setGameField('overlay','Off');window.draftBar=q('.game-save-bar');click('[data-sidebar-toggle]');")
        pump(300)
        test('Collapsed sidebar expands the save bar to the workspace edge',"check(Math.abs(draftBar.getBoundingClientRect().left-q('.workspace-heading').getBoundingClientRect().left)<1,'bar follows collapsed sidebar');check(q('[data-game-field=overlay]').checked===false&&!draftBar.hidden,'draft retained');check(getComputedStyle(q('.sidebar-collapse-icon')).transform==='none','panel glyph stays fixed');check(getComputedStyle(q('.sidebar-chevron')).transform.startsWith('matrix(-1'),'expand chevron faces right');click('[data-sidebar-toggle]');")
        pump(300)
        test('Expanded sidebar restores the save bar alignment',"check(Math.abs(draftBar.getBoundingClientRect().left-q('.workspace-heading').getBoundingClientRect().left)<1,'bar follows expanded sidebar');click('[data-action=discard-game]');")
        wait_for("q('.game-cover-actions > [data-action=manage-steam]:not([hidden])')")
        test('Library keeps launch settings separate from Steam setup', """
            check(q('[data-game-settings-tab=overlay][aria-selected=true]'),'Overlay selected');
            check(!q('.steam-setup-card')&&!q('#dialog').open,'no setup panel or modal');
            window.setupCount=()=>bridge.calls.filter(c=>c.command==='steam_setup_status').length;
            window.openLaunch=()=>click('[data-action=edit-launch]');
            window.openSteam=()=>click('.game-cover-actions > [data-action=manage-steam]:not([hidden])');
            window.closeSteam=()=>click('#dialog [data-close]');
            window.steamCommand='/usr/bin/redunar-steam-launch --app-id 42 -- %command%';
            openLaunch();
            check(q('#edit-launch-form')&&!q('#steam-launch-options'),'launch fields only');
            check(!setupCount(),'no automatic launch command request');
            click('#edit-launch-form [data-close]');
            openSteam();
        """)
        wait_for("q('#dialog[open] [data-steam-manual]:enabled')")
        test('Active sessions allow manual setup without restarting Steam', """
            check(q('#dialog-title').textContent.includes('Test game'),'selected game');
            check(!q('#manage-steam [type=submit]'),'no automatic restart');
            check(q('#dialog-body').textContent.includes('End the current session'),'session lock explained');
            check(setupCount()===1&&!bridge.calls.some(c=>c.command==='launch_game'),'one check without launching');
            Object.defineProperty(navigator,'clipboard',{value:{writeText:async value=>{bridge.copied=value}},configurable:true});
        """)
        snap('steam-play-setup')
        js("click('[data-steam-manual]')")
        wait_for("q('[data-steam-copy-status]')?.textContent.includes('copied')")
        test('Manual copy preserves the exact native value and warns about existing options', """
            const field=q('#steam-launch-options');
            check(q('[data-copy-command] [data-lucide=check]')&&q('[data-steam-copy-status]').offsetHeight<=1,'inline copy confirmation');
            bridge.copied=null;click('[data-copy-command]');
            check(field.value===steamCommand&&bridge.copied===steamCommand,'literal command copied');
            check(field.readOnly&&field.getAttribute('aria-label'),'accessible readonly option');
            check(q('#dialog-body').textContent.includes('only if Launch Options is empty'),'safe paste instruction');
            closeSteam();click('[data-library-tab=match]');
        """)
        test('Game detection does not request or display Steam setup', """
            check(q('.game-detection code').textContent==='42','Steam app ID');
            check(!q('#dialog').open&&!q('#workspace .steam-setup-card'),'no panel on Game detection');
            check(setupCount()===1,'switching tabs did not recheck');
            pickGame('2');openLaunch();
        """)
        test('Direct games omit Steam setup', """
            check(q('#dialog').open&&q('#edit-launch-form'),'direct launch form');
            check(!q('.game-cover-actions [data-action=manage-steam],.steam-setup-card'),'no Steam controls');
            check(setupCount()===1,'no direct game check');
            click('#edit-launch-form [data-close]');pickGame('1');click('[data-game-settings-tab=overlay]');
        """)
        wait_for("q('.game-cover-actions > [data-action=manage-steam]:not([hidden])')")
        js("setGameField('overlay','Off');openSteam()")
        wait_for("q('#dialog[open] [data-steam-manual]:enabled')")
        js("click('[data-steam-manual]');window.steamField=q('#steam-launch-options');steamField.focus();steamField.setSelectionRange(10,20);window.dispatchEvent(new Event('focus'))")
        pump()
        test('Focus refresh preserves launch option selection and profile drafts', """
            check(q('#steam-launch-options')===steamField&&document.activeElement===steamField,'same focused field');
            check(steamField.selectionStart===10&&steamField.selectionEnd===20,'selection preserved');
            check(!q('[data-game-field=overlay]').checked&&!q('.game-save-bar').hidden,'draft retained');
            closeSteam();
            window.setSteamState=(saved,error=null)=>{
                bridge.steamState={running:true,pending:[],saved,error};
                window.dispatchEvent(new Event('focus'));
            };
            setSteamState([[42,true]]);
        """)
        wait_for("q('.game-more [data-action=manage-steam]:not([hidden])')")
        test('Configured games offer removal under More without losing drafts', """
            check(q('.game-title small').textContent==='Steam integration configured','configured status');
            check(!q('[data-game-field=overlay]').checked&&!q('.game-save-bar').hidden,'unrelated draft retained');
            click('.game-more summary');click('.game-more [data-action=manage-steam]');
        """)
        wait_for("q('#dialog[open] [data-steam-manual]:enabled')")
        test('Manual removal identifies the exact option to clear', """
            check(q('#manage-steam').dataset.operation==='remove','removal action');
            click('[data-steam-manual]');
            check(q('#steam-launch-options').value===steamCommand,'command for comparison');
            check(q('#dialog-body').textContent.includes('entire field matches'),'protect custom options');
        """)
        snap('steam-play-configured')
        js("closeSteam();setSteamState([[42,null]])")
        wait_for("q('.game-cover-actions > [data-action=manage-steam]')?.textContent==='Review Steam options'")
        js("openSteam()")
        wait_for("q('#dialog[open] [data-steam-manual]:enabled')")
        test('Custom Steam options stay available for manual review only', """
            check(q('#dialog-body').textContent.includes('Keep your existing launch options'),'custom warning');
            check(!q('#manage-steam [type=submit]'),'no automatic replacement');
            check(!q('.game-title small').textContent.includes('configured'),'no success claim');
        """)
        snap('steam-play-running')
        js("closeSteam();setSteamState([], 'Steam user accounts do not agree on this game’s Launch Options');openSteam()")
        wait_for("q('#dialog[open] [data-steam-manual]:enabled')")
        test('Ambiguous Steam state explains why automatic setup is unavailable', """
            check(q('#dialog-body [role=alert]').textContent.includes('Steam user accounts do not agree'),'reason visible');
            check(!q('#manage-steam [type=submit]'),'manual review only');
            closeSteam();setSteamState([[42,false]]);
            bridge.steamSetup={available:false,app_id:42,status:'Wrapper missing'};
            openSteam();
        """)
        wait_for("q('#dialog[open] [data-steam-unavailable]:not([hidden])')")
        test('Unavailable Steam setup blocks unusable actions', """
            check(q('[data-steam-unavailable]').textContent.includes('Wrapper missing'),'unavailable reason');
            check(q('[data-steam-manual]').disabled,'copy disabled');
            closeSteam();bridge.failSteamSetup=true;openSteam();
        """)
        wait_for("q('#dialog[open] [data-steam-unavailable]')?.textContent.includes('Fixture Steam setup unavailable')")
        test('Reopening Steam setup retries a failed check', """
            check(q('[data-steam-manual]').disabled,'failed command cannot be copied');
            closeSteam();bridge.failSteamSetup=false;delete bridge.steamSetup;openSteam();
        """)
        wait_for("q('#dialog[open] [data-steam-manual]:enabled')")
        window.resize(640,950);pump()
        test('Steam launch option fits a compact workspace after retry recovery', """
            const dialog=q('#dialog').getBoundingClientRect(),copy=q('[data-steam-manual]').getBoundingClientRect();
            check(dialog.left>=0&&dialog.right<=innerWidth&&copy.left>=dialog.left&&copy.right<=dialog.right,'copy fits');
            click('[data-steam-manual]');
            const field=q('#steam-launch-options').getBoundingClientRect(),card=q('#dialog').getBoundingClientRect();
            check(field.width>0&&field.left>=card.left&&field.right<=card.right,'command fits');
        """)
        pump();snap('steam-play-compact')
        test('Closing Steam setup leaves the unsaved profile intact', """
            const requests=setupCount();
            closeSteam();window.dispatchEvent(new Event('focus'));
            check(setupCount()===requests,'no command request after closing');
            check(!q('[data-game-field=overlay]').checked&&!q('.game-save-bar').hidden,'draft still editable');
            click('[data-action=discard-game]');
        """)
        window.resize(1440,1000);pump()
        js("click('[data-action=scan-games]')");pump()
        test('Discovery empty state and dialog initial focus',"check(q('#dialog-title').textContent==='No games found','installed title');check(q('#dialog [data-action=add-game]'),'manual fallback');check(!q('#discovery-form'),'no empty submission');check(!bridge.calls.some(c=>c.command==='running_game_candidates'),'no process discovery request');check(document.activeElement===q('#dialog-title'),'focus starts at title');check(!q('#dialog [data-close]').matches(':focus-visible'),'close not highlighted');click('#dialog [data-close]');")
        js("bridge.discovered=[{candidate_id:'steam:42',name:'Already saved game',source:'Steam',source_id:42,install_directory:'/fixture/steam/existing',launch_executable:'/usr/bin/steam',importable:true},{candidate_id:'steam:730',name:'Installed game',source:'Steam',source_id:730,install_directory:'/fixture/steam/new',launch_executable:'/usr/bin/steam',importable:true},{candidate_id:'desktop:fixture',name:'Unavailable launcher',source:'Desktop entry',install_directory:'/fixture/missing',importable:false}];click('[data-action=scan-games]')");pump()
        test('One new game gets a direct confirmation',"""
            check(q('#dialog-title').textContent==='Add Installed game to your library?','eligible game');
            check(!q('#discovery-form input')&&!q('#dialog [data-when]'),'no other candidates or timing');
            check(q('#discovery-form [type=submit]').textContent==='Add game','single import');
        """)
        snap('installed-game-discovery')
        js("click('#dialog [data-close]');bridge.discovered.push({...bridge.discovered[1],candidate_id:'steam:731',source_id:731});click('[data-action=scan-games]')")
        wait_for("q('#discovery-form [data-all]')")
        test('Multiple games support clearing and reselecting eligible entries', """
            const all=q('#discovery-form [data-all]'),submit=q('#discovery-form [type=submit]');
            const eligible=q('[value="steam:730"]');
            check(all.checked&&eligible.checked&&qa('[name=candidateId]').length===2,'new games selected');
            all.click();
            check(!eligible.checked&&!all.checked&&submit.disabled,'empty selection disables import');
            q('#discovery-form').dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}));
            const error=q('#dialog-error');
            check(!error.hidden&&error.textContent.includes('Select at least one game'),'submit handler also rejects empty selection');
            check(document.activeElement===error&&!bridge.calls.some(c=>c.command==='import_discovered_games'),'validation stays local and receives focus');
            click('#dialog [data-close]');click('[data-action=scan-games]');
        """)
        wait_for("q('#dialog').open&&q('#discovery-form [data-all]')")
        test('Reopening discovery restores selection and only offers import', """
            check(q('#dialog-error').hidden&&!q('#dialog-error').textContent,'no stale error');
            check(q('[value="steam:730"]').checked,'eligible game selected again');
            click('[value="steam:731"]');
            check(!q('[data-when]'),'no Steam timing');
        """)
        js("bridge.failImport=true;click('#discovery-form [type=submit]')");pump(400)
        test('Failed import exposes the backend error inside the open dialog and retains selection',"check(q('#dialog').open,'dialog remains open');const error=q('#dialog-error');check(error&&!error.hidden&&error.textContent.includes('Another Redunar app owns'),'visible owner error');check(q('#dialog').contains(error)&&error.getAttribute('role')==='alert','error inside modal and announced');check(document.activeElement===error,'error receives focus');check(q('[value=\"steam:730\"]').checked,'selection retained');check(!q('#discovery-form [type=submit]').disabled,'retry available');check(!q('[data-when]'),'no Steam changes on retry');")
        snap('installed-game-import-error')
        js("bridge.failImport=false;click('#discovery-form [type=submit]')")
        test('Import exposes pending state and suppresses repeat submission',"check(q('#discovery-form [type=submit]').disabled,'pending submit disabled');check(q('#discovery-form [type=submit]').textContent==='Adding…','pending label');check(q('#dialog-error').hidden,'old error cleared');q('#discovery-form').dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}));check(bridge.calls.filter(c=>c.command==='import_discovered_games').length===2,'no duplicate request');")
        pump(400)
        test('Installed import submits only selected installed entries',"const imports=bridge.calls.filter(c=>c.command==='import_discovered_games');check(imports.length===2&&imports.every(c=>JSON.stringify(c.args.candidateIds)===JSON.stringify(['steam:730']))&&JSON.stringify(imports[1].args.candidateIds)==='[\"steam:730\"]','installed identity submitted');check(!bridge.calls.some(c=>c.command==='import_running_games'||c.command==='running_game_candidates'),'no process commands');check(!q('#dialog').open,'import closes dialog');check(!bridge.calls.some(c=>c.command==='change_steam_integration'),'skip did not request Steam changes');check(qa('#toast .toast-message').some(message=>message.textContent==='1 game added to Library.'),'import feedback');pickGame('1');")
        test('Catalog detail and launch locking',"check(q('[data-action=launch-game]').disabled,'active session launch gate');check(q('.game-title h2').textContent.includes('Test game'),'catalog');openLaunch();check(q('[name=arguments]').value==='--one\\n--two','arguments displayed on separate lines');const a=q('.picker-field input').getBoundingClientRect(),b=q('.picker-field button').getBoundingClientRect();check(Math.abs(a.top-b.top)<1&&Math.abs(a.height-b.height)<1,'file picker alignment');")
        snap('launch-dialog')
        js("click('#dialog [type=submit]')");pump()
        test('Launch arguments round-trip',"check(bridge.launchArgs.length===2&&bridge.launchArgs[1]==='--two','separate args preserved');const update=bridge.calls.findLast(c=>c.command==='update_game_launch');check(update.args.expectedRevision==='launch-1','launch revision submitted')")
        test('Per-game visibility keeps inheritance and saves live feedback',"const input=q('[data-game-field=overlay]');check(input.getAttribute('aria-label')==='Show overlay','game label');setGameField('overlay','Off');click('[data-action=save-game]');",350)
        test('Per-game saved reply refreshes the catalog',"check(q('[data-game-field=overlay]').checked===false,'saved off retained');check(q('#toast').textContent.includes('Current game overlay set to hide'),'live feedback');resetGame();click('[data-action=save-game]');",350)
        test('Reset to global restores visibility inheritance',"check(q('[data-action=reset-game]').disabled,'inheritance restored');")
        test('Library has no retired replay override',"check(!q('[data-game-field=replay]'),'automatic replay has no off selector');setGameField('overlay','Off');pickGame('2');setGameField('overlay','On');click('[data-action=save-game]');",350)
        test('Saving another game preserves the first pending draft',"pickGame('1');check(q('[data-game-field=overlay]').checked===false,'first draft retained');check(!q('.game-save-bar').hidden,'still unsaved');openLaunch();click('#dialog [type=submit]');",350)
        test('Saving launch details preserves pending profile settings',"check(q('[data-game-field=overlay]').checked===false,'launch refresh keeps draft');check(!q('.game-save-bar').hidden,'launch save does not commit profile');click('[data-action=discard-game]');check(q('[data-action=reset-game]').disabled,'discard uses saved baseline');")
        test('Game switches remain keyboard focusable and preserve discard',"q('[data-game-field=overlay]').focus();check(document.activeElement===q('[data-game-field=overlay]'),'switch focus');setGameField('overlay','Off');check(q('[data-game-field=overlay]').checked===false,'selected override');check(!q('[data-action=save-game]').disabled,'dirty save');click('[data-action=discard-game]');check(q('[data-action=reset-game]').disabled,'discard restored inheritance');")
        test('Selecting a search result returns focus and clears the next search', "click('#choose-game');const search=q('#game-search');search.value='Second local';search.dispatchEvent(new Event('input',{bubbles:true}));check(qa('[data-pick-game]').length===1,'filtered games');pickGame('2');check(q('#game-picker').hidden&&document.activeElement===q('#choose-game')&&q('#choose-game').dataset.gameId==='2','selected game');click('#choose-game');check(!q('#game-search').value,'fresh search');click('#choose-game');")
        pump(200)
        test('Missing banner keeps neutral header without poster fallback',"check(!q('.game-cover-banner img'),'no portrait substituted for missing banner');check(q('.game-cover').getBoundingClientRect().height<260,'missing art keeps header compact');")
        snap('library')
        js("pickGame('1');bridge.idle=true;window.dispatchEvent(new Event('focus'));");pump(2800)
        js("click('#choose-game')")
        wait_for("q('#library-list .selected img')?.naturalWidth&&q('.game-cover-banner img')?.naturalWidth")
        js("click('#choose-game')")
        test('Installed game is launchable when no session owns the runtime',"check(!q('[data-action=launch-game]').disabled,'installed launch enabled');check(q('#game-installation-note').hidden,'no installed warning');setGameField('overlay','Off');window.retainedBanner=q('.game-cover-banner img');window.retainedPoster=q('#library-list .selected img');window.retainedDraft=q('[data-game-field=overlay]');bridge.installation={'1':'not_installed','2':'installed'};window.dispatchEvent(new Event('focus'));")
        pump(1600)
        test('Uninstall changes only launch availability and preserves draft and artwork',"const launch=q('[data-action=launch-game]'),note=q('#game-installation-note');check(launch.disabled,'launch stays disabled through runtime updates');check(note.textContent==='Not installed'&&!note.hidden,'not installed label');check(launch.getAttribute('aria-describedby')===note.id,'accessible explanation');check(note.getBoundingClientRect().top>launch.getBoundingClientRect().bottom,'note below launch');check(q('.game-cover-banner img')===retainedBanner&&q('#library-list .selected img')===retainedPoster,'artwork nodes retained');check(q('[data-game-field=overlay]')===retainedDraft&&retainedDraft.checked===false,'draft retained');check(!q('[data-action=save-game]').disabled,'profile remains editable');check(getComputedStyle(q('.game-detail')).opacity==='1','entry is not dimmed');")
        snap('library-not-installed')
        js("bridge.installationFailure=true;window.dispatchEvent(new Event('focus'))");pump(300)
        test('Unreadable installation evidence is not mislabeled as uninstalled',"check(q('[data-action=launch-game]').disabled,'unknown launch blocked');check(q('#game-installation-note').textContent==='Installation status unavailable','accurate unknown label');bridge.installationFailure=false;bridge.installation={'1':'installed','2':'installed'};window.dispatchEvent(new Event('focus'));")
        pump(300)
        test('Reinstall restores launch without changing saved or draft settings',"check(!q('[data-action=launch-game]').disabled,'reinstalled launch enabled');check(q('#game-installation-note').hidden,'warning removed');check(q('[data-game-field=overlay]').checked===false,'draft still intact');click('[data-action=discard-game]');bridge.idle=false;")
        js('bridge.idle=true');pump(2800)
        route('global')
        test('Default Telemetry shows the Compact metrics with three layout choices',"check(qa('button[data-layout]').map(button=>button.dataset.layout).join(',')==='Ribbon,Telemetry,FPS only','only supported layouts offered');check(q('#hud').dataset.layout==='Telemetry','default layout');check(qa('.hud-telemetry-row').length===6,'all Compact metrics visible');")
        test('Clean global settings hide draft actions',"check(q('.settings-save-bar').hidden,'clean bar hidden')")
        test('Exact percentage entry keeps supported steps and cancels unfinished edits',"const input=q('[data-global=scale]'),field=q('#scale-value');field.value='137';field.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));check(input.value==='135'&&field.value==='135','supported five-percent step');field.value='-';field.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));check(field.value==='135'&&input.value==='135','unfinished edit cancelled');click('[data-action=discard-global]');check(q('.settings-save-bar').hidden,'discard restores saved values');")
        test('Position retains all corners while the sample stays centered',"const input=q('[data-global=position]'),initial=input.value;for(const option of input.options){input.value=option.value;input.dispatchEvent(new Event('change',{bubbles:true}));const hud=q('#hud'),h=hud.getBoundingClientRect(),scene=q('.overlay-scene').getBoundingClientRect();check(hud.dataset.position===option.value,'corner retained');check(Math.abs(h.left+h.right-scene.left-scene.right)<1,'sample centered horizontally');check(Math.abs(h.top+h.bottom-scene.top-scene.bottom)<1,'sample centered vertically');}input.value=initial;input.dispatchEvent(new Event('change',{bubbles:true}));")
        test('Edge spacing uses pixels and stays a draft until Save', r"""
            const slider=q('[data-global=edgeSpacing]'), field=q('#edgeSpacing-value');
            check(slider.value==='12'&&field.getAttribute('aria-label')==='Edge spacing, pixels','legacy defaults use 12 px');
            for(const [key,label] of [['edgeSpacing','12 px'],['scale','100%'],['opacity','50%']]){
                const range=q(`[data-global=${key}]`), description=document.getElementById(range.getAttribute('aria-describedby'));
                const mark=range.parentElement.querySelector('.range-default-tick'), bounds=range.getBoundingClientRect(), tick=mark.getBoundingClientRect();
                const factory=Number.parseInt(label,10), fraction=(factory-Number(range.min))/(Number(range.max)-Number(range.min));
                check(description.textContent===`Default: ${label}`,`${key} announces its factory default`);
                check(Math.abs(tick.x+tick.width/2-(bounds.x+9+(bounds.width-18)*fraction))<1,`${key} tick lines up with the default`);
                check(getComputedStyle(mark).pointerEvents==='none',`${key} tick cannot intercept slider input`);
            }
            const marker=slider.parentElement.querySelector('.range-default-tick'), markerLeft=marker.getBoundingClientRect().left;
            window.spacingWrites=bridge.calls.filter(call=>call.command==='save_global_settings').length;
            field.value='49';field.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));
            check(slider.value==='48'&&slider.getAttribute('aria-valuetext')==='48 pixels','pixel entry snaps to supported step');
            check(marker.getBoundingClientRect().left===markerLeft,'marker stays put when the value changes');
            check(q('#global-save-feedback').textContent.includes('Overlay appearance'),'draft feedback');
            check(bridge.calls.filter(call=>call.command==='save_global_settings').length===spacingWrites,'no write before Save');
            click('[data-action=discard-global]');
            check(q('[data-global=edgeSpacing]').value==='12'&&q('.settings-save-bar').hidden,'discard restores saved spacing');
        """)
        snap('global-overlay')
        test('Layout and palette change structure and color without changing selected metrics',"click('[data-global-tab=metrics]');const metrics=qa('[data-metric]:checked').map(input=>input.dataset.metric).join('|');check(metrics,'Compact selects metrics');click('[data-global-tab=overlay]');click('[data-layout=Ribbon]');click('[data-palette=Glacier]');const hud=q('#hud'),brand=q('.hud-layout-brand'),brandText=q('.hud-layout-brand span'),hudBounds=hud.getBoundingClientRect(),textBounds=brandText.getBoundingClientRect();check(hud.dataset.layout==='Ribbon','ribbon preview');check(getComputedStyle(hud).width==='628px','ribbon fits six visible metrics');check(getComputedStyle(brand).flexDirection==='row','generic HUD rule does not top-align brand');check(Math.abs((textBounds.top+textBounds.bottom-hudBounds.top-hudBounds.bottom)/2)<1,'brand text vertically centered');check(hud.style.getPropertyValue('--hud-accent')===window.fixturePalettes.Glacier[0],'glacier accent');check(q('.layout-grid [data-layout=Ribbon]').getAttribute('aria-pressed')==='true','layout card selected');check(q('[data-palette=Glacier]').getAttribute('aria-pressed')==='true','palette swatch selected');click('[data-global-tab=metrics]');check(qa('[data-metric]:checked').map(input=>input.dataset.metric).join('|')===metrics,'metrics unchanged');click('[data-global-tab=overlay]');")
        test('Every overlay palette controls both preview borders',"const expected=Object.fromEntries(Object.entries(window.fixturePalettes).map(([name,colors])=>[name,[colors[0],colors[4]].map(hex=>'rgb('+[1,3,5].map(offset=>parseInt(hex.slice(offset,offset+2),16)).join(', ')+')')]));const hud=q('#hud');for(const [name,[accent,border]] of Object.entries(expected)){click('[data-palette='+name+']');const style=getComputedStyle(hud);check(style.borderLeftColor===accent,name+' accent border');check(style.borderTopColor===border,name+' panel border');}click('[data-palette=Glacier]');")
        snap('global-overlay-ribbon-glacier')
        test('Telemetry and Rose produce the dense preview',"click('[data-layout=Telemetry]');click('[data-palette=Rose]');check(q('#hud').dataset.layout==='Telemetry','telemetry preview');check(q('.hud-telemetry-row'),'dense metric row');check(q('#hud').style.getPropertyValue('--hud-accent')==='#ff82ad','rose accent');")
        snap('global-overlay-telemetry-rose')
        js("click('[data-palette=Redunar]');check(q('.settings-save-bar').hidden,'restored style is clean')")
        test('Hiding Telemetry branding removes the entire header and its space', r"""
            const branding=q('[data-global=branding]'),hud=q('#hud');
            const height=hud.offsetHeight,header=q('.hud-telemetry-head').offsetHeight;
            const metrics=qa('.hud-telemetry-row').map(row=>row.textContent).join('|');
            branding.click();
            check(!q('.hud-telemetry-head')&&hud.firstElementChild.matches('.hud-telemetry-row'),'metrics start at the top');
            check(hud.offsetHeight===height-header,'no space reserved for the header');
            check(qa('.hud-telemetry-row').map(row=>row.textContent).join('|')===metrics,'same labels and values');
            branding.click();
            check(q('.hud-telemetry-head').textContent==='REDUNARFRAME METRICS'&&hud.offsetHeight===height,'full header restored');
            check(q('.settings-save-bar').hidden,'restored branding is clean');
        """)
        test('Global toggles preserve booleans across input and change',"q('[data-global=overlay]').click();click('[data-action=save-global]')")
        pump()
        test('Boolean persisted through native payload',"const save=bridge.calls.findLast(c=>c.command==='save_global_settings');check(save.args.input.overlay===false,'boolean false persisted');check(save.args.expectedRevision==='1','optimistic revision preserved');check(q('#hud').hidden,'overlay off preview');check(q('[data-global=overlay]').getAttribute('aria-label')==='Show overlay','clear visibility label');check(q('.settings-save-bar').hidden,'save hides bar');q('[data-global=overlay]').click();")
        test('Conflicts retain unsaved draft',"bridge.conflict=true;click('[data-action=save-global]')")
        pump()
        test('Conflict feedback and retry state',"check(q('#toast').textContent.includes('changed elsewhere'),'conflict surfaced');check(!q('[data-action=save-global]').disabled,'draft preserved');bridge.conflict=false;click('[data-action=merge-defaults]');")
        pump()
        test('Reload defaults keeps the draft until discard',"check(q('[data-global=overlay]').checked&&!q('[data-action=merge-defaults]'),'draft rebased');click('[data-action=discard-global]');check(!q('[data-global=overlay]').checked,'discard uses saved false');check(q('.settings-save-bar').hidden,'discard hides bar');")
        test('Preset and range update native preview',"click('[data-global-tab=metrics]');click('[data-preset=Custom]');check(!q('[data-metric=FPS]').disabled,'custom metrics enabled');click('[data-global-tab=overlay]');const range=q('[data-global=scale]');range.value='150';range.dispatchEvent(new Event('input',{bubbles:true}));check(q('#hud').style.getPropertyValue('--hud-scale')==='1.5','native geometry scale');check(range.style.getPropertyValue('--range-fill')!=='','precision fill');")
        js("click('[data-global-tab=replay]')");pump()
        test('Draft survives global tab switch with the current recording modes',"check(!q('[data-action=save-global]').disabled,'draft retained across tabs');check([...q('[data-global=fps]').options].map(option=>option.value).join(',')==='60,240','60 and Variable modes');check(!q('.global-grid'),'removed replay card leaves no empty grid column');const a=q('.replay-pref-actions').getBoundingClientRect(),above=q('.replay-pref-actions').previousElementSibling.getBoundingClientRect();check(a.top-above.bottom>=15,'folder action divider spacing')")
        test('Global draft actions remain at viewport bottom while scrolling',"const bar=q('.settings-save-bar'),root=q('.window-content');bar.getAnimations().forEach(a=>a.finish());check(!bar.hidden,'dirty bar shown');root.scrollTo(0,root.scrollHeight);check(Math.abs(innerHeight-bar.getBoundingClientRect().bottom-16)<1,'fixed while scrolled');root.scrollTo(0,0);check(Math.abs(innerHeight-bar.getBoundingClientRect().bottom-16)<1,'fixed at page start');")
        snap('global-replay')
        js("click('[data-global-tab=shortcuts]')");pump()
        js("bridge.keyboardWaiting=true");pump(2800)
        test('Keyboard loss explains automatic recovery and keeps shortcut drafts',"check(q('#shortcut-feedback').textContent.includes('Waiting for keyboard access to return.'),'automatic recovery reason visible');check(!q('[data-action=retry-shortcuts]').hidden,'retry remains available');const input=q('[data-shortcut]');window.reconnectOriginal=input.value;input.value='Ctrl+Alt+Z';input.dispatchEvent(new Event('input',{bubbles:true}));window.reconnectWrites=bridge.calls.filter(call=>['save_shortcuts','activate_shortcuts'].includes(call.command)).length;")
        snap('shortcuts-waiting-keyboard')
        js("bridge.keyboardWaiting=false");pump(2800)
        test('Keyboard recovery becomes active without saving or retrying',"check(q('[data-action=retry-shortcuts]').hidden,'automatically active');check(q('[data-shortcut]').value==='Ctrl+Alt+Z','pending draft retained');check(!q('#shortcut-feedback').textContent.includes('Waiting'),'waiting reason cleared');check(bridge.calls.filter(call=>['save_shortcuts','activate_shortcuts'].includes(call.command)).length===reconnectWrites,'recovery made no writes or retry');const input=q('[data-shortcut]');input.value=reconnectOriginal;input.dispatchEvent(new Event('input',{bubbles:true}));")
        js("bridge.shortcutUnavailable=true");pump(2800);snap('shortcuts-unavailable')
        test('Shortcut failure has a retry action and retains unsaved bindings',"check(!q('[data-action=retry-shortcuts]').hidden,'retry available');check(q('#shortcut-feedback').textContent.includes('No readable keyboard'),'failure reason visible');const input=q('[data-shortcut]');window.previousShortcut=input.value;input.value='Ctrl+Alt+Z';input.dispatchEvent(new Event('input',{bubbles:true}));window.pendingShortcut=input.value;window.shortcutWrites=bridge.calls.filter(call=>call.command==='save_shortcuts').length;click('[data-action=retry-shortcuts]');",350)
        test('Retry activation avoids changing saved or pending shortcuts',"check(q('[data-action=retry-shortcuts]').hidden,'active retry hidden');check(q('[data-shortcut]').value===pendingShortcut,'draft preserved');check(bridge.calls.filter(call=>call.command==='save_shortcuts').length===shortcutWrites,'retry made no preference write');const input=q('[data-shortcut]');input.value=previousShortcut;input.dispatchEvent(new Event('input',{bubbles:true}));")
        test('All nine shortcut assignments remain accessible',"check(document.querySelectorAll('[data-shortcut]').length===9,'nine shortcuts');const shortcut=document.querySelectorAll('[data-shortcut]')[1];shortcut.focus();shortcut.click();shortcut.dispatchEvent(new KeyboardEvent('keydown',{key:'F8',ctrlKey:true,bubbles:true}));click('[data-action=save-global]')")
        pump();test('Separate shortcut save does not discard profile draft',"check(bridge.calls.some(c=>c.command==='save_shortcuts'&&c.args.shortcuts['15']==='Ctrl+F8'),'shortcut payload');click('[data-global-tab=overlay]');check(!q('[data-action=save-global]').disabled,'profile still dirty');click('[data-action=discard-global]')")
        js("click('[data-global-tab=shortcuts]')");snap('global-shortcuts')
        test('Clear all removes every shortcut without changing replay settings',"click('[data-action=clear-shortcuts]');check([...document.querySelectorAll('[data-shortcut]')].every(i=>i.value===''),'all fields blank');click('[data-action=save-global]');",350)
        test('Empty shortcut set saves and disables keyboard activation',"const saved=bridge.calls.findLast(c=>c.command==='save_shortcuts');check(Object.values(saved.args.shortcuts).every(v=>!v),'empty assignments submitted');check(q('#toast').textContent.includes('All shortcuts cleared'),'clear feedback');check(!q('[data-action=save-global]')||q('[data-action=save-global]').disabled,'saved shortcuts clean');")
        snap('shortcuts-cleared')
        route('replay')
        test('Cleared save shortcuts leave no empty badge column',"check(q('.replay-shortcut-slot').hidden,'no reserved space without save bindings');check(q('#save-replay-shortcut').hidden,'no blank shortcut');check(!q('[data-action=save-replay]').disabled,'app save remains available');q('.replay-capture-bar').scrollIntoView({block:'center'});")
        pump();snap('replay-save-cleared')
        route('global');js("click('[data-global-tab=shortcuts]')");pump()
        test('Save shortcut works without a menu shortcut',"const input=document.querySelectorAll('[data-shortcut]')[1];input.focus();input.click();input.dispatchEvent(new KeyboardEvent('keydown',{key:'F8',bubbles:true}));click('[data-action=save-global]');",350)
        test('Menu can be reassigned after clearing all shortcuts',"const saved=bridge.calls.findLast(c=>c.command==='save_shortcuts');check(saved.args.shortcuts['15']==='F8'&&!saved.args.shortcuts.overlay,'save-only binding');const input=q('[data-shortcut]');input.focus();input.click();input.dispatchEvent(new KeyboardEvent('keydown',{key:'T',ctrlKey:true,shiftKey:true,bubbles:true}));click('[data-action=save-global]');",350)
        js("click('[data-global-tab=replay]')");pump()
        test('Automatic replay replaces the global off control',"check(!q('[data-global=replay]'),'no replay off control');check(q('#workspace').textContent.includes('Automatic'),'automatic status');q('[data-replay-preference=outside]').click();",350)
        test('Outside click preference does not resend a stale shortcut',"const write=bridge.calls.findLast(c=>c.command==='set_replay_overlay_behavior');check(Object.keys(write.args).length===1&&Object.hasOwn(write.args,'closeOnOutsideClick'),'only changed preference sent');check(values.shortcuts.overlay==='Ctrl+Shift+T','new menu shortcut retained');")
        js("bridge.idle=false;window.dispatchEvent(new Event('focus'))")
        wait_for("q('[data-replay-preference=microphone]').disabled")
        test('Microphone mode is locked during the current game session',"check(q('[data-replay-preference=microphone]').disabled,'active-session lock');check(q('[data-replay-preference=microphone]').closest('.field').innerText.includes('next game launch')&&q('#microphone-input-help').textContent.includes('game must be closed'),'honest microphone timing');check(q('#workspace').textContent.includes('/fixture/Videos/Redunar Replays'),'visible save directory');bridge.idle=true;")
        wait_for("!q('[data-replay-preference=microphone]').disabled")
        test('Microphone toggle is busy until the native write completes',"q('[data-replay-preference=microphone]').click();check(q('[data-replay-preference=microphone]').disabled,'pending write disabled');check(!q('[data-replay-preference=microphone]').checked,'saved state retained while pending');",250)
        test('Microphone toggle recovers after success without changing tabs',"const input=q('[data-replay-preference=microphone]');check(input.checked&&!input.disabled,'success checked and interactive');input.focus();check(document.activeElement===input,'keyboard focus');check(q('#toast').textContent.includes('new sessions'),'next-session notice');input.click();",250)
        test('Microphone Off and native payload remain truthful',"check(!q('[data-replay-preference=microphone]').checked&&!q('[data-replay-preference=microphone]').disabled,'off and interactive');check(bridge.calls.findLast(c=>c.command==='set_replay_microphone').args.mode==='off','off payload');check(q('#toast').textContent.includes('disabled for new sessions'),'off notice');bridge.failMicrophone=true;q('[data-replay-preference=microphone]').click();",250)
        test('Microphone failed write restores saved state and retry availability',"check(!q('[data-replay-preference=microphone]').checked&&!q('[data-replay-preference=microphone]').disabled,'failed write recovered');check(q('#toast').textContent.includes('Fixture microphone write failed'),'honest failure');bridge.failMicrophone=false;")
        snap('microphone-normal')
        window.resize(640,950);pump()
        test('Microphone and save directory fit a compact workspace',"q('[data-replay-preference=microphone]').scrollIntoView({block:'center'});check(document.documentElement.scrollWidth<=innerWidth,'no compact overflow');")
        snap('microphone-compact')
        window.resize(1440,1000);pump()
        js("bridge.idle=true")
        route('history')
        wait_for("q('.hp-chart')&&!q('[data-action=reload-history]').disabled")
        snap('history')

        def history_fixture(records):
            js("bridge.historyFixture="+records+";click('[data-action=reload-history]')")
            wait_for("q('[data-refresh-key=history]')?.dataset.refreshState==='success'&&!q('[data-action=reload-history]').disabled")

        def history_check(name, source):
            test(name, r"""
              const slider=q('#session-time'), chart=q('.hp-chart');
              const inspect=time=>{
                slider.value=time;
                slider.dispatchEvent(new Event('input',{bubbles:true}));
              };
              const key=key=>slider.dispatchEvent(new KeyboardEvent('keydown',{key,bubbles:true,cancelable:true}));
              const metric=name=>click('[data-plot-metric='+name+']');
              const lines=()=>qa('.hp-chart > path[fill=none]');
              const points=line=>line.getAttribute('d').slice(1).split('L').map(pair=>pair.split(' ').map(Number));
              const readings=()=>qa('.hp-now b').map(el=>el.textContent);
              const dots=()=>qa('.hp-chart > g > circle');
              const marker=()=>q('.hp-chart > g > path').getPointAtLength(0).x;
              const axis=()=>{
                const grid=qa('.hp-chart > path:not([fill])');
                const labels=qa('.hp-chart > text').filter(el=>!el.textContent.includes(':'));
                check(grid.length>=2&&grid.length===labels.length,'one label per grid line');
                const ticks=labels.map(el=>parseFloat(el.textContent));
                const start=grid[0].getPointAtLength(0),end=grid[0].getPointAtLength(grid[0].getTotalLength());
                const top=grid.at(-1).getPointAtLength(0).y;
                const value=y=>ticks[0]+(start.y-y)/(start.y-top)*(ticks.at(-1)-ticks[0]);
                const x=time=>start.x+(end.x-start.x)*time/Number(slider.max);
                return {grid,labels,ticks,value,x};
              };
            """+source)

        history_fixture("""Array.from({length:20},(_,i)=>({id:i+1,game:'Scroll test '+i,
          started_unix:1789300000-i*86400,duration_seconds:1800,average_fps:60,
          timeline:[{elapsed_seconds:0,fps:60},{elapsed_seconds:1800,fps:60}]}))""")
        test('History scrolling stays inside the bordered session browser', """
          const rail=q('.history-page aside').getBoundingClientRect(),list=q('.hp-sessions');
          const viewport=list.getBoundingClientRect(),card=q('.hp-row').getBoundingClientRect();
          check(list.scrollHeight>list.clientHeight,'overflow fixture');
          check(viewport.left>rail.left&&viewport.right<rail.right,'scroll box stays inside card');
          check(viewport.right<q('.hp-right').getBoundingClientRect().left-2,'scrollbar stays clear of detail');
          check(card.right<=viewport.right-16&&list.scrollWidth===list.clientWidth,'scrollbar cannot overlay session content');
        """)
        snap('history-scrollbar-gap')
        history_fixture('null')
        history_check('History chart and inspector retain recorded data', """
          metric('temperature');inspect(1200);
          check(readings()[2]==='61 °C / 32%','CPU sample');
          check(readings()[3]==='67 °C / 81%','GPU sample');
          check(lines().length===2&&dots().length===2,'both traces and selected samples');
        """)
        snap('history-temperatures')
        history_check('History labels align with grid lines and include units', """
          const {grid,labels}=axis();
          labels.forEach((label,i)=>{
            const rect=label.getBoundingClientRect(),line=grid[i].getBoundingClientRect();
            check(Math.abs(rect.top+rect.height/2-line.top)<3,'tick and grid line align');
            check(label.textContent.endsWith('°'),'temperature unit');
            check(rect.left>=chart.getBoundingClientRect().left&&rect.right<line.left,'readable axis gutter');
          });
        """)
        history_check('History thumb, marker, output and selected observation agree', """
          const {x}=axis();
          for(const [request,index] of [[0,0],[900,47],[1800,95]]){
            inspect(request);
            const time=Number(slider.value);
            check(Math.abs(time-index*1800/95)<.001,'snapped to recorded time');
            check(Math.abs(marker()-x(time))<.01,'marker matches slider within the plot');
            check(Math.abs(parseFloat(slider.style.getPropertyValue('--range-fill'))-100*time/1800)<.001,'thumb fill matches selection');
            const output=q('.hp-pin output').textContent;
            check(slider.getAttribute('aria-valuetext')===output&&q('.hp-pin').getAttribute('aria-label').endsWith(output),'accessible time agrees');
            const [minutes,seconds]=output.split(':').map(Number);
            check(Math.abs(minutes*60+seconds-time)<.001,'visible time agrees');
          }
          key('ArrowLeft');
          check(Math.abs(Number(slider.value)-94*1800/95)<.001,'previous actual observation');
        """)
        history_check('History uses a 0–100 percent axis for the recorded peak', """
          metric('utilization');
          check(axis().labels.map(el=>el.textContent).join('|')==='0%|25%|50%|75%|100%','load ticks');
        """)
        snap('history-load')
        history_check('History graph retains all observations and actual FPS scale', """
          metric('fps');
          check(points(lines()[0]).length===96,'all journal observations retained');
          check(axis().ticks.at(-1)===150&&readings()[0].endsWith(' FPS'),'raw FPS extrema determine scale');
        """)
        snap('history-fps')
        js("qa('#toast .toast-dismiss').forEach(button=>button.click());q('.hp-chart').scrollIntoView({block:'start'})")
        snap('history-inspector')
        js("q('.window-content').scrollTo(0,0)")
        history_fixture("""[{id:20,game:'Known temperature and load readings',started_unix:1789300000,duration_seconds:12,
          timeline:[0,3,9,12].map((elapsed_seconds,i)=>({elapsed_seconds,fps:[60,80,90,120][i],
            frame_time_ms:[10,20,5,12][i],cpu_temperature_celsius:[70,80,75,70][i],
            gpu_temperature_celsius:[75,72,80,75][i],cpu_utilization_percent:[25,80,75,100][i],
            gpu_utilization_percent:[60,40,80,0][i]}))}]""")
        history_check('All History metrics plot the values shown by the inspector', """
          const cases=[
            ['fps',[[60,80,90,120]],0,0],['frame-time',[[10,20,5,12]],1,0],
            ['temperature',[[70,80,75,70],[75,72,80,75]],2,0],
            ['utilization',[[25,80,75,100],[60,40,80,0]],2,1]
          ];
          for(const [name,values,offset,field] of cases){
            metric(name);
            const {grid,ticks,x,value}=axis(),traces=lines().map(points);
            check(traces.length===values.length,'expected series for '+name);
            for(const [index,time] of [0,3,9,12].entries()){
              inspect(time);
              for(const [series,expected] of values.entries()){
                const [px,py]=traces[series][index],reading=readings()[offset+series].split(' / ')[field];
                check(Math.abs(value(py)-expected[index])<.02,name+' trace agrees with axis');
                check(parseFloat(reading)===expected[index],name+' inspector agrees');
                check(Math.abs(px-x(time))<.01&&Math.abs(px-marker())<.01,'cursor and observation agree');
                check(Math.abs(Number(dots()[series].getAttribute('cy'))-py)<.01,'selected dot lies on trace');
                if(expected[index]===80&&offset===2){
                  check(py<grid[ticks.indexOf(75)].getPointAtLength(0).y,'80 lies above the 75 tick');
                }
              }
            }
          }
        """)
        history_check('CPU and GPU use distinct consistent trace and legend colors', """
          for(const name of ['temperature','utilization']){
            metric(name);
            const colors=lines().map(line=>getComputedStyle(line).stroke);
            check(colors.join('|')==='rgb(239, 78, 89)|rgb(226, 183, 101)','CPU red and GPU gold');
            for(const [i,device] of ['CPU','GPU'].entries()){
              const item=qa('.hp-legend span')[i];
              check(item.textContent===device&&getComputedStyle(item.querySelector('i')).borderTopColor===colors[i],device+' legend');
              check(getComputedStyle(qa('.hp-now b')[i+2]).color===getComputedStyle(q('.hp-now b')).color,device+' neutral reading');
            }
          }
        """)
        js("click('[data-plot-metric=temperature]');const slider=q('#session-time');slider.value=3;slider.dispatchEvent(new Event('input',{bubbles:true}));q('.hp-chart').scrollIntoView({block:'start'})")
        snap('history-temperature-accuracy')
        js("click('[data-plot-metric=utilization]');q('.hp-chart').scrollIntoView({block:'start'})")
        snap('history-load-accuracy')
        js("q('.window-content').scrollTo(0,0)")
        history_fixture("""[{id:21,game:'Fractional load readings',started_unix:1789300000,duration_seconds:12,
          timeline:[0,3,9,12].map((elapsed_seconds,i)=>({elapsed_seconds,
            cpu_utilization_percent:[0,24.9999,25.0001,37.4256][i],gpu_utilization_percent:[10,20,30,40][i]}))}]""")
        history_check('Load uses session extrema and retains journal fractions at every cursor', """
          metric('utilization');
          const {labels,value,x}=axis(),traces=lines().map(points);
          check(labels.at(-1).textContent==='40%','low-load scale follows session');
          const values=[[0,24.9999,25.0001,37.4256],[10,20,30,40]];
          for(const [i,time] of [0,3,9,12].entries()){
            inspect(time);
            for(const [series,expected] of values.entries()){
              check(readings()[series+2].split(' / ')[1]===expected[i]+'%','exact journal percentage');
              const [px,py]=traces[series][i],cy=Number(dots()[series].getAttribute('cy'));
              check(Math.abs(value(cy)-expected[i])<.00001,'cursor preserves fractional value');
              check(Math.abs(py-cy)<.006,'path agrees to its hundredth-pixel precision');
              check(Math.abs(px-x(time))<.01&&Math.abs(px-marker())<.01,'cursor visits exact observation');
            }
          }
        """)
        js("q('.hp-chart').scrollIntoView({block:'start'})")
        snap('history-fractional-load')
        js("click('[data-plot-metric=fps]')")
        history_fixture("""[{id:10,game:'Sparse recorded session',started_unix:1789300000,duration_seconds:20,
          timeline:[{elapsed_seconds:2,fps:60,frame_time_ms:16.67},{elapsed_seconds:3,fps:360,frame_time_ms:2.78},
            {elapsed_seconds:9,fps:null},{elapsed_seconds:12,fps:45,frame_time_ms:22.22}]}]""")
        history_check('Sparse History preserves peaks, gaps and unavailable time', """
          const {ticks,x}=axis(),trace=points(lines()[0]);
          check(ticks.at(-1)===400,'spike scale');
          check(lines().length===1&&trace.length===2,'gap splits trace');
          check(Math.abs(Number(q('.hp-chart > circle').getAttribute('cx'))-x(12))<.01,'isolated sample visible');
          check(Math.abs(trace[0][0]-x(2))<.01,'no fabricated session-start point');
          inspect(3);check(readings()[0]==='360 FPS','recorded peak');
          inspect(9);check(readings()[0]==='—'&&!dots().length,'missing sample remains missing');
          inspect(0);check(readings()[0]==='—'&&q('.hp-status').textContent.includes('No reading'),'no extrapolated FPS');
          check(q('.hp-pin output').textContent==='00:00','empty position time');
        """)
        js("q('.hp-chart').scrollIntoView({block:'start'})")
        snap('history-gaps')
        js("q('.window-content').scrollTo(0,0)")
        history_fixture("[{id:11,game:'Legacy retained frames',started_unix:1789300000,duration_seconds:10,frame_intervals_ns:[500000,20000000]}]")
        history_check('Legacy History keeps fractional timestamps and uncapped FPS', """
          check(readings()[0]==='50 FPS','last retained frame');
          key('ArrowLeft');
          check(readings()[0]==='2000 FPS','uncapped reciprocal');
          check(q('.hp-pin output').textContent==='00:09.98','fractional retained time');
          key('End');check(readings()[0]==='50 FPS','exact end after range round-trip');
        """)
        history_fixture("[{id:12,game:'No observations',started_unix:1789300000,duration_seconds:0}]")
        history_check('Empty History disables the timeline without inventing numbers', """
          check(slider.disabled&&q('.hp-pin').disabled,'disabled timeline');
          check(readings()[0]==='—','unknown FPS');
          check(q('.hp-pin output').textContent==='00:00','zero duration');
          check(!lines().length&&!dots().length&&!q('.hp-chart > circle')&&chart.textContent.includes('No readings'),'no fabricated graph');
        """)
        history_fixture('null')
        route('settings');snap('settings')
        test('Debug log distinguishes saved opt-in from runtime health',"check(q('#diagnostic-log-status').textContent===''&&q('#diagnostic-log-status').hidden,'off status omitted');check(q('#diagnostic-log-status').getBoundingClientRect().height===0,'off status leaves no gap');q('[data-preference=diagnostic-log]').click()")
        pump();test('Debug log enable requires restart',"check(q('#diagnostic-log-status').textContent.includes('Restart Redunar')&&!q('#diagnostic-log-status').hidden,'preference alone is not active');bridge.logStatus='active';")
        pump(2800);test('Active logging is observed from native status',"check(q('#diagnostic-log-status').textContent.includes('active on this device'),'live health');bridge.failDaemon=true;")
        pump(2800);test('Rejected native status clears stale active logging',"check(!q('#diagnostic-log-status').textContent.includes('active on this device'),'stale active cleared');check(q('#diagnostic-log-status').textContent.includes('unavailable'),'unknown health visible');bridge.failDaemon=false;bridge.logStatus='unavailable';")
        pump(2800);test('Write failure appears while saved switch stays enabled',"check(q('#diagnostic-log-status').textContent.includes('Logging is unavailable'),'failure visible');check(q('[data-preference=diagnostic-log]').checked,'saved opt-in retained');")
        snap('settings-log-unavailable')
        window.resize(980,740);pump();snap('settings-log-unavailable-compact')
        test('Logger failure remains readable at compact width',"check(document.documentElement.scrollWidth<=innerWidth+1,'no horizontal overflow');check(q('#diagnostic-log-status').textContent.includes('Logging is unavailable'),'failure retained');")
        window.resize(1440,1000);pump()

        js("bridge.logStatus='off';q('[data-preference=diagnostic-log]').click()");pump(1400)

        test('Settings exposes only current preferences',"check(!q('[data-module]'),'no module switches');check(!q('[data-preference=motion]'),'no motion toggle');check(!q('[data-action=reload-preferences]'),'no reload button');check(!q('#workspace').textContent.includes('Feature modules'),'no module section');check(!q('.app-about'),'no redundant about card');check(!q('#workspace').textContent.includes('Measurement & storage'),'no fixed implementation counters');check(q('[data-preference=automatic-updates]').checked,'automatic updates default on');check(q('[data-action=install-update]').textContent==='Update now','startup update remains actionable');q('[data-preference=tray]').click()")
        pump();test('Tray persists through the native command',"check(bridge.calls.some(c=>c.command==='set_close_to_tray'&&c.args.enabled===true),'tray save');check(q('[data-preference=tray]').checked,'saved tray state');")
        js("q('[data-preference=tray]').click()");pump()
        test('Disabling tray sends the native removal immediately',"check(bridge.calls.findLast(c=>c.command==='set_close_to_tray').args.enabled===false,'native removal requested');check(!q('[data-preference=tray]').checked,'disabled state shown');")
        js("click('[data-action=install-update]')");pump()
        test('Verified startup update keeps retry available',"check(bridge.calls.some(c=>c.command==='install_update'),'native update request');check(q('[data-action=install-update]').textContent==='Retry update','unconfirmed install can retry');check(q('[data-action=check-for-updates]').getAttribute('aria-label')==='Check for updates','accessible refresh remains available');check(q('[data-update-state]').textContent.includes('Installation not confirmed'),'installer exit is not success');check(q('.sidebar-version-number').textContent==='v0.1.2','current version retained');check(q('#toast').textContent.includes('Installation is unconfirmed'),'update feedback');")
        snap('settings-handoff')
        js("q('[data-preference=automatic-updates]').click()");pump(500)
        test('Automatic update preference persists independently',"check(bridge.calls.findLast(c=>c.command==='set_automatic_updates').args.enabled===false,'automatic checks disabled');check(!q('[data-preference=automatic-updates]').checked,'saved update preference shown');click('[data-action=check-for-updates]');")
        pump();test('Manual update check reports authenticated-source readiness honestly',"check(bridge.calls.some(c=>c.command==='check_for_updates'),'manual native check');check(q('[data-update-state]').textContent==='Updates unavailable','honest readiness state');check(q('#toast').textContent.includes('not configured'),'honest check feedback');")
        snap('settings-updates')
        pump(700);js("bridge.installedUpdate=true;click('[data-action=check-for-updates]')");pump()
        test('Installed package requires restart without offering a second install',"check(q('[data-update-state]').textContent==='Update installed','installed package recognized');check(!q('[data-action=install-update]'),'cannot reinstall completed package');check(q('[data-action=restart-redunar]'),'restart available');check(bridge.calls.findLast(c=>c.command==='check_for_updates').args.refreshPending===true,'manual check requests newest signed release')")
        snap('settings-restart-needed')
        js('bridge.installedUpdate=false')
        route('overview');route('settings')

        route('overview')
        test('Shared capture bar saves directly on Overview',"check(q('.capture-status-heading').textContent==='Ready to save','ready summary');check(!q('.capture-summary-actions'),'no extra editor link');q('#save-duration').value='60';q('#save-duration').dispatchEvent(new Event('change',{bubbles:true}));check(q('#save-replay-shortcut').hidden,'no invented binding');")
        route('replay')
        test('Duration selection carries between Overview and Replay',"check(q('#save-duration').value==='60','shared selected duration');q('#save-duration').value='30';q('#save-duration').dispatchEvent(new Event('change',{bubbles:true}));check(q('#save-replay-shortcut').textContent===(values.shortcuts['30']||''),'saved binding only');check(!q('[data-player=mute]')&&!q('#player-volume'),'no playback audio controls');window.retainedVideo=q('#clip-video');")
        test('Duplicate favorite actions submit once and preserve the player',"window.retainedFavorite=q('[data-favorite-clip]');window.favoriteBefore=bridge.calls.filter(c=>c.command==='set_clip_details').length;click('[data-favorite-clip]');retainedFavorite.click();",200)
        test('Favorite is persisted through the native DTO and survives reload',"check(bridge.calls.filter(c=>c.command==='set_clip_details').length===favoriteBefore+1,'one pending mutation');check(q('[data-favorite-clip]').getAttribute('aria-pressed')==='true','favorite acknowledged');check(q('[data-favorite-clip]')===retainedFavorite,'favorite control stays mounted');check(q('[data-favorite-clip] [data-lucide=heart]'),'heart artwork');check(q('#clip-video')===retainedVideo,'player mounted');click('[data-action=reload-clips]');",200)
        test('Failed favorite persistence retains the saved state',"bridge.failFavorite=true;click('[data-favorite-clip]');",200)
        test('Favorite failure remains recoverable and preserves playback',"check(q('[data-favorite-clip]').getAttribute('aria-pressed')==='true','saved favorite retained');check(q('#toast').textContent.includes('Fixture favorite persistence failed'),'error shown');check(!q('[data-favorite-clip]').disabled,'retry available');check(!q('.favorite-burst'),'no success burst on failure');bridge.failFavorite=false;")
        test('Favorites and empty search can be cleared without remounting the video',"window.retainedVideo=q('#clip-video');click('[data-clip-scope=favorites]');check(qa('[data-clip]').length===1,'favorite scope');q('#clip-search').value='no possible match';q('#clip-search').dispatchEvent(new Event('input',{bubbles:true}));check(q('.clip-empty strong').textContent==='No matching clips','plain empty state');click('[data-action=clear-clip-filters]');check(qa('[data-clip]').length===3,'cleared scopes');check(q('#clip-video')===retainedVideo,'retained playback');")
        test('Filename editor hides the extension',"click('[data-action=edit-clip-filename]');check(!q('[name=newFileName]').value.endsWith('.mkv'),'stem only');check(!q('#dialog-body').textContent.includes('Keep .mkv'),'no extension explanation');q('[name=newFileName]').value='A renamed recording';bridge.failRename=true;q('#clip-filename-form').requestSubmit();",200)
        test('Collision keeps the dialog, stem and original selected filename',"check(q('#dialog').open,'failure retained');check(q('#dialog-error').textContent.includes('already exists'),'collision explanation');check(q('[name=newFileName]').value==='A renamed recording','draft retained');check(q('[data-selected-clip-title]').textContent.includes('redunar-replay'),'original retained');bridge.failRename=false;q('#clip-filename-form').requestSubmit();",200)
        test('Rename updates actual filename while preserving game favorite and mounted player',"check(q('[data-selected-clip-title]').textContent==='A renamed recording.mkv','filename returned by native');check(q('.native-video-caption strong').textContent===games[0].name,'game retained');check(q('[data-favorite-clip]').getAttribute('aria-pressed')==='true','favorite retained');check(q('#clip-video')===retainedVideo,'player not rebuilt');check(!q('#dialog').open,'success closes editor');")
        test('Storage differentiates real drive capacity from recording bytes',"check(q('.storage-free').textContent.includes('137.4 GB'),'free capacity');check(q('.storage-summary').getAttribute('aria-label').includes('512.0 GB total'),'drive capacity');check(q('.storage-summary').getAttribute('aria-label').includes('204.0 MB'),'recording size');bridge.lowDisk=true;click('[data-action=reload-clips]');",200)
        test('Low space has user controlled guidance without recording deletion',"check(q('.storage-warning').textContent.includes('Low disk space'),'warning');check(qa('[data-clip]').length===3,'clips retained');bridge.lowDisk=false;")
        test('Sidebar collapses across page navigation',"click('[data-sidebar-toggle]');check(document.documentElement.dataset.sidebar==='collapsed','collapsed');check(q('[data-sidebar-toggle]').getAttribute('aria-label')==='Expand sidebar','accessible expansion');")
        route('history')
        test('History comparison requires an explicit same-game session', """
          check(document.documentElement.dataset.sidebar==='collapsed','shared presentation');
          const select=q('#session-peer'),trigger=select.nextElementSibling;
          check(select.value===''&&!q('.hp-stat em')&&!q('.hp-now small'),'no automatic comparison');
          check(select.options.length===2&&select.options[0].value===''&&select.options[1].value==='1','one same-game peer and empty choice');
          trigger.click();
          const menu=document.getElementById(trigger.getAttribute('aria-controls'));
          check(menu.children.length===2,'shared selector offers only eligible sessions');
          menu.children[1].click();
          check(q('#session-peer').value==='1'&&q('.hp-stat em').textContent==='+1 FPS','explicit comparison');
          check(qa('.hp-now small').length===4&&qa('.hp-chart > path[fill=none]').length===2,'comparison readings and trace');
          click('[data-sidebar-toggle]');
        """)
        route('global');js("click('[data-global-tab=replay]');bridge.idle=true;window.dispatchEvent(new Event('focus'))")
        wait_for("!q('[data-replay-preference=microphone]').disabled")
        window.resize(2034,1000);pump()
        test('Fullscreen microphone controls fill the input row below its label',"const row=q('.microphone-device'),controls=q('.microphone-device-controls'),trigger=controls.querySelector('.precision-select-trigger'),refresh=controls.querySelector('[data-action=reload-microphone-devices]');const r=row.getBoundingClientRect(),g=controls.getBoundingClientRect(),s=trigger.getBoundingClientRect(),b=refresh.getBoundingClientRect();check(g.top>=row.firstElementChild.getBoundingClientRect().bottom,'group below input label');check(Math.abs(g.right-r.right)<2&&Math.abs(g.left-r.left)<2,'controls span row');check(s.left>=b.right+10,'refresh sits left of selector');check(Math.abs((b.top+b.bottom)/2-(s.top+s.bottom)/2)<2,'vertical centers match');check(trigger.disabled,'off input is disabled');check(q('#microphone-input-help').hidden&&trigger.getAttribute('aria-describedby')?.includes('microphone-input-help'),'stable disabled reason is accessible');check(refresh.disabled&&refresh.getAttribute('aria-label')==='Refresh inputs'&&b.width===40&&b.height===40,'named square refresh control disabled with microphone');q('.microphone-device').scrollIntoView({block:'center'});")
        snap('microphone-fullscreen-off')
        js("q('[data-replay-preference=microphone]').click()");pump(200)
        wait_for("!q('[data-microphone-source]').disabled")
        test('Enabled input supports the shared selector keyboard interaction',"const trigger=q('.microphone-device-controls .precision-select-trigger');check(!trigger.disabled,'enabled selector');trigger.click();check(trigger.getAttribute('aria-expanded')==='true','menu opens');trigger.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));check(trigger.getAttribute('aria-expanded')==='false','menu dismisses');")
        snap('microphone-fullscreen-on')
        window.resize(640,720);pump()
        test('Microphone input and refresh wrap beneath the label without overflow',"const row=q('.microphone-device'),label=row.firstElementChild.getBoundingClientRect(),controls=q('.microphone-device-controls').getBoundingClientRect();check(controls.top>=label.bottom,'controls sit below label');check(document.documentElement.scrollWidth<=innerWidth+1,'no narrow overflow');row.scrollIntoView({block:'center'});")
        snap('microphone-input-narrow')
        window.resize(2034,1000);pump()
        test('Input selection applies through native preferences',"q('[data-microphone-source]').value='usb-mic';q('[data-microphone-source]').dispatchEvent(new Event('change',{bubbles:true}));",200)
        test('Input save failure leaves the actual saved selection visible',"check(q('[data-microphone-source]').value==='usb-mic','saved USB input');bridge.failMicrophone=true;q('[data-microphone-source]').value='internal-mic';q('[data-microphone-source]').dispatchEvent(new Event('change',{bubbles:true}));",200)
        test('Input discovery failure offers retry without clearing the saved input',"check(q('[data-microphone-source]').value==='usb-mic','failed write preserved saved input');bridge.failMicrophone=false;bridge.failInputs=true;click('[data-action=reload-microphone-devices]');",200)
        test('Input discovery error stays below the controls',"const row=q('.microphone-device'),status=row.querySelector('.microphone-device-status').getBoundingClientRect(),controls=row.querySelector('.microphone-device-controls').getBoundingClientRect(),r=row.getBoundingClientRect();check(status.top>=controls.bottom,'error has its own line');check(Math.abs(status.left-r.left)<2&&Math.abs(status.right-r.right)<2,'error spans row');row.scrollIntoView({block:'center'});")
        snap('microphone-input-discovery-error')
        wait_for("!q('[data-action=reload-microphone-devices]').disabled")
        test('Unavailable saved input is explicit and can recover after discovery retry',"check(q('[data-microphone-source]').value==='usb-mic','no silent default substitution');check(q('.microphone-device').textContent.includes('Saved input unavailable'),'unplugged indication');check(q('.microphone-device').textContent.includes('Fixture audio server unavailable'),'error shown');bridge.failInputs=false;click('[data-action=reload-microphone-devices]');",200)
        test('Native folder picker cancellation retains the folder',"check(q('[data-microphone-source]').value==='usb-mic','retry recovered');click('[data-action=change-replay-folder]');bridge.pickedFolder=null;click('[data-pick-folder]');",100)
        test('Folder selection passes a parent and default reset does not move media',"check(q('[name=parent]').value==='','cancel retained field');bridge.pickedFolder='/fixture/Captures';click('[data-pick-folder]');",100)
        js("check(q('[name=parent]').value==='/fixture/Captures','native selection');q('#replay-folder-form').requestSubmit();");pump(200)
        test('Default folder label is clear and resets only saved parent',"check(q('.path-value').textContent==='/fixture/Captures/Redunar Replays','owned child');check(q('[data-action=reset-replay-folder]').textContent==='Use default folder','plain reset label');click('[data-action=reset-replay-folder]');",200)
        test('Default folder reset preserves all recording entries',"check(bridge.calls.findLast(c=>c.command==='set_replay_save_parent').args.parent===null,'default parent');check(bridge.clips.length===3,'no recordings moved/deleted');check(q('.path-value').textContent==='/fixture/Videos/Redunar Replays','default child');bridge.idle=false;")
        route('replay');snap('replay-integrated')
        route('replay');snap('replay-loading')
        test('Replay cards show filename and retain recorded game',"const first=q('[data-clip]');check(first.querySelector('.clip-game').textContent===games[0].name,'game attribution remains visible');check(first.querySelector('.clip-title').textContent==='A renamed recording.mkv','filename remains available');check(q('.native-video-caption strong').textContent===games[0].name,'selected player names game');")
        test('Obsolete replay preview controls are absent',"check(!q('[data-action=preview-replay-menu]'),'no preview action');check(!q('#replay-preview'),'no preview dialog');")
        route('overview');js('bridge.unavailable=true');wait_for("q('#ram-used').textContent==='—'");test('Unavailable RAM never displays stale measurements',"check(q('#ram-used').textContent==='—','RAM cleared');check(q('#ram-meter').style.width==='0%','unavailable meter cleared');bridge.unavailable=false;")
        window.resize(1040,900);pump();route('history');js("qa('#toast .toast-dismiss').forEach(button=>button.click());q('.hp-plot').scrollIntoView({block:'start'})");snap('history-compact')
        test('History remains readable at compact width',"check(document.documentElement.scrollWidth<=innerWidth+1,'history overflow');check(q('.hp-plot svg').getBoundingClientRect().width>200,'plot remains visible');")
        js("bridge.idle=true");pump(2400)
        route('global');snap('global-compact')
        test('Compact window does not overflow horizontally',"check(document.documentElement.scrollWidth<=innerWidth+1,'horizontal overflow');check(bridge.errors.length===0,bridge.errors.join('; '));")
        js("click('[data-global-tab=overlay]');q('[data-global=overlay]').click();qa('#toast .toast-dismiss').forEach(button=>button.click())")
        test('Compact global draft actions remain at window bottom',"const bar=q('.settings-save-bar');bar.getAnimations().forEach(a=>a.finish());const rect=bar.getBoundingClientRect();check(Math.abs(innerHeight-rect.bottom-16)<1,'compact bottom '+JSON.stringify({width:innerWidth,height:innerHeight,bottom:rect.bottom,sidebar:document.documentElement.dataset.sidebar}));check(rect.right<=innerWidth,'compact right edge');")
        snap('global-dirty-compact')
        window.resize(640,720);pump()
        test('Narrow draft actions fit the viewport and hide after discard',"const bar=q('.settings-save-bar');bar.getAnimations().forEach(a=>a.finish());const rect=bar.getBoundingClientRect();check(Math.abs(innerHeight-rect.bottom-16)<1,'narrow bottom');for(const button of bar.querySelectorAll('button')){const b=button.getBoundingClientRect();check(b.left>=0&&b.right<=innerWidth&&b.bottom<=innerHeight,'visible action');}check(document.documentElement.scrollWidth<=innerWidth+1,'narrow overflow');")
        snap('global-dirty-narrow')
        js("click('[data-action=discard-global]')")
        test('Discard removes the narrow action bar',"check(q('.settings-save-bar').hidden,'bar hidden');check(document.body.dataset.unsaved==='false','content clearance removed');")
        # Visibility belongs to the same explicit draft in both idle and live sessions.
        window.resize(1440,1000)
        view.load_uri(f'http://127.0.0.1:{server.server_port}/#global');pump(1800)
        js("window.savedBefore=bridge.calls.filter(c=>c.command==='save_global_settings').length;q('[data-global=scale]').value='105';q('[data-global=scale]').dispatchEvent(new Event('input',{bubbles:true}));q('[data-global=overlay]').click();")
        test('Running overlay visibility waits for Save changes',"check(bridge.calls.filter(c=>c.command==='save_global_settings').length===savedBefore,'toggle did not persist');check(!q('[data-global=overlay]').checked,'draft hidden');check(!q('.settings-save-bar').hidden,'save actions visible');check(!q('.overlay-save-mode'),'no save-mode badge');check(q('.overlay-visibility-description').textContent.includes('Save changes'),'explicit save explained');click('[data-action=discard-global]');check(q('[data-global=overlay]').checked&&q('[data-global=scale]').value==='100','discard restores saved values');")
        js("q('[data-global=overlay]').click();click('[data-action=save-global]')");pump(400)
        test('Saving running overlay visibility uses the production profile contract',"const save=bridge.calls.findLast(c=>c.command==='save_global_settings');check(save.args.input.overlay===false,'hidden persisted');check(!('replayEnabled' in save.args.input)&&!('storageLimit' in save.args.input),'current production profile fields');check(!q('[data-global=overlay]').checked&&q('.settings-save-bar').hidden,'saved state clean');")
        snap('global-live-overlay-hidden')
        js("q('[data-global=scale]').value='105';q('[data-global=scale]').dispatchEvent(new Event('input',{bubbles:true}));q('[data-global=overlay]').click();bridge.conflict=true;click('[data-action=save-global]')");pump(400)
        test('Failed running overlay save keeps the draft available for retry',"check(q('[data-global=overlay]').checked,'unsaved show choice retained');check(q('[data-global=scale]').value==='105','appearance draft retained');check(!q('[data-action=save-global]').disabled,'retry enabled');check(q('#toast').textContent.includes('changed elsewhere'),'error visible');bridge.conflict=false;click('[data-action=discard-global]');check(!q('[data-global=overlay]').checked&&q('[data-global=scale]').value==='100','discard restores last saved profile');check(q('.settings-save-bar').hidden,'draft bar cleared');")
        js("q('[data-global=overlay]').click();click('[data-action=save-global]')");pump(400)
        test('Running overlay visibility can be saved again',"check(bridge.calls.findLast(c=>c.command==='save_global_settings').args.input.overlay===true,'shown persisted');check(q('[data-global=overlay]').checked&&q('.settings-save-bar').hidden,'saved shown and clean');check(bridge.errors.length===0,bridge.errors.join('; '));")
        test('Saving edge spacing uses the normal profile command during a game', r"""
            const slider=q('[data-global=edgeSpacing]');
            check(!slider.disabled,'spacing editable during session');
            slider.value='48';slider.dispatchEvent(new Event('input',{bubbles:true}));
            click('[data-action=save-global]');
        """)
        wait_for("values.edgeSpacing===48&&q('.settings-save-bar').hidden")
        test('Saved spacing remains visible and can return to the default', r"""
            check(q('[data-global=edgeSpacing]').value==='48','saved pixel spacing displayed');
            const save=bridge.calls.findLast(call=>call.command==='save_global_settings');
            check(save.args.input.edgeSpacing===48&&save.args.input.fps===60,'only the overlay setting changes');
            const slider=q('[data-global=edgeSpacing]');slider.value='12';slider.dispatchEvent(new Event('input',{bubbles:true}));
            click('[data-action=save-global]');
        """)
        wait_for("values.edgeSpacing===12&&q('.settings-save-bar').hidden")
        test('FPS only is selected from Layout and preserves an unsaved Custom draft', r"""
            click('[data-global-tab=metrics]');click('[data-preset=Custom]');
            const before=qa('[data-metric]:checked').map(input=>input.dataset.metric).join('|');
            click('[data-global-tab=overlay]');
            const telemetry=q('button[data-layout=Telemetry]');
            telemetry.focus();telemetry.dispatchEvent(new KeyboardEvent('keydown',{key:'End',bubbles:true}));
            check(document.activeElement===q('button[data-layout="FPS only"]'),'keyboard reaches FPS only');
            check(document.activeElement.getAttribute('aria-pressed')==='true','FPS only selected');
            check(q('.hud-fps-only')&&!q('.hud-telemetry-row'),'panel-free preview');
            check(qa('button[data-layout]').every(button=>!button.disabled),'panel layouts remain available');
            check(q('[data-global=branding]').disabled,'branding cannot affect FPS only');
            click('[data-global-tab=metrics]');
            check(qa('button[data-preset]').map(button=>button.dataset.preset).join(',')==='Compact,Detailed,Custom','only panel presets');
            check(qa('button[data-preset]').every(button=>button.disabled),'panel presets unavailable');
            check(qa('[data-metric]:checked').length===1&&q('[data-metric=FPS]').checked,'one shown metric');
            check(qa('[data-metric]').every(input=>input.disabled),'metric toggles unavailable');
            click('[data-global-tab=overlay]');click('button[data-layout=Ribbon]');
            check(!q('[data-global=branding]').disabled,'panel restores branding control');
            click('[data-global-tab=metrics]');
            check(q('button[data-preset=Custom]').getAttribute('aria-pressed')==='true','Custom preset restored');
            check(qa('[data-metric]:checked').map(input=>input.dataset.metric).join('|')===before,'same Custom selections');
            click('[data-action=discard-global]');click('[data-global-tab=overlay]');
            check(q('button[data-layout=Telemetry]').getAttribute('aria-pressed')==='true','discard restores saved layout');
            check(q('.settings-save-bar').hidden,'discard is clean');
        """)
        test('FPS only can save without discarding a valid saved selection', r"""
            window.savedPanelMetrics=values.metrics.join('|');
            click('[data-global-tab=metrics]');click('[data-preset=Custom]');
            for(const input of qa('[data-metric]:checked'))input.click();
            check(q('[data-action=save-global]').disabled,'empty Custom cannot save');
            click('[data-global-tab=overlay]');click('button[data-layout="FPS only"]');
            check(!q('[data-action=save-global]').disabled,'FPS only can save');
            click('[data-action=save-global]');
        """)
        wait_for("values.preset==='FPS only'&&q('.settings-save-bar').hidden&&!document.body.classList.contains('native-busy')")
        test('FPS-only save uses the existing native preset and panel layout', r"""
            const input=bridge.calls.findLast(call=>call.command==='save_global_settings').args.input;
            check(input.preset==='FPS only'&&input.layout==='Telemetry','unchanged native profile fields');
            check(input.metrics.join('|')===savedPanelMetrics,'last valid saved metric selection');
            check(!('panelPreset' in input)&&!('draftPanelPreset' in input),'no new native fields');
            check(q('button[data-layout="FPS only"]').getAttribute('aria-pressed')==='true','saved FPS only selected');
            click('button[data-layout=Telemetry]');click('[data-global-tab=metrics]');
            check(q('button[data-preset=Custom]').getAttribute('aria-pressed')==='true','remember Custom across save');
            check(qa('[data-metric]:checked').map(input=>input.dataset.metric).join('|')===savedPanelMetrics,'valid retained selections restored');
            click('[data-action=discard-global]');click('[data-global-tab=overlay]');
            check(q('button[data-layout="FPS only"]').getAttribute('aria-pressed')==='true','discard returns to saved FPS only');
            check(q('.settings-save-bar').hidden,'saved FPS only is clean');
        """)
        js("qa('#toast .toast-dismiss').forEach(button=>button.click())");pump(450)
        snap('overlay-fps-only-layout')
        window.resize(640,720);pump()
        test('FPS-only layout and preview fit the narrow settings page', r"""
            const group=q('.layout-switcher').getBoundingClientRect();
            check(group.right<=innerWidth&&document.documentElement.scrollWidth<=innerWidth+1,'layout fits');
            check(q('.hud-fps-only').getBoundingClientRect().width>0,'preview visible');
        """)
        js("q('.layout-switcher').scrollIntoView({block:'center'})");pump()
        snap('overlay-fps-only-layout-narrow')
        view.load_uri(f'http://127.0.0.1:{server.server_port}/?overlay=fps-only#global')
        wait_for("""location.search==='?overlay=fps-only'&&window.bridge&&
            values.metrics.join('|')==='GPU temperature'&&
            q('button[data-layout="FPS only"]')?.getAttribute('aria-pressed')==='true'""")
        test('Opening an existing FPS-only profile uses Compact when returning to a panel', r"""
            check(q('.settings-save-bar').hidden,'saved FPS only opens cleanly');
            check(q('.hud-fps-only'),'existing profile still shows FPS');
            click('button[data-layout=Ribbon]');
            check(q('#hud').dataset.preset==='Compact'&&qa('.hud-ribbon-metric').length===6,'fresh session uses Compact');
            click('button[data-layout="FPS only"]');
            check(q('.settings-save-bar').hidden,'switching back restores the saved profile');
        """)
        (ARTIFACTS/'workspace-checks.json').write_text(json.dumps(checks,indent=2)+'\n')
        print(f'PASS: {len(checks)} workspace checks. Screenshots: {ARTIFACTS}')
    finally:
        harness.close()
