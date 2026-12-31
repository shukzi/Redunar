"""Check restored native wheel response with real input on an explicitly private X display."""
import ctypes
import os

if os.environ.get('REDUNAR_PRIVATE_DESKTOP_FIXTURE') != '1':
    raise SystemExit('Run under xvfb-run with REDUNAR_PRIVATE_DESKTOP_FIXTURE=1')

# Native input is sent to DISPLAY; do not let GTK select the host Wayland socket.
os.environ['GDK_BACKEND']='x11'

from webview_fixture import WebviewFixture, NATIVE
import json

with WebviewFixture(__file__) as harness:
    ARTIFACTS = harness.artifacts
    Gtk = harness.Gtk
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

    extra="""
    bridge.idle=true;bridge.automaticUpdates=false;
    window.appWheelListeners=0;
    const addListener=EventTarget.prototype.addEventListener;
    EventTarget.prototype.addEventListener=function(type,...args){
      if(type==='wheel')appWheelListeners++;
      return addListener.call(this,type,...args);
    };
    """
    manager.add_script(WebKit2.UserScript.new(extra,WebKit2.UserContentInjectedFrames.TOP_FRAME,WebKit2.UserScriptInjectionTime.START,None,None))
    x11=ctypes.CDLL('libX11.so.6');xtest=ctypes.CDLL('libXtst.so.6')
    x11.XOpenDisplay.argtypes=[ctypes.c_char_p];x11.XOpenDisplay.restype=ctypes.c_void_p
    x11.XFlush.argtypes=[ctypes.c_void_p];x11.XCloseDisplay.argtypes=[ctypes.c_void_p]
    xtest.XTestFakeMotionEvent.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_ulong]
    xtest.XTestFakeButtonEvent.argtypes=[ctypes.c_void_p,ctypes.c_uint,ctypes.c_int,ctypes.c_ulong]
    display=x11.XOpenDisplay(None)
    if not display:
        raise RuntimeError('Private X display unavailable')

    def wheel(button):
        for pressed in (1,0):
            assert xtest.XTestFakeButtonEvent(display,button,pressed,0)
        x11.XFlush(display)

    gtk_settings=Gtk.Settings.get_default()
    original_animations=gtk_settings.get_property('gtk-enable-animations')
    gtk_settings.set_property('gtk-enable-animations',True)
    try:
        assert view.get_settings().get_enable_smooth_scrolling()
        view.load_uri(f'http://127.0.0.1:{server.server_port}/#overview')
        wait_for("typeof qa==='function'&&qa('.recent-thumbnail img').length===3&&!matchMedia('(prefers-reduced-motion: reduce)').matches")
        test('The production UI registers no wheel interception',"check(appWheelListeners===0,'wheel listeners: '+appWheelListeners);")
        js("""
        window.root=q('.window-content');window.positions=[];
        // Keep five native notches inside the test scroll range. A smaller
        // viewport would also change WebKit's native distance per notch.
        const spacer=document.createElement('div');spacer.style.height='200px';
        spacer.setAttribute('aria-hidden','true');root.append(spacer);
        window.extent=root.scrollHeight;
        check(root.scrollHeight-root.clientHeight>=495,'five-notch scroll range available');
        root.addEventListener('scroll',()=>positions.push(root.scrollTop),{passive:true});
        window.frameRequests=0;window.lastRequest=performance.now();
        const originalFrame=window.requestAnimationFrame.bind(window);
        window.requestAnimationFrame=callback=>{frameRequests++;lastRequest=performance.now();return originalFrame(callback);};
        window.syntheticWheel=(target,values={})=>{
          const event=new WheelEvent('wheel',{deltaY:99,deltaMode:0,bubbles:true,cancelable:true,...values});
          Object.defineProperty(event,'wheelDeltaY',{value:values.legacy??-120});
          target.dispatchEvent(event);return event.defaultPrevented;
        };
        """)
        # Position the pointer and let startup and hover animations finish
        # before counting requests from real wheel input.
        assert xtest.XTestFakeMotionEvent(display,-1,1000,500,0)
        x11.XFlush(display)
        wait_for("performance.now()-lastRequest>=300&&!q('[data-moving]')")
        js('window.frameRequests=0')
        wheel(5);pump(500)
        test('A real native notch has intermediate positions and retains distance',"""
        check(positions.length>1,'native intermediate frames: '+JSON.stringify(positions));
        check(positions[0]>0&&positions[0]<99,'native smooth start');
        check(root.scrollTop===99,'native notch distance: '+root.scrollTop);
        check(root.scrollHeight===extent,'page extent stable');positions=[];
        """)
        wheel(4);pump(500)
        test('Native reverse input returns to the top',"check(positions.length>1,'reverse intermediate frames');check(root.scrollTop===0,'reverse distance');positions=[];")
        for _ in range(5):
            wheel(5);pump(25)
        pump(500)
        test('Native bursts retain wheel distance',"check(root.scrollTop===495,'burst distance: '+root.scrollTop);window.settledPositions=positions.length;")
        pump(300)
        test('Native scrolling adds no JavaScript animation loop',"check(frameRequests===0,'unexpected RAF callbacks: '+frameRequests);check(positions.length===settledPositions,'native scrolling has settled');")
        test('Coarse, fine, horizontal and modifier gestures remain native',"""
        for(const values of [{},{deltaY:2,legacy:-2},{deltaY:44.5},{deltaX:4},{ctrlKey:true},{shiftKey:true},{metaKey:true},{altKey:true}])
          check(!syntheticWheel(q('.recent-capture-grid'),values),'native gesture: '+JSON.stringify(values));
        const input=document.createElement('input');root.append(input);
        check(!syntheticWheel(input),'form control wheel retained');input.remove();
        const nested=document.createElement('div');nested.style.cssText='height:50px;overflow-y:auto';
        nested.innerHTML='<div style="height:300px">nested fixture</div>';root.append(nested);
        check(!syntheticWheel(nested.firstChild),'nested scroller retained');
        nested.scrollTop=250;check(!syntheticWheel(nested.firstChild),'nested boundary retained');nested.remove();
        """)
        gtk_settings.set_property('gtk-enable-animations',False)
        wait_for("matchMedia('(prefers-reduced-motion: reduce)').matches")
        test('Reduced motion keeps native event ownership',"check(!syntheticWheel(q('.recent-capture-grid')),'reduced-motion native handling');root.scrollTop=0;")
        # Exclude control updates caused by the reduced-motion preference change.
        js('window.lastRequest=performance.now()')
        wait_for("performance.now()-lastRequest>=300&&!q('[data-moving]')")
        js('window.frameRequests=0')
        wheel(5);pump(500)
        test('Native wheel input works with reduced motion',"check(root.scrollTop===99,'native distance');check(frameRequests===0,'no JS animation');")
        test('Wheel gestures add no interception',"check(appWheelListeners===0,'wheel listeners: '+appWheelListeners);")
        gtk_settings.set_property('gtk-enable-animations',True)
        wait_for("!matchMedia('(prefers-reduced-motion: reduce)').matches")
        route('global');pump(250)
        test('Navigation retains the new page starting position',"check(root.scrollTop===0,'new route starts at top');check(bridge.errors.length===0,bridge.errors.join('; '));")
        route('overview');pump(250)
        test('Wheel input leaves thumbnails and geometry intact',"check(qa('.recent-thumbnail img').length===3,'loaded thumbnails retained');check(root.scrollHeight===extent,'original page extent retained');")
        snap('overview-native-scroll-restored')
        (ARTIFACTS/'overview-wheel-checks.json').write_text(json.dumps(checks,indent=2)+'\n')
        print(f'PASS: {len(checks)} native wheel checks.')
    finally:
        gtk_settings.set_property('gtk-enable-animations',original_animations)
        x11.XCloseDisplay(display);harness.close()
