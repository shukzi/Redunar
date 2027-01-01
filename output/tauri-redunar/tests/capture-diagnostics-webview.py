"""Check Settings and live capture feedback with isolated native responses."""

import json

from webview_fixture import WebviewFixture


with WebviewFixture(__file__) as harness:
    js = harness.js
    test = harness.test
    wait_for = harness.wait_for

    extra = r"""
    bridge.startupUpdateAvailable=false;
    bridge.automaticUpdates=false;
    bridge.capturePhase='Armed';
    bridge.clockOffset=0;
    const now=Date.now;
    Date.now=()=>now()+bridge.clockOffset;
    window.readCount=command=>bridge.calls.filter(call=>call.command===command).length;

    bridge.setHandler('app_preferences',async()=>({
     close_to_tray:false,automatic_updates:false,diagnostic_log:false,
     diagnostic_log_status:'off',diagnostic_log_path:'/fixture/diagnostics.log',
    }));
    bridge.setHandler('session_status',async()=>{
     if(bridge.failSession)throw Error('Fixture session unavailable');
     if(bridge.idle)return {phase:'Idle',can_end:false,launch_locked:false,history_revision:1};
     return {phase:bridge.cleanup?'CleanupPending':'Running',game:'Fixture game',can_end:true,
      launch_locked:true,elapsed_seconds:1938,captures_saved:3,profile_label:'Session profile',
      feature_summary:'Metrics enabled · replay enabled',history_revision:1,message:bridge.captureMessage||null,
      measurements:{revision:bridge.revision,phase:bridge.capturePhase,received_frame_count:384,
       dropped_frame_count:3,average_fps:null,frame_time_ms:null,frame_intervals_ns:[]}};
    });
    bridge.setHandler('replay_display_capability',async()=>{
     if(bridge.failDisplay)throw Error('Fixture display unavailable');
     return {connected_outputs:1,status:'1 display output discovered'};
    });
    """
    webkit = harness.WebKit2
    harness.manager.add_script(webkit.UserScript.new(
        extra, webkit.UserContentInjectedFrames.TOP_FRAME,
        webkit.UserScriptInjectionTime.START, None, None,
    ))
    harness.view.load_uri(f'http://127.0.0.1:{harness.server.server_port}/#overview')
    wait_for("typeof q==='function'&&q('#session-name')?.textContent==='Fixture game'")
    test('Armed capture leaves Overview clear of routine counters', """
      check(q('#session-note').textContent==='','no routine note');
      check(getComputedStyle(q('.session-feedback')).display==='none','feedback space collapses');
      check(q('.session-footer').textContent.includes('Session settings')&&
       q('.session-footer').textContent.includes('3 clips saved'),'session footer remains visible');
    """)

    harness.route('settings')
    wait_for("q('[data-preference=diagnostic-log]')&&!q('[data-preference=diagnostic-log]').disabled")
    test('Settings has two cards and no Diagnostics foldout or Refresh control', """
      check(qa('.settings-page > .panel').length===2,'Software updates and Preferences cards');
      check(!q('.settings-diagnostics, [data-diagnostics-panel], [data-action=reload-diagnostics]'),
       'Diagnostics controls absent');
      check(q('#diagnostic-log-status').hidden,'off logging status is hidden');
      click('[data-action=open-diagnostic-log-folder]');
      check(readCount('open_diagnostic_log_folder')===1,'log folder uses the native command');
    """)
    harness.snap('settings-wide')
    harness.window.resize(950, 740)
    harness.pump(300)
    test('Remaining Settings cards fit at compact width', """
      const [updates,preferences]=qa('.settings-page > .panel').map(card=>card.getBoundingClientRect());
      check(preferences.top>=updates.bottom,'Settings cards stack at compact width');
      check(document.documentElement.scrollWidth<=innerWidth+1,'no page overflow');
      check(q('[data-action=open-diagnostic-log-folder]').getBoundingClientRect().right<=preferences.right,
       'log folder control fits');
    """)
    harness.snap('settings-compact')

    js("window.startingSessionReads=readCount('session_status');window.startingDisplayReads=readCount('replay_display_capability')")
    wait_for("readCount('session_status')>startingSessionReads")
    test('Fast session polling keeps display discovery on its own cadence', """
      check(startingDisplayReads>=1,'display discovery ran at startup');
      check(readCount('replay_display_capability')===startingDisplayReads,'fast poll skipped display discovery');
      bridge.clockOffset=12000;
      bridge.failDisplay=true;
    """)
    wait_for("readCount('replay_display_capability')>startingDisplayReads")
    test('Poll after the slow interval does not request Diagnostics', """
      check(readCount('diagnostics_snapshot')===0,'no Diagnostics snapshot request');
      check(bridge.unexpectedCommands.length===0,'all native commands are handled');
    """)

    harness.route('overview')
    js("bridge.capturePhase='Capturing';window.beforeCapturePoll=readCount('session_status')")
    wait_for("readCount('session_status')>beforeCapturePoll")
    test('Active capture leaves Overview clear of routine counters', """
      check(q('#session-note').textContent==='','no routine capture note');
    """)
    js("bridge.capturePhase='Failed';bridge.captureMessage='Capture failed after 384 frames received: EPIPE';")
    wait_for("q('#session-note').textContent===bridge.captureMessage")
    test('Capture failures remain visible and accessible after display discovery fails', """
      check(getComputedStyle(q('.session-feedback')).display!=='none','capture failure is visible');
      check(q('#session-note').getAttribute('role')==='status','failure is announced');
      check(q('#session-note').textContent.includes('EPIPE'),'capture error detail remains visible');
      bridge.cleanup=true;
      bridge.captureMessage='Session ended with pending work: fixture EIO. Use End session to retry.';
    """)
    wait_for("q('#session-note').textContent===bridge.captureMessage")
    test('Cleanup warnings still offer End session', """
      check(q('#session-note').textContent.includes('Use End session to retry'),'guidance is visible');
      check(!q('[data-action=end-session]').hidden&&!q('[data-action=end-session]').disabled,
       'End session is available');
    """)
    harness.snap('overview-cleanup-warning')

    js("bridge.failSession=true;")
    wait_for("q('#session-phase').textContent==='Session status unavailable'")
    # Check the cleared text immediately, then allow WebKit to recalculate
    # the parent :has(>p:empty) rule before inspecting layout.
    js("check(q('#session-name').textContent==='','unavailable status clears the game name')")
    js("check(q('#session-note').textContent==='','stale warning text')")
    wait_for("getComputedStyle(q('.session-feedback')).display==='none'", 500)
    test('A rejected session read clears stale feedback', """
      check(q('#session-note').textContent===''&&getComputedStyle(q('.session-feedback')).display==='none',
       'no stale warning');
      window.beforeRecovery=readCount('replay_display_capability');
      bridge.failSession=false;
      bridge.idle=true;
      bridge.failDisplay=false;
      bridge.clockOffset=24000;
    """)
    wait_for("readCount('replay_display_capability')>beforeRecovery&&q('#session-phase').textContent==='No session running'")
    test('Runtime polling recovers with a clean idle Overview', """
      check(q('#session-phase').textContent==='No session running','session read recovered');
      check(q('#session-name').textContent==='No active game'&&q('#session-note').textContent==='',
       'idle session remains clean');
      check(!bridge.calls.some(call=>['launch_game','end_session','diagnostics_snapshot'].includes(call.command)),
       'no game actions or Diagnostics snapshot requests');
      check(bridge.errors.length===0,bridge.errors.join('; '));
    """)
    (harness.artifacts/'checks.json').write_text(json.dumps(harness.checks, indent=2)+'\n')
    print(f'PASS: {len(harness.checks)} Settings and capture feedback UI checks.', flush=True)
