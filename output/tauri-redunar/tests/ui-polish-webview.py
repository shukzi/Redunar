"""Production UI polish with private commands, catalog, media and X input.

Run after the production frontend has been built:
  xvfb-run -a -s '-screen 0 1920x1200x24' env REDUNAR_PRIVATE_DESKTOP_FIXTURE=1 python3 \
      output/tauri-redunar/tests/ui-polish-webview.py
This never launches the native app, games, or installed helpers.
"""
import ctypes
import os
from pathlib import Path
import subprocess
import tempfile

if os.environ.get('REDUNAR_PRIVATE_DESKTOP_FIXTURE') != '1':
    raise SystemExit('Use xvfb-run with REDUNAR_PRIVATE_DESKTOP_FIXTURE=1 (private X input)')
if not (Path(__file__).resolve().parents[1] / 'ui/dist/index.html').is_file():
    raise SystemExit('Build the production frontend before running this fixture')
os.environ.setdefault('GDK_BACKEND', 'x11')
# Host desktop scaling must not change trusted X-input coordinates in Xvfb.
os.environ['GDK_SCALE'] = '1'
os.environ['GDK_DPI_SCALE'] = '1'

from webview_fixture import WebviewFixture, NATIVE
import json

with WebviewFixture(__file__) as harness:
    ARTIFACTS = harness.artifacts
    WebKit2 = harness.WebKit2
    checks = harness.checks
    gi = harness.gi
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

    gi.require_version('GdkX11', '3.0')
    from gi.repository import GdkX11


    extra = r"""
    bridge.automaticUpdates=false;bridge.startupUpdateAvailable=false;
    bridge.idle=true;bridge.replayInactive=true;
    // Mutate the harness catalog in place so its save/reload closures see all rows.
    games.splice(2,0,...Array.from({length:28},(_,i)=>({
     id:String(i+3),name:`Polish fixture ${String(i+3).padStart(2,'0')} with a long local title`,
     executable:`/fixture/ui-polish/game-${i+3}`,arguments:[],steam_app_id:null,
     revision:'1',launch_revision:`polish-${i+3}`,overrides:{}
    })));
    bridge.catalog=games;
    bridge.installation=Object.fromEntries(games.map(game=>[game.id,'installed']));
    bridge.clips=Array.from({length:3},(_,i)=>({file_name:`polish-fixture-${i}.mp4`,
     bytes:8000000,modified_unix_ns:String(1000000000+i),duration_seconds:3}));
    const polishInvoke=window.__TAURI_INTERNALS__.invoke;
    window.__TAURI_INTERNALS__.invoke=async(command,args={})=>{
     if(command==='session_status'){
      try{const result=bridge.sessionStatus?structuredClone(bridge.sessionStatus):await polishInvoke(command,args);
       if(bridge.failSession)throw Error('Fixture session status unavailable');
       setTimeout(()=>bridge.acceptedSessionPhase=result.phase,0);return result;
      }catch(error){setTimeout(()=>bridge.acceptedSessionPhase='Unavailable',0);throw error;}
     }
     if(command==='save_shortcuts'&&bridge.failShortcuts){
      bridge.calls.push({command,args:structuredClone(args)});
      throw Error('Fixture shortcut write rejected');
     }
     if(command==='save_game_profile'&&bridge.failGameProfile){
      bridge.calls.push({command,args:structuredClone(args)});
      throw Error('Fixture profile write rejected');
     }
     if(command==='clip_playback_path'){
      bridge.calls.push({command,args:structuredClone(args)});
      if(bridge.failPlayback)throw Error('Fixture playback preparation rejected');
      return '/__ui-polish-media.mp4?clip='+encodeURIComponent(args.fileName);
     }
     if(command==='clip_metadata')return {duration_seconds:3,width:320,height:180,fps:10};
     if(command==='clip_export_status')return {active:false,progress:0};
     // Export submission is deliberately unavailable; opening/cancelling the form
     // must never escape into a permissive fake-success response.
     if(command==='export_replay_clip'){
      bridge.calls.push({command,args:structuredClone(args)});
      throw Error('Fixture export submission rejected');
     }
     return polishInvoke(command,args);
    };
    window.polish={
     inputEvents:[],
     writes:()=>bridge.calls.filter(c=>['save_global_settings','save_shortcuts','save_game_profile'].includes(c.command)),
     set:(selector,value,type='input')=>{const input=q(selector);check(input,'missing '+selector);
      input.value=value;input.dispatchEvent(new Event(type,{bubbles:true}));},
     visible:element=>!!element&&!element.hidden&&getComputedStyle(element).visibility!=='hidden'
      &&getComputedStyle(element).display!=='none'&&element.getBoundingClientRect().width>0,
     near:(a,b,label)=>check(Math.abs(a-b)<=2,label+': '+a+' / '+b),
     counts:()=>{
      const groups=qa('.metric-group');check(groups.length===2,'frame and hardware groups');
      for(const group of groups){
       const inputs=[...group.querySelectorAll('[data-metric]')];
       check(inputs.length>0,'group retains its metric controls');
       check(!group.querySelector('.metric-group-count'),'section heading has no count');
      }
      check(parseInt(q('.overlay-metric-count').textContent,10)===qa('[data-metric]:checked').length,'total count matches controls');
     },
     panel:key=>{
      const active=key==='appearance'?'overlay':'metrics';
      const tab=q('[data-global-tab='+active+']');
      check(tab.getAttribute('aria-pressed')==='true'&&qa('.global-tabs [aria-pressed=true]').length===1,'one active settings tab');
      const panel=q('[data-overlay-editor-panel='+key+']');
      check(qa('[data-overlay-editor-panel]').length===1&&polish.visible(panel),'only requested editor mounted');
      check(!panel.inert&&panel.getAttribute('aria-hidden')==='false'&&panel.getAttribute('aria-label'),'editor is named and accessible');
     },
     fields:root=>{
      const rows=[...root.querySelectorAll('.field')].filter(polish.visible);
      check(rows.length>0,'visible field rows');
      for(const row of rows){const s=getComputedStyle(row);
       check(parseFloat(s.borderBottomWidth)<=1,'field separators stay quiet');
       check(s.borderBottomColor!=='rgb(231, 71, 79)','field separators do not use the accent');}
     },
     fit:()=>check(document.documentElement.scrollWidth<=innerWidth+1,'no horizontal page overflow'),
    };
    for(const type of ['pointerdown','click'])document.addEventListener(type,event=>{
     if(event.isTrusted)polish.inputEvents.push({type,x:event.clientX,y:event.clientY,
      target:event.target.outerHTML.slice(0,300)});
    },true);
    """
    manager.add_script(WebKit2.UserScript.new(
        extra, WebKit2.UserContentInjectedFrames.TOP_FRAME,
        WebKit2.UserScriptInjectionTime.START, None, None))

    # Borrow the existing loopback server; media stays in a private temporary folder,
    # never in ui/dist or the user's recordings. No native playback command runs.
    original_get = harness.Handler.do_GET
    media_body = b''


    def serve_media(handler):
        if handler.path.split('?')[0] != '/__ui-polish-media.mp4':
            return original_get(handler)
        handler.send_response(200)
        handler.send_header('Content-Type', 'video/mp4')
        handler.send_header('Content-Length', str(len(media_body)))
        handler.end_headers()
        try:
            handler.wfile.write(media_body)
        except (BrokenPipeError, ConnectionResetError):
            pass  # Selection/cancellation can close an obsolete media request.


    harness.Handler.do_GET = serve_media
    display = None
    x11 = None


    def native_key(name):
        symbol = x11.XStringToKeysym(name.encode('ascii'))
        code = x11.XKeysymToKeycode(display, symbol)
        if not code:
            raise RuntimeError('Private X display has no keycode for ' + name)
        for pressed in (1, 0):
            if not xtest.XTestFakeKeyEvent(display, code, pressed, 0):
                raise RuntimeError('Private key injection failed')
        x11.XFlush(display)
        pump(100)


    def native_motion(selector):
        js('q('+json.dumps(selector)+').scrollIntoView({block:"center"})')
        pump(150)
        point = json.loads(js('const r=q('+json.dumps(selector)+').getBoundingClientRect();'
                             'check(r.width>0&&r.height>0,"pointer target visible");'
                             'return JSON.stringify([r.left+r.width/2,r.top+r.height/2]);'))
        move_pointer(point)


    def move_pointer(point):
        # WebKit is a windowless GTK child: its parent Gdk.Window origin omits
        # GTK's client-side titlebar/allocation offset. Translate through Gtk.Window
        # before injecting root-screen coordinates, as a real pointer would use.
        origin = window.get_window().get_origin()
        offset = view.translate_coordinates(window, 0, 0)
        if offset is None:
            raise RuntimeError('Cannot translate private webview coordinates')
        if not xtest.XTestFakeMotionEvent(display, -1, round(origin[-2]+offset[-2]+point[0]),
                                          round(origin[-1]+offset[-1]+point[1]), 0):
            raise RuntimeError('Private pointer motion failed')
        x11.XFlush(display)
        pump(150)


    def native_click(selector):
        native_motion(selector)
        press_pointer(1, 0)


    def press_pointer(*states):
        for pressed in states:
            if not xtest.XTestFakeButtonEvent(display, 1, pressed, 0):
                raise RuntimeError('Private pointer click failed')
        x11.XFlush(display)
        pump(200)


    try:
        x11 = ctypes.CDLL('libX11.so.6')
        xtest = ctypes.CDLL('libXtst.so.6')
        x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x11.XOpenDisplay.restype = ctypes.c_void_p
        x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
        x11.XFlush.argtypes = [ctypes.c_void_p]
        x11.XStringToKeysym.argtypes = [ctypes.c_char_p]
        x11.XStringToKeysym.restype = ctypes.c_ulong
        x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        x11.XKeysymToKeycode.restype = ctypes.c_uint
        x11.XSetInputFocus.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        xtest.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
        xtest.XTestFakeMotionEvent.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_ulong]
        xtest.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
        display = x11.XOpenDisplay(None)
        if not display:
            raise RuntimeError('Private X display unavailable')
        window.present()
        x11.XSetInputFocus(display, GdkX11.X11Window.get_xid(window.get_window()), 1, 0)

        with tempfile.TemporaryDirectory(prefix='redunar-ui-polish-') as temporary:
            movie = Path(temporary) / 'fixture.mp4'
            subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-f', 'lavfi',
                            '-i', 'testsrc2=s=320x180:r=10', '-t', '3', '-an', '-c:v',
                            'libx264', '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
                            str(movie)], check=True, timeout=30)
            media_body = movie.read_bytes()

        view.load_uri(f'http://127.0.0.1:{server.server_port}/#global')
        wait_for("window.q&&q('.overlay-settings-editor')&&q('.live-overlay-panel')&&q('[data-global=scale]')")
        pump(500)
        test('Overlay and Metrics have separate accessible settings pages', r"""
            polish.panel('appearance');
            check(q('.settings-save-bar').hidden,'no initial draft');
            window.polishBaseline=structuredClone(values);window.polishWrites=polish.writes().length;
            check(!q('[data-global=captureMetrics]'),'metrics controls unmounted');
            polish.fields(q('.overlay-settings-editor'));
            click('[data-global-tab=metrics]');polish.panel('metrics');polish.counts();
            check(!q('[data-global=overlay]'),'appearance controls unmounted');
        """)
        test('Each runtime row stays beside the preview on its own page', r"""
            for(const [key,selector] of [['metrics','.session-metrics-panel'],['overlay','.live-overlay-panel']]){
                click('[data-global-tab='+key+']');
                const row=q(selector).getBoundingClientRect(),editor=q('.overlay-settings-editor').getBoundingClientRect();
                const preview=q('.overlay-settings-panel').getBoundingClientRect();
                check(row.width>0&&row.left>=editor.left&&row.right<=editor.right,'row fits editor');
                check(editor.right<=preview.left,'preview follows editor');
                polish.near(editor.top,preview.top,'panels share top edge');
            }
        """)
        test('Idle overlay visibility keeps its own row and requires Save', r"""
            const input=q('[data-global=overlay]');
            check(input.closest('.live-overlay-panel'),'idle visibility stays in its own setting row');
            check(!q('.overlay-appearance-fields [data-global=overlay]'),'no duplicated appearance control');
            check(!q('.overlay-save-mode'),'no redundant save-mode label');
            check(q('.live-overlay-panel .overlay-visibility-description').textContent.includes('Save changes to apply overlay visibility'),'stable explanation');
            window.polishVisibilityInput=input;window.polishCard=q('.live-overlay-panel');
            window.polishIdleWrites=polish.writes().length;input.click();
            polish.set('[data-global=scale]','105');input.focus();
            check(polish.writes().length===polishIdleWrites,'idle change does not auto-save');
            check(values.overlay&&!input.checked,'idle visibility draft separate from saved default');
            check(q('#global-save-feedback').textContent.includes('Overlay visibility'),'visibility draft named');
        """)
        pump(200)
        snap('overlay-idle-draft-wide')
        js('bridge.idle=false;bridge.replayInactive=false;')
        wait_for("bridge.acceptedSessionPhase==='Running'")
        test('Session start preserves drafts without saving visibility', r"""
            check(q('[data-global=overlay]')===polishVisibilityInput,'visibility node retained');
            check(polishCard===q('.live-overlay-panel'),'visibility row retained');
            check(document.activeElement===polishVisibilityInput,'focus retained');
            check(!polishVisibilityInput.checked&&q('[data-global=scale]').value==='105','idle drafts retained');
            check(polish.writes().length===polishIdleWrites,'session start does not save drafts');
            check(!q('.live-overlay-panel .auto-saved-label'),'visibility is not marked Auto-saved');
            click('[data-action=save-global]');
        """)
        wait_for('polish.writes().length>polishIdleWrites&&q(".settings-save-bar").hidden')
        test('Explicit Save commits visibility and appearance while a session is running', r"""
            const write=polish.writes().at(-1);check(write.command==='save_global_settings','real save command');
            check(write.args.input.overlay===false&&write.args.input.scale===105,'complete explicit draft payload');
            check(!values.overlay&&values.scale===105,'saved values acknowledged');
            check(q('.settings-save-bar').hidden,'successful save clears profile draft');
            window.polishCommitted=structuredClone(values);window.polishLiveWrites=polish.writes().length;
            bridge.conflict=true;q('[data-global=overlay]').click();polish.set('[data-global=scale]','110');
            check(polish.writes().length===polishLiveWrites,'running toggle does not auto-save');
            check(!values.overlay&&values.scale===105,'edits leave saved values intact');
            click('[data-action=save-global]');
        """)
        wait_for('polish.writes().length>polishLiveWrites&&!q("[data-action=save-global]").disabled')
        test('Rejected Save retains requested visibility and appearance for retry', r"""
            check(q('[data-global=overlay]').checked&&!values.overlay,'requested visibility retained without a saved change');
            check(q('[data-global=scale]').value==='110'&&values.scale===105,'appearance draft survives rejection');
            check(!q('.settings-save-bar').hidden,'failed draft remains available');
            window.polishVisibilityInput=q('[data-global=overlay]');
            bridge.conflict=false;bridge.idle=true;bridge.replayInactive=true;
        """)
        wait_for("bridge.acceptedSessionPhase==='Idle'")
        test('Session end retains pending edits and Discard restores the saved profile', r"""
            check(q('[data-global=overlay]')===polishVisibilityInput,'same input after session ends');
            check(q('[data-global=overlay]').checked&&q('[data-global=scale]').value==='110','pending edits survive session end');
            click('[data-action=discard-global]');
            check(q('[data-global=overlay]').checked===polishCommitted.overlay&&q('[data-global=scale]').value===String(polishCommitted.scale),'Discard restores both saved values');
            q('[data-global=overlay]').click();polish.set('[data-global=scale]',String(polishBaseline.scale));
            click('[data-action=save-global]');
        """)
        wait_for("q('.settings-save-bar').hidden&&values.overlay===polishBaseline.overlay&&values.scale===polishBaseline.scale")
        js("bridge.idle=false;bridge.replayInactive=false;window.polishWrites=polish.writes().length;")
        wait_for("bridge.acceptedSessionPhase==='Running'")
        js("window.polishVisibilityInput=q('[data-global=overlay]');bridge.modules.in_game_overlay='Unavailable';bridge.sessionStatus={phase:'CleanupPending',can_end:true,launch_locked:true};")
        pump(2800)
        test('Unavailable capture describes saving without claiming live readiness', r"""
            check(!q('.live-overlay-panel .auto-saved-label'),'no automatic persistence claim');
            const text=q('.live-overlay-panel').textContent;
            check(text.includes('Save changes to apply overlay visibility')&&!text.includes('Applies immediately'),'explicit save with capability limit');
            check(q('[data-global=overlay]')===polishVisibilityInput,'same control in cleanup state');
            bridge.failSession=true;
        """)
        wait_for("bridge.acceptedSessionPhase==='Unavailable'")
        test('Unknown session status retains runtime rows and drafts without claiming live behavior', r"""
            check(q('.live-overlay-panel')&&!q('.session-metrics-panel'),'only visibility row mounted');
            check(q('[data-global=overlay]')===polishVisibilityInput,'same control on rejected read');
            check(q('.settings-save-bar').hidden,'poll failure does not create a draft');
            bridge.failSession=false;bridge.sessionStatus=null;bridge.modules.in_game_overlay='Enabled';
        """)
        wait_for("bridge.acceptedSessionPhase==='Running'")
        snap('overlay-appearance-wide')
        test('Appearance and custom metric drafts survive both settings tabs', r"""
            polish.set('[data-global=scale]','110');click('button[data-layout=Ribbon]');
            q('[data-global=branding]').click();click('[data-global-tab=metrics]');polish.panel('metrics');
            click('[data-preset=Custom]');
            const metric=qa('[data-metric]').find(i=>!i.checked);check(metric,'unselected custom metric');
            window.polishMetric=metric.dataset.metric;metric.click();polish.counts();
            click('[data-global-tab=overlay]');polish.panel('appearance');
            check(q('[data-global=scale]').value==='110','scale draft retained');
            check(q('button[data-layout=Ribbon]').getAttribute('aria-pressed')==='true','layout retained');
            check(!q('[data-global=branding]').checked,'branding draft retained');
            click('[data-global-tab=metrics]');polish.panel('metrics');
            check(qa('[data-metric]').find(i=>i.dataset.metric===polishMetric).checked,'metric draft retained');
            check(polish.writes().length===polishWrites,'tabs and edits do not save');
            const text=q('#global-save-feedback').textContent;
            check(text.includes('Overlay appearance')&&text.includes('Displayed metrics'),'all pending scopes named');
        """)
        test('Metric groups use aligned rows with quiet separators', r"""
            for(const label of qa('.metric-group .metric-toggles label')){
                const s=getComputedStyle(label);
                check(s.backgroundImage==='none'&&s.backgroundColor==='rgba(0, 0, 0, 0)','metric rows share the card surface');
                check(s.boxShadow==='none','no row shadow');
                check(label.getBoundingClientRect().height>=48,'metric rows keep a comfortable target');
                const row=label.getBoundingClientRect();
                const below=[...label.parentElement.children].some(other=>{
                    const r=other.getBoundingClientRect();
                    return Math.abs(r.left-row.left)<1&&r.top>=row.bottom-1;
                });
                check(parseFloat(s.borderBottomWidth)===(below?1:0),'only rows above another metric have a separator');
            }
        """)
        snap('overlay-metrics-wide')
        test('An empty Custom selection blocks saving and recovers after one metric', r"""
            for(const input of qa('[data-metric]:checked'))input.click();polish.counts();
            check(q('[data-action=save-global]').disabled,'empty Custom cannot save');
            check(q('#metric-validation').textContent.trim().length>0,'validation explains failure');
            q('[data-metric=FPS]').click();polish.counts();
            check(!q('[data-action=save-global]').disabled,'valid selection can save');
        """)
        test('FPS only keeps layout choices enabled and retains panel drafts', r"""
            click('[data-global-tab=overlay]');
            click('button[data-layout="FPS only"]');
            check(qa('button[data-layout]').every(b=>!b.disabled),'all layout choices available');
            const branding=q('[data-global=branding]');check(branding.disabled&&!branding.checked,'branding retained but unavailable');
            check(q('button[data-layout="FPS only"]').getAttribute('aria-pressed')==='true','FPS layout selected');
            branding.click();check(!branding.checked,'disabled branding click changes nothing');
            click('[data-global-tab=metrics]');polish.counts();
            check(qa('[data-metric]:checked').length===1&&q('[data-metric=FPS]').checked,'only FPS shown');
            check(qa('button[data-preset]').every(b=>b.disabled),'panel presets unavailable');
            click('[data-global-tab=overlay]');click('button[data-layout=Ribbon]');
            check(!q('[data-global=branding]').disabled&&!q('[data-global=branding]').checked,'branding restored without resetting value');
            check(q('#hud').dataset.layout==='Ribbon'&&q('#hud').dataset.preset==='Custom','previous panel and preset restored');
            click('[data-action=discard-global]');
            check(q('[data-global=scale]').value===String(polishBaseline.scale),'Discard restores scale');
            check(q('[data-global=branding]').checked===polishBaseline.branding,'Discard restores branding');
            check(q('button[data-layout="'+polishBaseline.layout+'"]').getAttribute('aria-pressed')==='true','Discard restores saved layout');
            check(q('.settings-save-bar').hidden&&polish.writes().length===polishWrites,'Discard commits nothing');
        """)
        test('FPS-only Save keeps the previous layout and branding in the native payload', r"""
            click('button[data-layout=Ribbon]');q('[data-global=branding]').click();
            click('button[data-layout="FPS only"]');click('[data-action=save-global]');
        """)
        wait_for("q('.settings-save-bar').hidden&&values.preset==='FPS only'")
        route('overview');route('global')
        test('Remounting saved FPS-only settings restores controls without resetting their values', r"""
            click('[data-global-tab=overlay]');
            check(values.layout==='Ribbon'&&values.branding===false,'saved values retained by native response');
            check(q('button[data-layout="FPS only"]').getAttribute('aria-pressed')==='true','saved FPS-only layout selected');
            check(q('[data-global=branding]').disabled&&!q('[data-global=branding]').checked,'saved branding retained');
            click('button[data-layout=Ribbon]');
            check(q('button[data-layout=Ribbon]').getAttribute('aria-pressed')==='true'&&!q('button[data-layout=Ribbon]').disabled,'previous layout restored');
            check(!q('[data-global=branding]').disabled&&!q('[data-global=branding]').checked,'previous branding restored');
            click('button[data-layout="'+polishBaseline.layout+'"]');
            if(q('[data-global=branding]').checked!==polishBaseline.branding)q('[data-global=branding]').click();
            click('[data-global-tab=metrics]');click('[data-preset="'+polishBaseline.preset+'"]');
            click('[data-action=save-global]');
        """)
        wait_for("q('.settings-save-bar').hidden&&values.preset===polishBaseline.preset")
        js("click('[data-global-tab=overlay]');window.polishWrites=polish.writes().length;")
        test('Rejected global save retains drafts and actionable scope feedback', r"""
            polish.set('[data-global=scale]','105');bridge.conflict=true;
            window.polishFailedWrites=polish.writes().length;click('[data-action=save-global]');
        """)
        wait_for("polish.writes().length>polishFailedWrites&&!q('[data-action=save-global]').disabled&&!q('#toast').hidden")
        test('Global failure leaves the saved baseline intact', r"""
            check(values.scale===polishBaseline.scale,'rejected save did not commit');
            check(q('[data-global=scale]').value==='105'&&!q('.settings-save-bar').hidden,'draft retained');
            check(q('#global-save-feedback').textContent.includes('Overlay appearance'),'scope retained');
            bridge.conflict=false;click('[data-action=discard-global]');
        """)

        # Trusted X input exercises WebKit's :focus-visible heuristic; setting the
        # data-input attribute or dispatching a JS click would hide this regression.
        js("q('[data-global-tab=overlay]').focus();")
        view.grab_focus()
        native_key('Tab')
        native_key('Return')
        wait_for("q('[data-global-tab=metrics]').getAttribute('aria-pressed')==='true'")
        pump(250)
        test('Keyboard navigation retains accessible focus', r"""
            polish.panel('metrics');const tab=q('[data-global-tab=metrics]');
            check(document.activeElement===tab,'keyboard activation retains focus');
            const underline=q('.global-tabs>.selection-indicator-line').getBoundingClientRect(),box=tab.getBoundingClientRect();
            polish.near(underline.left,box.left,'keyboard underline follows active tab');
            polish.near(underline.width,box.width,'keyboard underline matches active tab');
            check(document.documentElement.dataset.input==='keyboard','trusted key selects keyboard modality');
            const s=getComputedStyle(tab);check(s.outlineStyle!=='none'&&parseFloat(s.outlineWidth)>0,'keyboard focus remains visible');
        """)
        native_motion('[data-global-tab=overlay]')
        test('Passive pointer movement preserves keyboard modality and focus visibility', r"""
            const tab=q('[data-global-tab=metrics]'),s=getComputedStyle(tab);
            check(document.documentElement.dataset.input==='keyboard','movement does not select pointer modality');
            check(document.activeElement===tab,'movement leaves keyboard focus in place');
            check(s.outlineStyle!=='none'&&parseFloat(s.outlineWidth)>0,'movement keeps keyboard focus visible');
        """)
        native_click('[data-global-tab=overlay]')
        test('Pointer use after keyboard clears outlines without changing a draft', r"""
            check(document.documentElement.dataset.input==='pointer','root input modality is pointer');
            polish.panel('appearance');const tab=q('[data-global-tab=overlay]'),s=getComputedStyle(tab);
            check(document.activeElement===tab,'real pointer focused clicked control');
            check(s.outlineStyle==='none'||parseFloat(s.outlineWidth)===0,'no stale keyboard outline');
            check(q('.settings-save-bar').hidden,'inner navigation stays clean');polish.fields(q('.overlay-settings-editor'));
        """)
        js("q('[data-global=scale]').focus();")
        native_key('Right')
        pump(250)
        test('Keyboard edits keep the Glide underline aligned with the unsaved tab', r"""
            const tab=q('.global-tabs button.active'),line=q('.global-tabs>.selection-indicator');
            check(tab.hasAttribute('data-unsaved'),'keyboard edit reveals marker');
            polish.near(line.getBoundingClientRect().width,tab.getBoundingClientRect().width,'dirty underline width');
        """)
        native_key('Left')
        pump(250)
        test('Keyboard restoration removes the marker and restores underline geometry', r"""
            const tab=q('.global-tabs button.active'),line=q('.global-tabs>.selection-indicator');
            check(!tab.hasAttribute('data-unsaved'),'restored value clears marker');
            polish.near(line.getBoundingClientRect().width,tab.getBoundingClientRect().width,'clean underline width');
        """)
        native_click('[data-global=scale]')
        test('A clicked slider also clears the keyboard outline without a field underline', r"""
            const slider=q('[data-global=scale]'),s=getComputedStyle(slider);
            check(document.activeElement===slider,'real pointer focused slider');
            check(document.documentElement.dataset.input==='pointer','slider click selects pointer modality');
            check(s.outlineStyle==='none'||parseFloat(s.outlineWidth)===0,'clicked slider has no outline');
            polish.fields(q('.overlay-settings-editor'));click('[data-action=discard-global]');
            check(q('.settings-save-bar').hidden,'slider draft can be discarded');
        """)

        js("click('[data-global-tab=metrics]');q('[data-global=captureMetrics]').focus();")
        native_key('space')
        test('Keyboard focus still identifies a session-metrics switch', r"""
            const input=q('[data-global=captureMetrics]');
            check(document.activeElement===input&&document.documentElement.dataset.input==='keyboard','trusted keyboard focus');
            check([input,input.nextElementSibling,input.closest('.switch')].some(el=>{const s=getComputedStyle(el);return s.outlineStyle!=='none'&&parseFloat(s.outlineWidth)>0;}),'original switch keyboard cue');
        """)
        native_click('[data-global=captureMetrics]')
        test('A clicked switch clears input, track and ancestor outlines', r"""
            const input=q('[data-global=captureMetrics]');
            check(document.documentElement.dataset.input==='pointer','trusted switch click selects pointer mode');
            for(const el of [input,input.nextElementSibling,input.closest('.switch')]){
             const s=getComputedStyle(el);check(s.outlineStyle==='none'||parseFloat(s.outlineWidth)===0,'no lingering switch ring');
            }
            check(input.checked===polishBaseline.captureMetrics&&q('.settings-save-bar').hidden,'two toggles restore the clean draft');
        """)

        test('Shortcut tab describes separate pending save owners', r"""
            click('[data-global-tab=overlay]');polish.set('[data-global=scale]','105');click('[data-global-tab=replay]');
            polish.set('[data-global=fps]','240','change');click('[data-global-tab=shortcuts]');
            const input=q('[data-shortcut]');input.focus();input.click();
            input.dispatchEvent(new KeyboardEvent('keydown',{key:'F8',ctrlKey:true,bubbles:true,cancelable:true}));
            const text=q('#global-save-feedback').textContent;
            for(const label of ['Keyboard shortcuts','Overlay appearance','Replay settings'])check(text.includes(label),'pending scope '+label);
            check(/separately/i.test(text),'profile pending separately from shortcut owner');
            check(/shortcut/i.test(q('[data-action=save-global]').textContent),'save identifies shortcut owner');
            window.polishShortcutDraft=input.value;window.polishProfileWrites=bridge.calls.filter(c=>c.command==='save_global_settings').length;
            bridge.failShortcuts=true;click('[data-action=save-global]');
        """)
        wait_for("bridge.calls.some(c=>c.command==='save_shortcuts')&&!q('[data-action=save-global]').disabled&&!q('#toast').hidden")
        test('Failed shortcut save preserves both owners and supports retry', r"""
            check(q('[data-shortcut]').value===polishShortcutDraft,'failed shortcut draft retained');
            check(q('#global-save-feedback').textContent.includes('Keyboard shortcuts'),'failed scope retained');
            check(bridge.calls.filter(c=>c.command==='save_global_settings').length===polishProfileWrites,'shortcut failure does not save profile');
            bridge.failShortcuts=false;click('[data-action=save-global]');
        """)
        wait_for("values.shortcuts.overlay===polishShortcutDraft&&q('[data-action=save-global]').disabled")
        test('Successful shortcut save leaves appearance and replay drafts pending', r"""
            check(!q('.settings-save-bar').hidden,'other owner keeps bar visible');
            check(bridge.calls.filter(c=>c.command==='save_global_settings').length===polishProfileWrites,'only shortcuts saved');
            check(values.scale===polishBaseline.scale&&values.fps===polishBaseline.fps,'profile baseline unchanged');
            click('[data-global-tab=overlay]');
            check(q('[data-global=scale]').value==='105','appearance retained after shortcut save');
            click('[data-global-tab=replay]');check(q('[data-global=fps]').value==='240','replay retained');
            click('[data-action=discard-global]');check(q('.settings-save-bar').hidden,'Discard clears remaining owner');
        """)

        # Some Xvfb servers clamp trusted pointer input at x=1279 even on
        # a wider screen. Keep the picker inside the reachable area.
        window.resize(1200, 960)
        pump(400)
        route('library')
        wait_for("q('#choose-game')")
        native_click('#choose-game')
        wait_for("qa('#library-list [data-pick-game]').length===30&&q('.game-detail')")
        pump(400)
        test('Search has one focus indicator around the whole field', """
            const input=q('#game-search');
            check(document.activeElement===input,'search focused');
            check(getComputedStyle(input).outlineStyle==='none','no second ring inside search');
            check(getComputedStyle(input.closest('.search')).boxShadow!=='none','field focus visible');
        """)
        x, y, height = json.loads(js("""
            const list=q('#library-list'), r=list.getBoundingClientRect();
            const gutter=list.offsetWidth-list.clientWidth;
            const x=r.right-gutter/2;
            check(gutter>0&&list.scrollHeight>list.clientHeight,'picker has a scrollbar');
            check(document.elementFromPoint(x,r.bottom-12)===list,'track is clear of game rows');
            return JSON.stringify([x, r.top, r.height]);
        """))
        move_pointer((x, y+height-12))
        press_pointer(1, 0)
        test('Scrollbar clicks keep the picker open', """
            check(!q('#game-picker').hidden&&q('#library-list').scrollTop>0,'track scrolls');
            q('#library-list').scrollTop=0;
        """)
        move_pointer((x, y+14))
        press_pointer(1)
        try:
            for delta in (10, 25, 50):
                move_pointer((x, y+14+delta))
        finally:
            press_pointer(0)
        test('Scrollbar drags keep the picker open', """
            check(!q('#game-picker').hidden&&q('#library-list').scrollTop>0,'thumb scrolls');
        """)
        test('A single search result aligns with the full search field', r"""
            polish.set('#game-search','Second local game');
            const list=q('#library-list'),search=q('#game-picker .search').getBoundingClientRect();
            check(list.childElementCount===1&&list.scrollHeight<=list.clientHeight,'one result fits');
            const row=list.querySelector('.pick-entry').getBoundingClientRect();
            polish.near(row.left,search.left,'left edges align');
            polish.near(row.right,search.right,'no unused scrollbar gap');
        """)
        snap('library-single-result')
        test('Clearing the filter restores scrollbar clearance', r"""
            polish.set('#game-search','');
            const list=q('#library-list'),row=list.querySelector('.pick-entry');
            check(list.scrollHeight>list.clientHeight,'results scroll again');
            check(list.getBoundingClientRect().right-row.getBoundingClientRect().right>=22,'rows clear scrollbar');
            check(q('#game-picker').getBoundingClientRect().right-list.getBoundingClientRect().right>=14,'inset restored');
        """)
        test('Thirty fixture games scroll independently within the detail height', r"""
            const list=q('#library-list'),detail=q('.game-detail'),r=detail.getBoundingClientRect();
            check(list.scrollHeight>list.clientHeight&&list.clientHeight>0,'catalog really overflows');
            check(['auto','scroll'].includes(getComputedStyle(list).overflowY),'catalog owns vertical scroll');
            check(list.getBoundingClientRect().bottom<=r.bottom+2,'list bounded by detail');
            check(q('#game-picker').getBoundingClientRect().bottom<=innerHeight,'picker fits viewport');
            window.polishOuterScroll=q('.window-content').scrollTop;window.polishDetailTop=r.top;
            list.scrollTop=list.scrollHeight;
        """)
        pump(150)
        test('Catalog scrolling leaves the detail and page stationary', r"""
            check(q('#library-list').scrollTop>0,'catalog moved');
            polish.near(q('.window-content').scrollTop,polishOuterScroll,'page scroll unchanged');
            polish.near(q('.game-detail').getBoundingClientRect().top,polishDetailTop,'detail stationary');
            const list=q('#library-list').getBoundingClientRect(),last=q('[data-pick-game="30"]').getBoundingClientRect();
            check(last.top>=list.top-2&&last.bottom<=list.bottom+2,'last game reachable inside list');
            q('#library-list').scrollTop=0;
        """)
        test('Default local rows are quiet and saved custom rows stay identifiable', r"""
            const row=q('[data-pick-game="3"]'),status=row.querySelector('[data-profile-status]');
            check(status.hidden&&!status.textContent.trim(),'no default-profile badge');
            check(row.querySelector('small').textContent.includes('Local game'),'launcher shown');
            const custom=q('[data-pick-game="2"] [data-profile-status]');
            check(polish.visible(custom)&&/custom/i.test(custom.textContent),'saved custom profile is visible');
        """)
        native_click('[data-pick-game="3"]')
        test('A pointer click selects a game and closes the picker', r"""
            check(q('#game-picker').hidden&&q('#choose-game').dataset.gameId==='3','row selects game and closes picker');
            check(!q('[data-game-field=overlay]').disabled&&q('.game-save-bar').hidden,'ready to edit without a draft');
        """)
        test('Editing a default game marks its draft in the picker', r"""
            setGameField('overlay','Off');
            click('#choose-game');const pending=q('[data-pick-game="3"] [data-profile-status]');
            check(polish.visible(pending)&&/unsaved|draft/i.test(pending.textContent),'draft status visible');
            click('#choose-game');bridge.failGameProfile=true;click('[data-action=save-game]');
        """)
        wait_for("bridge.calls.some(c=>c.command==='save_game_profile')&&!q('[data-action=save-game]').disabled&&!q('#toast').hidden")
        test('Failed game save preserves the draft indicator and retry', r"""
            check(q('[data-game-field=overlay]').checked===false&&!q('.game-save-bar').hidden,'failed game draft retained');
            click('#choose-game');check(/unsaved|draft/i.test(q('[data-pick-game="3"] [data-profile-status]').textContent),'failure remains marked');
            click('#choose-game');bridge.failGameProfile=false;click('[data-action=save-game]');
        """)
        wait_for("q('.game-save-bar').hidden")
        test('Saved custom indicator survives Discard and does not spread to default games', r"""
            click('#choose-game');const status=q('[data-pick-game="3"] [data-profile-status]');
            check(polish.visible(status)&&/custom/i.test(status.textContent)&&!/unsaved|draft/i.test(status.textContent),'saved custom without draft');
            click('#choose-game');setGameField('overlay','On');click('[data-action=discard-game]');click('#choose-game');
            check(q('[data-game-field=overlay]').checked===false,'Discard returns to saved override');
            check(q('[data-pick-game="4"] [data-profile-status]').hidden,'unrelated default row remains quiet');
            polish.set('#game-search','no-such-polish-fixture');check(qa('#library-list [data-pick-game]').length===0,'empty search is honest');
            polish.set('#game-search','');check(qa('#library-list [data-pick-game]').length===30,'clearing search restores all fixtures');
        """)
        snap('library-many-games-wide')
        js("click('#choose-game')")
        window.resize(640, 800);pump(400)
        test('Narrow Library retains usable independent browsing', r"""
            q('#choose-game').scrollIntoView({block:'center'});click('#choose-game');polish.fit();check(q('#library-list').scrollHeight>q('#library-list').clientHeight,'narrow list bounded');
            check(q('.game-detail').getBoundingClientRect().right<=innerWidth+1,'detail fits');
            check(q('#library-list').scrollWidth<=q('#library-list').clientWidth+1,'long catalog titles fit');
        """)
        snap('library-many-games-narrow')
        route('global');js("click('[data-global-tab=overlay]');click('[data-global-tab=metrics]')");pump(200)
        test('Narrow editor tabs retain counts and drafts across page changes', r"""
            polish.fit();polish.panel('metrics');polish.counts();
            click('[data-preset=Custom]');q('[data-metric=FPS]').click();
            click('[data-global-tab=overlay]');polish.panel('appearance');
            polish.fields(q('.overlay-settings-editor'));click('[data-action=discard-global]');
        """)
        snap('overlay-appearance-narrow')
        window.resize(1440, 1000);pump(400)

        js('bridge.failPlayback=true')
        route('replay')
        wait_for("q('#retry-clip')&&!q('#retry-clip').hidden&&q('[data-clip][aria-pressed=true] .thumbnail img')")
        native_motion('[data-action=save-replay]');pump(600)
        test('The labeled Replay action stays clear without a hover tooltip', r"""
            const button=q('[data-action=save-replay]');
            check(button.textContent.includes('Save replay')&&button.getAttribute('aria-label')==='Save replay','visible and accessible action label');
            check(qa('#control-hint').length===0,'no custom tooltip for a labeled control');
            check(!button.hasAttribute('title'),'no redundant native tooltip');
        """)
        pump(2800)
        test('Runtime polling and duration edits preserve the labeled action without tooltips', r"""
            const button=q('[data-action=save-replay]');
            check(!button.hasAttribute('title')&&qa('#control-hint').length===0,'poll keeps the labeled action free of tooltips');
            polish.set('#save-duration','60','change');
            check(q('#save-duration').value==='60','duration changes to 60 seconds');
            check(button.textContent.includes('Save replay'),'action label remains visible');
            check(!button.hasAttribute('title')&&qa('#control-hint').length===0,'duration edit adds no tooltip');
            polish.set('#save-duration','30','change');
        """)
        native_click('#save-duration+.precision-select-trigger')
        js("window.polishDropdownPageTop=q('.window-content').scrollTop;")
        native_key('End');pump(120)
        test('Long dropdown scrolls its focus plate within the popup only', r"""
            const menu=q('.precision-select-menu'),item=menu.querySelector('.active');
            check(menu.classList.contains('precision-select-scrolls')&&menu.scrollTop>0,'long menu has native scrolling');
            const r=item.getBoundingClientRect(),bounds=menu.getBoundingClientRect();
            check(r.top>=bounds.top&&r.bottom<=bounds.bottom+1,'keyboard choice remains visible');
            const matrix=new DOMMatrix(getComputedStyle(menu,'::before').transform);
            polish.near(matrix.m42,item.offsetTop,'focus plate follows scrolled option');
            check(q('.window-content').scrollTop===polishDropdownPageTop,'document stays stationary');
        """)
        native_key('Escape')
        test('Long dropdown Escape preserves its original selection and focus', r"""
            check(!q('.precision-select-menu')&&q('#save-duration').value==='30','Escape does not commit');
            check(document.activeElement===q('#save-duration+.precision-select-trigger'),'focus stays on trigger');
        """)
        test('Playback failure keeps export unavailable without hiding recovery', r"""
            check(q('#export-clip-button').disabled,'failed playback cannot export');
            check(polish.visible(q('#retry-clip')),'playback recovery visible');
            check(!bridge.calls.some(c=>c.command==='export_replay_clip'),'no export submitted');
            bridge.failPlayback=false;click('#retry-clip');
        """)
        wait_for("q('#clip-video')?.readyState>=2&&!q('#trim-start-bar').disabled", timeout_ms=15000)
        pump(400)
        test('Wide Replay panels share a bottom and expose five inline actions', r"""
            const editor=q('.replay-workspace>.editor'),browser=q('.replay-workspace>.clip-browser');
            polish.near(editor.getBoundingClientRect().bottom,browser.getBoundingClientRect().bottom,'Replay panel bottoms');
            const header=q('.clip-edit-actions'),actions=[...header.querySelectorAll('button')];
            check(actions.length===5&&!q('.clip-action-menu'),'five direct actions without an overflow menu');
            check(actions.at(-1).dataset.action==='delete-selected-clip','trash remains last');
            check(actions.every(action=>action.getAttribute('aria-label')&&action.querySelector('svg')),'icons have accessible labels');
            for(const action of actions){const r=action.getBoundingClientRect();polish.near(r.width,40,'square action width');polish.near(r.height,40,'square action height');}
            const button=q('#export-clip-button');
            check(button.closest('.clip-editor-footer'),'Export belongs to trim footer');
            check(button.textContent.trim()==='Export','semantic Export label');
            check(!polish.visible(button),'unadjusted whole clip hides Export');
            check(q('.clip-editor-footer').getBoundingClientRect().top>=q('.native-player').getBoundingClientRect().bottom-2,'footer below video');
        """)
        test('Selected thumbnails retain their border without a checkmark', r"""
            const selected=q('[data-clip][aria-pressed=true]');check(selected,'selected clip announced');
            const card=selected.closest('.clip-card'),s=getComputedStyle(card);
            check(parseFloat(s.borderTopWidth)>0,'existing selection border retained');
            check(!selected.querySelector('.thumbnail svg'),'loaded selected thumbnail has no decorative check icon');
            for(const thumb of qa('.thumbnail')){
                check(!thumb.querySelector('[class*=check],[data-checkmark]'),'no thumbnail checkmark node');
                check(!/[✓✔☑]/.test(thumb.textContent),'no checkmark text');
                for(const pseudo of ['::before','::after']){
                    const p=getComputedStyle(thumb,pseudo);
                    check(!/[✓✔☑]/.test(p.content),'no pseudo checkmark');
                    check(p.content==='none'||p.content==='normal'||p.display==='none'||
                        !(parseFloat(p.borderRightWidth)>0&&parseFloat(p.borderBottomWidth)>0&&p.transform!=='none'),'no drawn pseudo tick');
                }
            }
        """)
        test('Whole-clip compression remains directly reachable', r"""
            const action=q('.clip-edit-actions [data-action=compress-selected-clip]');
            check(polish.visible(action)&&action.getAttribute('aria-label')==='Compress clip','whole-clip action visible');
            action.click();
        """)
        wait_for("q('#trim-export-form')")
        test('Whole-clip compression retains its options and cancellation', r"""
            check(q('[name=compression]').value==='true','whole-clip semantics retained');
            click('#dialog [data-close]');check(!bridge.calls.some(c=>c.command==='export_replay_clip'),'cancel does not submit');
        """)
        test('Adjusting the trim reveals Export in its original footer', r"""
            q('#trim-start-bar').dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true,cancelable:true}));
            const button=q('#export-clip-button');check(polish.visible(button)&&!button.disabled,'trimmed export available');
            check(button.closest('.clip-editor-footer'),'Export stays in footer');
            check(!q('.clip-edit-actions #export-clip-button'),'no header duplicate');
        """)
        snap('replay-trimmed-wide')
        window.resize(640, 800);pump(400)
        test('Narrow Replay keeps trim and inline actions inside the page', r"""
            polish.fit();const footer=q('.clip-editor-footer'),button=q('#export-clip-button');
            check(polish.visible(button)&&button.closest('.clip-editor-footer')===footer,'narrow Export retained');
            for(const element of [button,...qa('.clip-edit-actions button')]){
                const r=element.getBoundingClientRect();check(r.left>=0&&r.right<=innerWidth+1,'action fits horizontally');
            }
            click('[data-action=reset-trim]');check(!polish.visible(q('#export-clip-button')),'reset hides whole-clip Export');
            check(bridge.errors.length===0,bridge.errors.join('; '));
            check(!bridge.calls.some(c=>['launch_game','end_session','restart_redunar','export_replay_clip'].includes(c.command)),'no session, restart or export side effects');
        """)
        snap('replay-whole-clip-narrow')
        (ARTIFACTS / 'ui-polish-checks.json').write_text(json.dumps(checks, indent=2)+'\n')
        print(f'PASS: {len(checks)} UI polish checks. Screenshots: {ARTIFACTS}')
    except Exception:
        # Keep the first failing production state reviewable, including partial passes.
        (ARTIFACTS / 'ui-polish-partial-checks.json').write_text(json.dumps(checks, indent=2)+'\n')
        diagnostic = js('return JSON.stringify({events:window.polish?.inputEvents,errors:window.bridge?.errors,active:document.activeElement?.outerHTML.slice(0,300)});')
        (ARTIFACTS / 'ui-polish-diagnostic.json').write_text(diagnostic+'\n')
        print('Failure diagnostic: '+diagnostic, flush=True)
        snap('ui-polish-failure')
        raise
    finally:
        harness.Handler.do_GET = original_get
        if display:
            x11.XCloseDisplay(display)
        harness.close()
