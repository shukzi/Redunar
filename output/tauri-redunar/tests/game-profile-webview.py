"""Per-game inheritance and production editor checks with isolated native fixtures."""
from webview_fixture import WebviewFixture

with WebviewFixture(__file__) as h:
    h.view.load_uri(f'http://127.0.0.1:{h.server.server_port}/?catalog=populated#library')
    h.pump(1500)
    h.wait_for("q('#game-profile-editor')&&q('#choose-game')")
    h.test('Switch game opens next to the outer tabs', "window.libraryEditor=q('#game-profile-editor');const tabs=q('.library-navigation>.tabbar').getBoundingClientRect(),button=q('#choose-game').getBoundingClientRect();check(button.left>tabs.right&&Math.abs(button.top-tabs.top)<2,'aligned beside outer tabs');check(q('#game-picker').hidden,'starts closed');click('#choose-game');check(document.activeElement===q('#game-search'),'search focused');")
    h.test('Short game lists use the full search width', """
        const search=q('#game-picker .search').getBoundingClientRect(),list=q('#library-list');
        check(list.scrollHeight<=list.clientHeight,'all games fit');
        for(const row of list.querySelectorAll('.library-game')){
            const box=row.getBoundingClientRect();
            check(Math.abs(box.left-search.left)<1&&Math.abs(box.right-search.right)<1,'aligned edges');
        }
    """)
    h.test('Search, arrows and Escape preserve the editor', "const input=q('#game-search');const filter=value=>{input.value=value;input.dispatchEvent(new Event('input',{bubbles:true}));};filter('no such fixture');check(!q('[data-pick-game]')&&q('#library-list [role=status]'),'empty results');filter('');input.click();input.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowDown',bubbles:true}));check(document.activeElement===q('[data-pick-game]'),'first game focused');document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));check(q('#game-picker').hidden&&document.activeElement===q('#choose-game'),'closed and restored focus');check(q('#game-profile-editor')===libraryEditor,'same settings');")
    h.test('Inherited settings are directly editable across all three tabs', """
        check(!q('.profile-inheritance')&&!q('[data-game-field=scale]').disabled,'inherited scale editable');
        check(!q('#scale-value').disabled&&!q('[data-game-field=overlay]').disabled,'exact input and toggle editable');
        check(qa('[data-game-palette],[data-game-layout]').every(button=>!button.disabled),'appearance editable');
        check(getComputedStyle(q('.profile-tabs')).borderRadius==='0px','inner tabs have no pill');
        click('[data-overlay-editor-tab=metrics]');
        check(!q('[data-game-preset=Custom]').disabled&&q('[data-game-metric]').disabled,'Compact allows preset changes only');
        click('[data-overlay-editor-tab=appearance]');
        click('[data-game-settings-tab=replay]');
        check(!q('[data-game-field=quality]').disabled&&!q('[data-game-preference=microphone]').disabled,'recording editable');
        click('[data-game-settings-tab=shortcuts]');
        check(qa('[data-game-shortcut]').every(input=>!input.disabled)&&!q('[data-game-action=clear-shortcuts]').disabled,'bindings editable');
        check(q('.game-save-bar').hidden,'browsing creates no draft');
        click('[data-game-settings-tab=overlay]');
    """)
    for width in [1246,840,700,640]:
        h.window.resize(width,1000);h.pump(200)
        h.test(f'Profile tabs fit at {width}px', """
            const rect=s=>q(s).getBoundingClientRect(),tabs=rect('.profile-tabs');
            check(tabs.top-rect('.library-navigation').bottom>=23,'upper clearance');
            check(rect('.profile-shared-controls').top-tabs.bottom>=23,'lower clearance');
            check(q('.profile-tabs').scrollWidth<=q('.profile-tabs').clientWidth+1,'all tabs fit');
        """)
    h.window.resize(1440,1000);h.pump(250)
    h.test('Discard restores the inherited value and keeps it editable', """
        const before=q('[data-game-field=overlay]').checked;
        click('[data-game-field=overlay]');
        check(!q('.game-save-bar').hidden,'first click creates a draft');
        click('[data-action=discard-game]');
        const toggle=q('[data-game-field=overlay]');
        check(!toggle.disabled&&toggle.checked===before&&q('.game-save-bar').hidden,'editable inherited value restored');
        check(!bridge.calls.some(c=>c.command==='save_game_profile'),'no writes');
    """)
    h.test('Manually reverted toggles and unchanged choices leave no pending save', "for(const key of ['overlay','captureMetrics']){click('[data-game-field='+key+']');check(!q('.game-save-bar').hidden,'toggle creates draft');click('[data-game-field='+key+']');check(q('.game-save-bar').hidden,'toggle revert hides Save');check(!q('.profile-dirty-dot'),'tab marker cleared');}click('[data-game-palette=Redunar]');click('[data-game-layout=Telemetry]');check(q('.game-save-bar').hidden,'selected choices do not create overrides');")
    h.test('FPS only can return to both panel layouts', """
        const choose=name=>click('[data-game-layout="'+name+'"]');
        for(const layout of ['Ribbon','Telemetry']){
            choose('FPS only');
            check(q('#hud').dataset.preset==='FPS only','FPS preview');
            choose(layout);
            const selected=qa('.layout-switcher button[aria-pressed=true]');
            check(selected.length===1&&selected[0].dataset.gameLayout===layout,'one selected layout');
            check(q('#hud').dataset.layout===layout&&q('#hud').dataset.preset==='Compact','panel preview');
            check(!q('[data-game-field=branding]').disabled,'panel controls restored');
        }
        check(q('.game-save-bar').hidden,'return to inherited layout clears Save');
    """)
    h.test('Panel shortcuts retain keyboard focus across choices', """
        const telemetry=q('[data-game-layout=Telemetry]');telemetry.focus();
        telemetry.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}));
        check(document.activeElement.dataset.gameLayout==='FPS only','focus follows selection');
        document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowLeft',bubbles:true}));
        check(document.activeElement.dataset.gameLayout==='Telemetry','second key returns to panel');
        check(q('.game-save-bar').hidden,'keyboard revert restores inheritance');
    """)
    h.test('Reverting an information preset restores its inherited metrics', """
        click('[data-overlay-editor-tab=metrics]');
        click('[data-game-preset=Custom]');
        check(qa('[data-game-metric]:checked').length>1,'Custom starts with Compact metrics');
        click('[data-game-preset=Compact]');
        check(q('.game-save-bar').hidden,'automatic seed and preset revert together');
        click('[data-overlay-editor-tab=appearance]');
    """)
    h.js("const range=q('[data-game-field=scale]');range.value=125;range.dispatchEvent(new Event('input',{bubbles:true}));range.value=100;range.dispatchEvent(new Event('input',{bubbles:true}));")
    h.test('Manually reverted inherited slider restores live inheritance', "check(q('.game-save-bar').hidden,'slider revert hides Save');check(!q('.profile-dirty-dot'),'tab marker cleared');")
    h.js("const range=q('[data-game-field=scale]');range.value=125;range.dispatchEvent(new Event('input',{bubbles:true}));range.dispatchEvent(new Event('change',{bubbles:true}));")
    h.pump()
    h.test('One appearance override leaves other fields inherited', "check(!q('[data-action=save-game]').disabled,'save available');check(!q('.game-setting-source'),'no extra row labels');check(q('#hud').style.getPropertyValue('--hud-scale')==='1.25','live preview');check(!q('#navigation a[href=\"#global\"]').getAttribute('aria-label').includes('unsaved'),'Global draft unaffected');")
    h.js("click('[data-action=save-game]')");h.pump(350)
    h.test('Native profile save keeps only explicit overrides', "check(!q('#scale-value').disabled,'exact scale input remains editable after save');const request=bridge.calls.filter(c=>c.command==='save_game_profile').at(-1);check(request.args.values.scale===125,'scale saved');check(request.args.values.opacity===null,'opacity inherited');check(!('format' in request.args.values),'format remains global');")
    h.js("const range=q('[data-game-field=scale]');range.value=150;range.dispatchEvent(new Event('input',{bubbles:true}));range.value=125;range.dispatchEvent(new Event('input',{bubbles:true}));")
    h.test('Reverting a saved custom value keeps its override and clears Save', "check(q('.game-save-bar').hidden,'saved value restored');check(q('[data-game-field=scale]').value==='125','saved override retained');")
    h.js("click('[data-library-tab=match]')");h.pump()
    h.test('Detection details remain without the removed introduction', "check(!q('.game-detail').textContent.includes('How Redunar finds this game'),'introduction removed');check(!q('.profile-tabs'),'no profile sub-tabs');check(q('.detail-body .field'),'matching details retained');")
    h.js("click('[data-library-tab=profile]');click('[data-game-settings-tab=replay]')");h.pump()
    h.test('Per-game replay omits app-wide preferences', "check(q('[data-game-field=quality]'),'quality exists');check(!q('[data-game-field=format]'),'format global');check(!q('.microphone-device'),'device global');check(!q('.replay-pref-actions'),'folder global');check(!q('[data-game-preference=outside]'),'menu behavior global');")
    h.js("click('[data-game-preference=microphone]');");h.pump()
    h.js("const level=q('#microphone-gain');level.value=6;level.dispatchEvent(new Event('input',{bubbles:true}));level.dispatchEvent(new Event('change',{bubbles:true}));")
    h.pump(350)
    h.test('Microphone level edits remain an unsaved game draft', "check(!bridge.calls.some(c=>c.command==='set_microphone_gain'),'no Global gain write');check(q('#microphone-gain').value==='6','draft level retained');check(!q('[data-action=save-game]').disabled,'game draft exists');")
    h.js("click('[data-action=discard-game]');click('[data-game-settings-tab=shortcuts]')");h.pump()
    h.test('Menu binding stays Global while save actions can inherit', "check(!q('[data-game-shortcut=\"0\"]'),'menu not editable per game');check(q('[data-game-shortcut=\"1\"]'),'save shortcut exists');")
    h.test('Tab navigates until the user starts recording', """
        const input=q('[data-game-shortcut]');
        const press=key=>input.dispatchEvent(new KeyboardEvent('keydown',{key,bubbles:true,cancelable:true}));
        input.focus();
        const previous=input.value;
        check(press('Tab')&&input.value===previous,'focus alone permits Tab');
        check(!press('Enter')&&!press('Tab')&&input.value==='Tab','capture Tab');
        check(press('Tab')&&input.value==='Tab','navigation resumes');
        input.click();press('Escape');check(input.value==='Tab','cancel preserves binding');
        input.click();press('Delete');check(input.value==='','clear binding');
    """)
    h.js("const input=q('[data-game-shortcut=\"1\"]');input.click();input.dispatchEvent(new KeyboardEvent('keydown',{key:'J',ctrlKey:true,bubbles:true}));input.click();input.dispatchEvent(new KeyboardEvent('keydown',{key:'Delete',bubbles:true}));")
    h.test('Returning an inherited empty shortcut to empty clears Save', "check(q('.game-save-bar').hidden,'binding revert restores inheritance');")
    h.js("const input=q('[data-game-shortcut=\"1\"]');input.click();input.dispatchEvent(new KeyboardEvent('keydown',{key:'J',ctrlKey:true,shiftKey:true,bubbles:true}));")
    h.test('A save binding becomes an explicit game override', "check(q('[data-game-shortcut=\"1\"]').value==='Ctrl+Shift+J','binding captured');check(!q('.game-setting-source'),'shortcut row matches Global');")
    h.js("click('[data-action=save-game]')");h.pump(350)
    h.test('Untouched bindings remain live Global inheritance', "const value=bridge.calls.filter(c=>c.command==='save_game_profile').at(-1).args.values;check(value.save15==='Ctrl+Shift+J','custom binding saved');check(value.save30===null,'other action inherited');check(!('overlayShortcut' in value),'menu cannot be overridden');")
    h.js("click('[data-game-action=clear-shortcuts]')");h.pump()
    h.test('Clear all affects game save actions only', "check(qa('[data-game-shortcut]').every(input=>input.value===''),'save bindings cleared');check(!q('[data-action=save-game]').disabled,'clear remains a draft');")
    h.js("click('[data-action=discard-game]');click('[data-game-settings-tab=overlay]');click('[data-overlay-editor-tab=metrics]')");h.pump()
    h.test('Metric counts use enabled wording', "check(q('.overlay-metric-count').textContent.endsWith('enabled'),'enabled count');")
    for width in [1440,1100,700]:
        h.window.resize(width,1000);h.pump()
        h.test(f'Profile editor fits {width}px', "check(document.documentElement.scrollWidth<=innerWidth,'no page overflow');check(q('.game-detail').scrollTop===0,'card does not scroll internally');")
    h.window.resize(1440,1000);h.pump()
    h.js("click('[data-overlay-editor-tab=appearance]');const viewport=q('.window-content');viewport.scrollTop+=q('.library-navigation>.tabbar').getBoundingClientRect().top-105")
    h.pump();h.snap('profile-appearance')
    h.js("click('[data-overlay-editor-tab=metrics]');click('[data-game-preset=Custom]');click('[data-action=save-game]')");h.pump(350)
    h.js("window.savedMetricSelection=bridge.calls.filter(c=>c.command==='save_game_profile').at(-1).args.values.metrics;click('[data-game-preset=Compact]');click('[data-action=save-game]')");h.pump(350)
    h.test('A committed Custom metric selection survives a later preset change', "const payload=bridge.calls.filter(c=>c.command==='save_game_profile').at(-1).args.values;check(Array.isArray(savedMetricSelection)&&savedMetricSelection.length>0,'Custom selection saved');check(JSON.stringify(payload.metrics)===JSON.stringify(savedMetricSelection),'saved selection is not treated as an unsaved seed');")
    h.js("click('.game-more summary');click('[data-action=reset-game]');bridge.idle=false;window.dispatchEvent(new Event('focus'))")
    h.wait_for("q('[data-action=reset-game]').disabled")
    h.test('A session starting during confirmation protects saved shortcuts', "click('[data-action=confirm-profile-reset]');check(q('.game-save-bar').hidden,'locked reset did not change the draft');bridge.idle=true;window.dispatchEvent(new Event('focus'));")
    h.wait_for("!q('[data-action=reset-game]').disabled")
    h.test('Reset requires confirmation and leaves edits reversible', "click('.game-more summary');click('[data-action=reset-game]');click('#dialog [data-close]');check(q('.game-save-bar').hidden,'cancel stays clean');resetGame();check(!q('.game-save-bar').hidden,'reset staged');click('[data-game-settings-tab=shortcuts]');check(!q('[data-game-shortcut]').value,'shortcut inherited');click('[data-action=discard-game]');check(q('[data-game-shortcut]').value==='Ctrl+Shift+J','discard restores shortcuts');resetGame();click('[data-action=save-game]');")
    h.pump(350)
    h.test('Save clears overrides across tabs', "const values=bridge.calls.filter(c=>c.command==='save_game_profile').at(-1).args.values;check(values.scale===null&&values.save15===null&&values.metrics===null,'saved inheritance');check(q('.game-save-bar').hidden&&q('[data-action=reset-game]').disabled,'clean profile');check(!q('[data-game-shortcut]').disabled,'reset keeps shortcuts editable');")
    h.js("click('[data-game-settings-tab=overlay]');window.profileToggle=q('[data-game-field=overlay]');bridge.modules.in_game_overlay='UnavailableOnSystem { reason: simulated }';window.dispatchEvent(new Event('focus'))")
    h.wait_for("q('[data-game-availability=in_game_overlay]:not([hidden])')")
    h.test('Library shows only the affected setting warning', """
        check(!q('.readiness-strip,.game-cover .pill'),'no computer status or launcher badge in Library');
        check(q('.live-overlay-panel .feature-warning').offsetHeight>0,'overlay warning visible');
        check(q('.session-metrics-panel .feature-warning').hidden,'session metrics unaffected');
        check(q('[data-game-field=overlay]')===profileToggle&&q('.game-save-bar').hidden,'no remount or draft');
        bridge.modules.in_game_overlay='Enabled';bridge.modules.frame_metrics='PlannedUnavailable';bridge.modules.instant_replay='UnavailableOnSystem';
        window.dispatchEvent(new Event('focus'));
    """)
    h.wait_for("q('[data-game-availability=frame_metrics]:not([hidden])')")
    h.test('Warnings follow capability changes without replacing settings', """
        check(q('.live-overlay-panel .feature-warning').hidden&&q('.overlay-visibility-description').offsetHeight>0,'overlay description restored');
        check(q('.session-metrics-panel .feature-warning').offsetHeight>0,'metrics warning visible');
        click('[data-game-settings-tab=replay]');
        check(q('[data-game-availability=instant_replay]').offsetHeight>0,'replay warning visible');
        check(!q('[data-replay-mode]').offsetHeight,'automatic label hidden when unavailable');
        click('[data-game-settings-tab=shortcuts]');
        check(!q('.feature-warning'),'no capture warning on shortcuts');
    """)
    h.route('global')
    h.test('A pending helper does not announce activation', """
        click('[data-global-tab=shortcuts]');
        const shortcut=q('[data-shortcut]');
        shortcut.click();
        shortcut.dispatchEvent(new KeyboardEvent('keydown',{key:'F10',ctrlKey:true,bubbles:true}));
        bridge.startingShortcuts=true;click('[data-action=save-global]');
    """)
    h.wait_for("q('#toast').textContent.includes('Starting the shortcut helper')")
    h.test('Global tabs omit the availability strip and keep direct editing', """
        for(const tab of ['overlay','replay','shortcuts']){
            click('[data-global-tab='+tab+']');
            check(!q('.readiness-strip,[data-readiness-status]'),'no summary');
        }
        click('[data-global-tab=overlay]');
        check(!q('[data-global=overlay]').disabled,'Global remains editable');
    """)
    h.route('library')
    h.js("""
        click('[data-action=add-game]');
        q('#add-game-form [name=name]').value='Test game with a long local catalog title';
        q('#add-game-form [name=exe]').value='/opt/another-game';
        click('#add-game-form [type=submit]');
    """)
    h.wait_for("!q('#dialog').open")
    h.test('Duplicate titles select the newly added ID', """
        click('.game-more summary');click('[data-action=edit-launch]');
        check(q('#edit-launch-form [name=executable]').value==='/opt/another-game','new game selected');
        click('#dialog [data-close]');
    """)
    h.test('No fixture command or script failures', "check(!bridge.errors.length,JSON.stringify(bridge.errors));check(!bridge.unexpectedCommands.length,JSON.stringify(bridge.unexpectedCommands));")
