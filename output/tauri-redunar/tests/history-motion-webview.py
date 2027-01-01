"""History metric transitions, exact readings and graph cleanup in WebKit."""
import json

from webview_fixture import WebviewFixture


with WebviewFixture(__file__) as harness:
    js, test, wait_for = harness.js, harness.test, harness.wait_for
    pump, snap, route = harness.pump, harness.snap, harness.route
    settings = harness.Gtk.Settings.get_default()
    original = settings.get_property('gtk-enable-animations')
    settings.set_property('gtk-enable-animations', True)
    harness.add_script(r"""
      bridge.idle=true;
      bridge.automaticUpdates=false;
      window.graph=()=>q('.hp-chart');
      window.lines=()=>qa('.hp-chart > path[fill=none]');
      window.points=line=>line.getAttribute('d').slice(1).split('L').map(pair=>pair.split(' ').map(Number));
      window.areas=()=>qa('.hp-chart > path[fill^="url"]');
      window.metric=name=>q('[data-plot-metric="'+name+'"]');
      window.marker=()=>q('.hp-group i');
      window.aligned=name=>{
        const bar=marker().getBoundingClientRect(), button=metric(name).getBoundingClientRect();
        return bar.left>button.left&&bar.right<button.right&&Math.abs(bar.left+bar.width/2-button.left-button.width/2)<3 &&
          bar.width>button.width/2 && metric(name).getAttribute('aria-pressed')==='true';
      };
      window.readCount=()=>bridge.calls.filter(c=>c.command==='session_history').length;
      window.watchGraph=()=>{
        window.paints=0;
        window.writes=new MutationObserver(records=>{window.paints+=records.length});
        writes.observe(graph(),{subtree:true,attributes:true,childList:true,characterData:true});
      };
    """)

    def settle(name):
        wait_for(f"aligned('{name}')&&!marker().getAnimations().length")

    def refresh(record):
        js("bridge.historyFixture=[" + record + "];click('[data-action=reload-history]')")
        wait_for("q('[data-refresh-key=history]')?.dataset.refreshState==='success'&&"
                 "q('.hp-title h2')?.textContent===bridge.historyFixture[0].game")

    try:
        harness.view.load_uri(f'http://127.0.0.1:{harness.server.server_port}/#history')
        wait_for("typeof q==='function'&&lines().length&&matchMedia('(prefers-reduced-motion: no-preference)').matches")
        settle('fps')
        test('History starts with the complete recorded trace and a bounded fill', """
          const samples=points(lines()[0]);
          check(samples.length===96&&samples.every(([x,y],i)=>Number.isFinite(y)&&(!i||samples[i-1][0]<x)),'ordered observations');
          check(areas().length===1&&areas()[0].getAttribute('d').startsWith(lines()[0].getAttribute('d')),'fill follows measurements');
          window.fpsPath=lines()[0].getAttribute('d');
          window.rail=q('.hp-sessions');
          window.search=q('#session-search');
          window.reads=readCount();
          window.originalGraph=graph();
          window.initialLeft=marker().getBoundingClientRect().left;
          const button=metric('frame-time');
          button.focus();
          button.click();
          check(document.activeElement===button,'metric focus retained');
          check(graph()===originalGraph&&q('.hp-sessions')===rail&&q('#session-search')===search,'surrounding controls retained');
          check(lines()[0].getAttribute('d')!==fpsPath&&points(lines()[0]).length===96,'frame times available immediately');
          check(marker().getAnimations().some(a=>a.transitionProperty==='left'),'selection marker travels');
        """)
        wait_for("marker().getBoundingClientRect().left>initialLeft+1&&!aligned('frame-time')")
        snap('history-motion-transition')
        settle('frame-time')
        test('Repeated selection keeps the same readings and stationary marker', """
          const path=lines()[0].getAttribute('d');
          metric('frame-time').click();
          check(lines()[0].getAttribute('d')===path&&!marker().getAnimations().length,'stable selection');
          for(const name of ['temperature','utilization','fps']) metric(name).click();
        """)
        settle('fps')
        test('Rapid switches restore exact geometry without leftover series', """
          check(lines().length===1&&lines()[0].getAttribute('d')===fpsPath,'exact FPS trace');
          check(areas().length===1&&!q('.hp-legend span'),'only FPS area remains');
          check(qa('[data-plot-metric][aria-pressed=true]').length===1,'one selected control');
          watchGraph();
        """)
        pump(2300)
        test('Runtime polling leaves the graph and journal idle', """
          check(graph()===originalGraph&&paints===0,'no idle graph writes');
          check(readCount()===reads,'no journal reload');
          writes.disconnect();
          metric('temperature').click();
          const slider=q('#session-time');
          slider.value='1200';
          slider.dispatchEvent(new Event('input',{bubbles:true}));
          check(lines().length===2&&!areas().length,'both sensors replace FPS fill');
          const cpu=points(lines()[0]);
          check(cpu.every(([,y])=>y===cpu[0][1]),'constant CPU level');
          check(q('.hp-now div:nth-child(3) b').textContent==='61 °C / 32%','exact CPU reading');
          check(q('.hp-now div:nth-child(4) b').textContent==='67 °C / 81%','exact GPU reading');
          check(Math.abs(Number(slider.value)-63*1800/95)<.001,'slider snapped to a recorded time');
          check(q('.hp-pin').getAttribute('aria-pressed')==='true','drag pins the time');
          window.sensorPaths=lines().map(line=>line.getAttribute('d'));
        """)
        settle('temperature')
        snap('history-motion-ready')
        test('Hover, pin, keyboard and scroll preserve the recorded traces', """
          const svg=graph(), slider=q('#session-time'), saved=slider.value;
          const x=svg.getBoundingClientRect().left+points(lines()[0])[20][0];
          const hover=()=>svg.dispatchEvent(new PointerEvent('pointermove',{clientX:x,pointerType:'mouse'}));
          hover();
          check(slider.value===saved,'pin protects inspection');
          slider.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
          hover();
          check(Math.abs(Number(slider.value)-20*1800/95)<.001,'hover inspects a sample');
          svg.dispatchEvent(new PointerEvent('pointerleave'));
          check(slider.value===saved,'leaving restores previous selection');
          svg.dispatchEvent(new MouseEvent('click',{clientX:x,bubbles:true}));
          check(document.activeElement===slider,'plot transfers keyboard focus');
          slider.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true,cancelable:true}));
          check(Math.abs(Number(slider.value)-21*1800/95)<.001,'next observation selected');
          q('.window-content').dispatchEvent(new Event('scroll'));
          check(lines().every((line,i)=>line.getAttribute('d')===sensorPaths[i]),'inspection changes only the cursor');
          window.oldGraph=graph();
          window.oldSlider=slider;
          metric('fps').click();
          watchGraph();
        """)
        route('global')
        test('Navigation detaches graph input and stops pending work', """
          check(!oldGraph.isConnected,'graph detached');
          oldSlider.dispatchEvent(new Event('input',{bubbles:true}));
          document.body.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}));
        """)
        pump(350)
        test('Detached graph receives no more writes', "check(paints===0,'no updates after disposal');writes.disconnect();")
        route('history')
        settle('fps')
        test('Comparison adds a same-game trace and preserves pinned time', """
          const select=q('#session-peer'), slider=q('#session-time');
          check(select.options.length===2,'only one other session for this game');
          window.pinnedTime=slider.value;
          select.nextElementSibling.click();
          const menu=document.getElementById(select.nextElementSibling.getAttribute('aria-controls'));
          check(menu.children.length===2,'shared menu matches available choices');
          menu.children[1].click();
          check(q('#session-peer').value==='1'&&lines().length===2,'both sessions drawn');
          check(q('#session-time').value===pinnedTime&&q('.hp-pin').getAttribute('aria-pressed')==='true','pin retained');
          check(qa('.hp-now small').length===4&&qa('.hp-legend span').length===2,'comparison readings and key');
          check(q('.hp-stats em').textContent==='+1 FPS','correct signed difference');
          metric('temperature').click();
          check(lines().length===4&&lines().filter(line=>line.hasAttribute('stroke-dasharray')).length===2,'distinct comparison sensors');
        """)
        settle('temperature')
        snap('history-motion-comparison')
        refresh("""{id:20,started_unix:1789300000,game:'Gaps and isolated readings',duration_seconds:12,
          timeline:[0,3,9,12].map((elapsed_seconds,i)=>({elapsed_seconds,fps:60,frame_time_ms:10,
            cpu_temperature_celsius:i===1?null:70,gpu_temperature_celsius:i===2?80:null}))}""")
        test('Missing observations split the trace and retain isolated readings', """
          check(qa('.hp-chart > circle').length===2,'isolated CPU and GPU samples');
          check(lines().length===1&&points(lines()[0]).length===2,'only adjacent valid readings joined');
          const slider=q('#session-time');
          slider.value='3';slider.dispatchEvent(new Event('input',{bubbles:true}));
          check(!q('.hp-chart g circle')&&!q('.hp-chart g rect'),'no cursor value in the gap');
          check(qa('.hp-now b').slice(2).every(el=>el.textContent==='— / —'),'missing hardware remains missing');
        """)
        refresh("""{id:22,started_unix:1789300000,game:'Partial sensor coverage',duration_seconds:95,
          timeline:Array.from({length:96},(_,elapsed_seconds)=>({elapsed_seconds,fps:60+elapsed_seconds%8,
            frame_time_ms:10+elapsed_seconds%4,cpu_temperature_celsius:elapsed_seconds<3?null:65+elapsed_seconds%5,
            gpu_temperature_celsius:elapsed_seconds<5||elapsed_seconds===40?null:72+elapsed_seconds%4,
            cpu_utilization_percent:elapsed_seconds<2?null:30+elapsed_seconds%9,
            gpu_utilization_percent:elapsed_seconds<4?null:70+elapsed_seconds%6}))}""")
        lengths = {'fps':[96], 'frame-time':[96], 'temperature':[93,35,55], 'utilization':[94,92]}
        for source in lengths:
            js(f"metric('{source}').click()")
            settle(source)
            for target, expected in lengths.items():
                if target == source:
                    continue
                test(f'Partial coverage switches from {source} to {target}', f"""
                  const before=lines()[0].getAttribute('d');
                  metric('{target}').click();
                  check(lines()[0].getAttribute('d')!==before,'trace changes immediately');
                  check(JSON.stringify(lines().map(line=>points(line).length))==='{json.dumps(expected, separators=(',', ':'))}','all valid segments retained');
                  check(areas().length==={int(len(expected)==1)},'fill only for single series');
                  check(marker().getAnimations().length>0,'marker transition started');
                """)
                settle(target)
                if source == 'frame-time' and target == 'temperature':
                    snap('history-motion-partial-temperature')
                js(f"metric('{source}').click()")
                settle(source)
        refresh("""{id:21,started_unix:1789300000,game:'Dense history',duration_seconds:7200,
          timeline:Array.from({length:7200},(_,elapsed_seconds)=>({elapsed_seconds,fps:elapsed_seconds===3721?10:60,
            frame_time_ms:10,cpu_temperature_celsius:elapsed_seconds===6000?95:70,gpu_temperature_celsius:75}))}""")
        js("metric('fps').click()")
        settle('fps')
        test('Dense switches preserve every spike without animating thousands of points', """
          const fps=points(lines()[0]);
          check(fps.length===7200&&fps[3721][1]>fps[3720][1],'frame drop retained');
          metric('temperature').click();
          const cpu=points(lines()[0]);
          check(cpu.length===7200&&points(lines()[1]).length===7200,'all readings available immediately');
          check(cpu[6000][1]<cpu[5999][1],'recorded spike retained');
          watchGraph();
        """)
        settle('temperature')
        snap('history-motion-dense')
        pump(600)
        test('Dense plots remain stationary during and after marker motion', """
          check(paints===0,'no per-frame trace rewrites');
          writes.disconnect();
          check(bridge.errors.length===0,bridge.errors.join('; '));
        """)
        # Changing the preference also settles an already mounted selection.
        js("window.densePaths=lines().map(line=>line.getAttribute('d'))")
        settings.set_property('gtk-enable-animations', False)
        wait_for("matchMedia('(prefers-reduced-motion: reduce)').matches")
        js("metric('fps').click()")
        settle('fps')
        test('Reduced motion switches metrics without intermediate positions', """
          const expected=densePaths;
          metric('temperature').click();
          check(aligned('temperature')&&!marker().getAnimations().length,'marker jumps directly');
          check(lines().length===2&&lines().every((line,i)=>line.getAttribute('d')===expected[i]),'same exact sensor data');
          check(bridge.errors.length===0,bridge.errors.join('; '));
        """)
        (harness.artifacts/'history-motion-checks.json').write_text(json.dumps(harness.checks, indent=2)+'\n')
        print(f'PASS: {len(harness.checks)} History motion checks.')
    finally:
        settings.set_property('gtk-enable-animations', original)
