"""Exercise automatic and custom export names in the built production UI.

Media and native responses are synthetic and use only private fixture state.
"""
import base64
import json
import subprocess
from webview_fixture import WebviewFixture

with WebviewFixture(__file__) as harness:
    media = harness.artifacts/'source.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                    'testsrc2=s=160x90:r=10:d=6', '-c:v', 'libx264', '-preset',
                    'ultrafast', '-threads', '1', '-pix_fmt', 'yuv420p',
                    '-movflags', '+faststart', str(media)], check=True)
    media_url = 'data:video/mp4;base64,'+base64.b64encode(media.read_bytes()).decode()
    extra = r"""
    bridge.idle=true;bridge.automaticUpdates=false;bridge.startupUpdateAvailable=false;
    bridge.nextNumber=4;bridge.failNext=true;bridge.exportRequests=[];
    bridge.sourceName='redunar-replay-arc-raiders-003.mp4';
    bridge.clips=[{file_name:bridge.sourceName,title:bridge.sourceName,bytes:600000,
                  modified_unix_ns:'3',game_name:'ARC Raiders'}];
    nativeHandlers.clip_playback_path=async()=>MEDIA;
    nativeHandlers.clip_metadata=async()=>({duration_seconds:6,width:160,height:90,fps:10});
    nativeHandlers.suggest_clip_export_name=async()=>`redunar-replay-arc-raiders-${String(bridge.nextNumber).padStart(3,'0')}`;
    nativeHandlers.clip_export_status=async()=>({phase:'Encoding',progress_thousandths:200,output_bytes:100});
    nativeHandlers.export_replay_clip=async args=>{
      bridge.exportRequests.push(structuredClone(args));
      if(bridge.failNext){bridge.failNext=false;bridge.nextNumber++;throw Error('Fixture encoding interrupted');}
      const stem=args.automaticName?`redunar-replay-arc-raiders-${String(bridge.nextNumber++).padStart(3,'0')}`:args.outputName;
      const name=stem+'.'+args.options.outputFormat;
      bridge.clips.push({file_name:name,title:name,bytes:500000,modified_unix_ns:String(bridge.clips.length+10),game_name:'ARC Raiders'});
      return {file_name:name,bytes:500000,duration_seconds:args.endSeconds-args.startSeconds,destination:'/fixture/Redunar Replays'};
    };
    """.replace('MEDIA', json.dumps(media_url))
    harness.add_script(extra)
    harness.window.resize(1280, 900)
    harness.view.load_uri(f'http://127.0.0.1:{harness.server.server_port}/#replay')
    harness.wait_for("typeof window.q==='function'&&q('#clip-video')?.readyState>=2")
    harness.js("q('#trim-end-bar').dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowLeft',bubbles:true}));click('[data-action=export]')")
    harness.wait_for("q('#export-filename')")
    harness.test('Trim exports start with the native next-number suggestion', "check(q('#export-filename').value==='redunar-replay-arc-raiders-004','native suggestion');check(q('#export-range').value==='selection','selected range retained')")
    harness.pump(250)
    harness.test('The settled dialog is opaque over decoded video', "const s=getComputedStyle(q('#dialog'));check(s.opacity==='1','settled opacity');check(s.backgroundColor.startsWith('rgb('),'opaque background')")
    harness.snap('automatic-name')
    harness.js("q('#trim-export-form').requestSubmit()")
    harness.wait_for("q('#dialog-title').textContent==='Export failed'")
    harness.test('Retry retains automatic naming and the selected range', "check(bridge.exportRequests[0].automaticName===true,'automatic argument');check(bridge.exportRequests[0].endSeconds<6,'trim request');check(q('#export-filename').value==='redunar-replay-arc-raiders-004','suggestion retained')")
    harness.pump(250)
    harness.snap('retry-name')
    harness.js("q('#trim-export-form').requestSubmit()")
    harness.wait_for("q('#dialog-title').textContent==='Clip exported'")
    harness.test('A stale suggestion can complete with a newly allocated name', "check(bridge.exportRequests[1].automaticName===true,'retry remains automatic');check(bridge.clips.some(c=>c.file_name==='redunar-replay-arc-raiders-005.mp4'),'fresh native allocation')")
    harness.js("click('#dialog [data-close]');click('[data-clip=\"redunar-replay-arc-raiders-003.mp4\"]')")
    harness.wait_for("q('#clip-video')?.readyState>=2")
    harness.js("q('#trim-end-bar').dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowLeft',bubbles:true}));click('[data-action=export]')")
    harness.wait_for("q('#export-filename')")
    harness.test('Another export of the original gets the next suggestion', "check(q('#export-filename').value==='redunar-replay-arc-raiders-006','no copy suffix or duplicate')")
    harness.js("q('#export-filename').value='best-moment';q('#export-filename').dispatchEvent(new Event('input',{bubbles:true}));bridge.failNext=true;q('#trim-export-form').requestSubmit()")
    harness.wait_for("q('#dialog-title').textContent==='Export failed'")
    harness.test('Custom names and Retry keep exact manual intent', "check(bridge.exportRequests.at(-1).automaticName===false,'manual argument');check(q('#export-filename').value==='best-moment','custom name retained')")
    harness.window.resize(800, 760);harness.pump(250)
    harness.test('The filename dialog fits a narrower window', "const d=q('#dialog');check(d.scrollWidth<=d.clientWidth,'no horizontal overflow')")
    harness.pump(250)
    harness.snap('custom-name-narrow')
    harness.js("q('#trim-export-form').requestSubmit()")
    harness.wait_for("q('#dialog-title').textContent==='Clip exported'")
    harness.test('A custom-name retry stays manual through native submission', "check(bridge.exportRequests.at(-1).automaticName===false,'retry manual');check(bridge.clips.some(c=>c.file_name==='best-moment.mp4'),'manual output');check(!bridge.unexpectedCommands.length,'no unexpected commands');check(!bridge.errors.length,'no script errors')")
    (harness.artifacts/'checks.json').write_text(json.dumps(harness.checks, indent=2)+'\n')
    print(f'PASS: {len(harness.checks)} clip-naming checks. Screenshots: {harness.artifacts}')
