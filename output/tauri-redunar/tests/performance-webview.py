"""Refresh regressions in production WebKit, with private command responses."""
from webview_fixture import WebviewFixture, NATIVE
import json

with WebviewFixture(__file__) as harness:
    ARTIFACTS = harness.artifacts
    WebKit2 = harness.WebKit2
    checks = harness.checks
    js = harness.js
    manager = harness.manager
    pump = harness.pump
    route = harness.route
    server = harness.server
    snap = harness.snap
    test = harness.test
    view = harness.view
    wait_for = harness.wait_for
    window = harness.window

    extra = r"""
    bridge.idle=true;
    bridge.microphone='default';
    bridge.holdInputs=true;
    const originalInvoke=window.__TAURI_INTERNALS__.invoke;
    window.__TAURI_INTERNALS__.invoke=async(command,args={})=>{
     if(command==='check_for_updates'){
      await new Promise(resolve=>bridge.releaseUpdate=resolve);
     }
     if(command==='microphone_inputs'&&bridge.holdInputs){
      bridge.inputRequests=(bridge.inputRequests||0)+1;
      await new Promise(resolve=>bridge.releaseInputs=resolve);
     }
     return originalInvoke(command,args);
    };
    """
    manager.add_script(WebKit2.UserScript.new(extra,WebKit2.UserContentInjectedFrames.TOP_FRAME,WebKit2.UserScriptInjectionTime.START,None,None))
    try:
        view.load_uri(f'http://127.0.0.1:{server.server_port}/#overview')
        wait_for("typeof q==='function'&&q('#session-name')?.textContent==='No active game'&&bridge.releaseUpdate")
        test('Native sidebar clears the titlebar without a clipped page layer', "const header=q('.window-titlebar').getBoundingClientRect(),sidebar=q('.sidebar').getBoundingClientRect(),logo=q('.brand-wordmark').getBoundingClientRect(),shell=getComputedStyle(q('.app-shell'));check(Math.abs(sidebar.top-header.bottom)<1,'sidebar starts below titlebar');check(logo.top-header.bottom>=24,'wordmark has headroom');check(sidebar.bottom<=innerHeight,'sidebar stays inside window');check(shell.overflowX==='visible'&&shell.overflowY==='visible'&&shell.zIndex==='auto','no redundant page clipping or stacking layer');")
        test('Startup does not enumerate microphone devices', "check(!bridge.inputRequests,'no input discovery');check(q('.recent-capture-grid a'),'clips loaded');")
        js("window.summaryNode=q('#session-capture-summary').firstElementChild;window.summaryMutations=0;window.summaryObserver=new MutationObserver(records=>summaryMutations+=records.length);summaryObserver.observe(q('#session-capture-summary'),{childList:true,subtree:true});window.initialPolls=bridge.calls.filter(c=>c.command==='daemon_status').length;window.idleWrites=0;window.idleWriteObserver=new MutationObserver(records=>idleWrites+=records.length);idleWriteObserver.observe(q('[data-action=save-replay]'),{attributes:true,attributeFilter:['aria-busy']});")
        pump(2300)
        test('Unchanged status retains its DOM across real polling', "check(bridge.calls.filter(c=>c.command==='daemon_status').length>initialPolls,'polling ran');check(q('#session-capture-summary').firstElementChild===summaryNode,'same status node');check(summaryMutations===0,'zero status mutations, got '+summaryMutations);check(idleWrites===0,'unchanged save button state');idleWriteObserver.disconnect();bridge.replayFailure=true;")
        wait_for("q('#session-capture-summary').textContent.includes('encoder failed')")
        test('Changed status still updates and exposes failure honestly', "check(q('#session-capture-summary').firstElementChild!==summaryNode,'new failure');check(q('.capture-summary').getAttribute('role')==='alert','failure alert');summaryObserver.disconnect();bridge.replayFailure=false;")
        route('replay')
        js("window.playerNode=q('#clip-video');window.railNode=q('.clip-list');window.playbackCalls=bridge.calls.filter(c=>c.command==='clip_playback_path').length;q('#clip-search').focus();q('#clip-search').value='long';q('#clip-search').dispatchEvent(new Event('input',{bubbles:true}));bridge.releaseUpdate();")
        wait_for("q('.sidebar-update-badge')")
        test('Startup update completion preserves Replay, filter and focus', "check(q('#clip-video')===playerNode,'player retained');check(q('.clip-list')===railNode,'rail retained');check(q('#clip-search').value==='long'&&document.activeElement===q('#clip-search'),'filter and focus retained');check(bridge.calls.filter(c=>c.command==='clip_playback_path').length===playbackCalls,'no repeated preparation');")
        js("qa('#toast .toast-dismiss').forEach(button=>button.click())")
        window.resize(1280,720);route('global')
        pump(700)
        js("window.idlePlateMutations=0;window.idlePlateObserver=new MutationObserver(records=>idlePlateMutations+=records.length);qa('.selection-indicator').forEach(plate=>idlePlateObserver.observe(plate,{attributes:true}));document.dispatchEvent(new Event('choice-switcher-sync'));")
        pump(150)
        test('Unchanged selection refresh does not repaint mounted plates', "idlePlateObserver.disconnect();check(idlePlateMutations===0,'redundant plate writes: '+idlePlateMutations);window.scrollControl=q('[data-global=scale]');window.scrollPlate=q('.global-tabs>.selection-indicator');q('.window-content').scrollTop=100;")
        pump(100)
        test('Native page scrolling retains settings and selection nodes', "check(q('[data-global=scale]')===scrollControl&&q('.global-tabs>.selection-indicator')===scrollPlate,'mounted controls retained');check(q('.window-content').scrollTop>0,'page scrolled');q('.window-content').scrollTop=0;")
        js("q('[data-global=scale]').value='105';q('[data-global=scale]').dispatchEvent(new Event('input',{bubbles:true}));click('[data-global-tab=replay]');")
        wait_for("bridge.releaseInputs")
        test('Microphone discovery is lazy and visibly pending', "check(bridge.inputRequests===1,'one request');check(q('.microphone-device-status').textContent.includes('Loading'),'pending feedback');check(q('[data-microphone-source]').disabled,'input disabled');window.settingsNode=q('[data-global=quality]');window.inputNode=q('[data-microphone-source]');q('[data-global=quality]').value='High';q('[data-global=quality]').dispatchEvent(new Event('change',{bubbles:true}));")
        js("q('.microphone-device').scrollIntoView({block:'center'})")
        snap('performance-microphone-loading')
        route('overview');route('global')
        test('Navigation shares the outstanding discovery', "check(bridge.inputRequests===1,'request coalesced');window.settingsNode=q('[data-global=quality]');window.inputNode=q('[data-microphone-source]');bridge.holdInputs=false;bridge.releaseInputs();")
        wait_for("q('[data-microphone-source]')?.querySelector('option[value=usb-mic]')")
        test('Discovery completion preserves settings and retained controls', "check(q('[data-global=quality]')===settingsNode&&settingsNode.value==='High','quality node and draft');check(q('[data-microphone-source]')===inputNode,'input node retained');check(!q('.settings-save-bar').hidden,'draft still unsaved');")
        js("click('[data-global-tab=overlay]')")
        test('Discovery completion preserves the appearance draft', "check(q('[data-global=scale]').value==='105','appearance retained');click('[data-global-tab=replay]');bridge.failInputs=true;click('[data-action=reload-microphone-devices]');")
        wait_for("q('.microphone-device-status')?.textContent.includes('Fixture audio server unavailable')")
        wait_for("!q('[data-action=reload-microphone-devices]').disabled")
        snap('performance-microphone-error')
        test('Failed discovery offers retry without replacing unrelated controls', "window.settingsNode=q('[data-global=quality]');check(settingsNode.value==='High','failed read retained draft');check(!q('[data-action=reload-microphone-devices]').disabled,'retry enabled');bridge.failInputs=false;click('[data-action=reload-microphone-devices]');")
        wait_for("!q('.microphone-device-status')")
        test('Retry clears failure and does not save the pending draft', "check(q('[data-global=quality]')===settingsNode,'unrelated settings retained');check(!bridge.calls.some(c=>c.command==='save_global_settings'),'no implicit save');check(bridge.errors.length===0,bridge.errors.join('; '));")
        js("window.retainedSettings=q('[data-global=quality]');window.settingsBody=q('#workspace').firstElementChild;retainedSettings.nextElementSibling.focus();window.retainedFocus=document.activeElement;bridge.clips.unshift({file_name:'settings-arrival.mkv',bytes:123456,modified_unix_ns:'1792250000000000000'});bridge.replayRuntime={phase:'Buffering',can_save:true,buffered_seconds:30,completed_save_revision:2};")
        wait_for("q('.nav-count').textContent==='4'")
        test('Clip arrival outside Replay updates only its count and retains the draft', "check(q('[data-global=quality]')===retainedSettings&&retainedSettings.value==='High','settings node and draft retained');check(q('#workspace').firstElementChild===settingsBody,'workspace retained');check(document.activeElement===retainedFocus,'focus retained');check(!q('.settings-save-bar').hidden,'unsaved bar retained');check(!bridge.calls.some(c=>c.command==='save_global_settings'),'no implicit save');")
        snap('performance-microphone-ready')
        window.resize(640,720);pump()
        js("q('.microphone-device').scrollIntoView({block:'center'})")
        snap('performance-microphone-narrow')
        (ARTIFACTS/'performance-checks.json').write_text(json.dumps(checks,indent=2)+'\n')
        print(f'PASS: {len(checks)} performance checks. Screenshots: {ARTIFACTS}')
    finally:
        harness.close()
