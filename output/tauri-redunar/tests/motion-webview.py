"""Interaction motion and cancellation in production WebKit with private state.

Use --source-controls for only the current control modules, without a UI build.
"""
import base64
from functools import lru_cache
import sys
from webview_fixture import WebviewFixture, NATIVE
import json
import re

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

    # Change only this fixture process's GTK preference, never desktop settings.
    gtk_settings = Gtk.Settings.get_default()
    original_animations = gtk_settings.get_property('gtk-enable-animations')
    gtk_settings.set_property('gtk-enable-animations', True)
    extra = r"""
    bridge.idle=true;bridge.automaticUpdates=false;
    bridge.motionStarts=[];
    document.addEventListener('animationstart',event=>bridge.motionStarts.push(event.animationName));
    window.motion=(element,name)=>element.getAnimations().find(a=>a.animationName===name||a.id===name);
    window.editScale=value=>{const input=q('[data-global=scale]');input.value=value;input.dispatchEvent(new Event('input',{bubbles:true}));};
    window.key=(target,key)=>target.dispatchEvent(new KeyboardEvent('keydown',{key,bubbles:true,cancelable:true}));
    """
    manager.add_script(WebKit2.UserScript.new(extra,WebKit2.UserContentInjectedFrames.TOP_FRAME,WebKit2.UserScriptInjectionTime.START,None,None))

    def source_control_checks():
        """Exercise the current control modules without rebuilding or trusting ui/dist."""
        @lru_cache(None)
        def module_url(name):
            source = (NATIVE/'ui'/name).read_text()
            if name.endswith('.json'):
                source = 'export default '+source+';'
            else:
                # Resolve the source control graph, including its JSON artwork,
                # without depending on a potentially stale production bundle.
                source = re.sub(r"from (['\"])\./([^'\"]+)\1(?: with \{type:'json'\})?",
                                lambda match: 'from '+json.dumps(module_url(match[2])), source)
            return 'data:text/javascript;base64,' + base64.b64encode(source.encode()).decode()
        styles = '\n'.join((NATIVE/'ui'/name).read_text() for name in
                           ['app.css', 'controls.css', 'precision-selects.css', 'workspace-motion.css', 'workspace-polish.css', 'shared-controls.css'])
        html = '''<!doctype html><html data-page="global"><head><style>''' + styles + '''
          body { padding:32px; } .tabbar { margin-bottom:24px; }
          #dirty[hidden] { display:none; } #dirty { margin-left:12px; }
          </style></head><body>
          <div class="tabbar"><button data-global-tab="overlay" class="active">Overlay<span id="dirty" hidden>●</span></button><button data-global-tab="replay">Replay</button></div>
          <div class="clip-collection"><button data-clip-scope="all" aria-pressed="true">All</button><button data-clip-scope="favorites">Favorites</button></div>
          <button id="unrelated">Unrelated action</button>
          <select id="source-select" aria-label="Source control">''' + ''.join(
              f'<option value="{n}">Option {n}</option>' for n in range(10)) + '''</select>
          <select id="short-select" aria-label="Short control"><option>One</option><option>Two</option></select>
          <script>window.presentationFrames=0;const originalRaf=requestAnimationFrame;
          window.requestAnimationFrame=callback=>{presentationFrames++;return originalRaf.call(window,callback);};</script>
          <script type="module">
          import {enhancePrecisionSelects} from "''' + module_url('precision-selects.js') + '''";
          import {refreshWorkspacePresentation} from "''' + module_url('workspace-presentation.mjs') + '''";
          enhancePrecisionSelects();refreshWorkspacePresentation();window.refreshSourcePresentation=refreshWorkspacePresentation;window.sourceControlsReady=true;
          document.addEventListener('click',event=>{
           const tab=event.target.closest('.tabbar>button');
           if(tab)for(const button of document.querySelectorAll('.tabbar>button'))button.classList.toggle('active',button===tab);
          });
          </script></body></html>'''
        # A distinct document URI makes the later /#global load a full navigation.
        # Using / here lets WebKit treat it as a fragment change and retain this DOM.
        view.load_html(html, f'http://127.0.0.1:{server.server_port}/__source-controls')
        wait_for('window.sourceControlsReady')
        test('Retained highlights stay mounted when a fallback group label changes', "const group=document.createElement('div');group.className='tabbar';group.innerHTML='<button class=active>First</button><button>Second</button>';document.body.append(group);refreshSourcePresentation();const plate=group.querySelector('.selection-indicator');group.lastElementChild.previousElementSibling.textContent='Second changed';refreshSourcePresentation();check(plate.isConnected&&plate.parentElement===group,'rekey retains the visible plate');check(group.querySelectorAll('.selection-indicator').length===1,'one mounted highlight');group.remove();refreshSourcePresentation();")
        js("window.movingGroup=document.createElement('div');movingGroup.className='tabbar';movingGroup.innerHTML='<button class=active>First</button><button>Second</button>';document.body.append(movingGroup);refreshSourcePresentation();movingGroup.children[0].classList.remove('active');movingGroup.children[1].classList.add('active');refreshSourcePresentation();movingGroup.children[1].textContent='Second changed';refreshSourcePresentation();")
        pump(1100)
        test('Moving highlights keep position and bounds in the same paint path', "const plate=movingGroup.querySelector('.selection-indicator');check(plate.style.transform==='none','position does not use a separately composited transform');check(plate.style.left.endsWith('px')&&plate.style.top.endsWith('px'),'position has explicit paint bounds');check(getComputedStyle(plate).willChange==='auto','no transform-only moving layer');")
        test('Rekeyed highlights finish their animation and release the moving layer', "const plate=movingGroup.querySelector('.selection-indicator');check(plate&&!plate.hasAttribute('data-moving'),'motion reaches rest after label change');const active=movingGroup.querySelector('button.active');check(Math.abs(plate.getBoundingClientRect().x-active.getBoundingClientRect().x)<1,'highlight settles on active tab');movingGroup.remove();refreshSourcePresentation();")
        test('Game tab dirty markers do not replace their mounted highlight', "const group=document.createElement('div');group.className='tabbar';group.innerHTML='<button data-game-settings-tab=overlay class=active>Overlay</button><button data-game-settings-tab=replay>Replay</button>';document.body.append(group);refreshSourcePresentation();const plate=group.querySelector('.selection-indicator');group.firstElementChild.insertAdjacentHTML('beforeend',' <span>●</span>');refreshSourcePresentation();check(plate.isConnected&&group.querySelector('.selection-indicator')===plate,'stable profile tab identity');group.remove();refreshSourcePresentation();")
        pump(300)
        js("window.initialFrames=presentationFrames;click('#unrelated');click('#source-select+.precision-select-trigger');")
        pump(250)
        test('Source unrelated actions and dropdown opening do not schedule indicator frames', "check(presentationFrames===initialFrames,'unrelated click refreshed indicators');check(q('.precision-select-menu.precision-select-scrolls'),'long menu overflow detected');window.trigger=q('#source-select+.precision-select-trigger');window.pageTop=document.scrollingElement.scrollTop;key(trigger,'End');")
        pump(120)
        test('Source highlight keeps the last option visible and its hover plate aligned', "const menu=q('.precision-select-menu'),item=menu.querySelector('.active'),box=item.getBoundingClientRect(),bounds=menu.getBoundingClientRect();check(menu.scrollTop>0&&box.top>=bounds.top&&box.bottom<=bounds.bottom+1,'keyboard scroll stays in popup');check(Math.abs(new DOMMatrix(getComputedStyle(menu,'::before').transform).m42-item.offsetTop)<2,'plate tracks option');check(document.scrollingElement.scrollTop===pageTop,'page did not scroll');key(trigger,'Enter');window.value=trigger.querySelector('.precision-select-value');window.feedback=value.getAnimations().find(a=>a.id==='control-value-commit');check(feedback&&feedback.effect.getTiming().duration===150,'bounded WAAPI commit');feedback.pause();")
        test('Source commits preserve selection, focus and immediate dismissal', "check(q('#source-select').value==='9'&&!q('.precision-select-menu'),'selected value committed');check(document.activeElement===trigger,'focus restored');trigger.click();key(trigger,'Home');key(trigger,'Enter');check(feedback.playState==='idle','previous feedback cancelled');check(value.getAnimations().filter(a=>a.id==='control-value-commit').length===1,'only latest feedback retained');")
        pump(250)
        test('Source feedback finishes without retained transforms or animations', "check(!value.getAnimations().length&&getComputedStyle(value).transform==='none','feedback released');click('#short-select+.precision-select-trigger');check(!q('.precision-select-menu').classList.contains('precision-select-scrolls'),'short menu has no reserved gutter');key(q('#short-select+.precision-select-trigger'),'Escape');")
        js("window.initialFrames=presentationFrames;click('[data-global-tab=replay]');")
        pump(250)
        test('Source selection clicks still refresh the indicator', "check(presentationFrames>initialFrames,'selection click refreshed');const tab=q('.tabbar button.active'),line=q('.selection-indicator-tabs');check(Math.abs(tab.getBoundingClientRect().left-line.getBoundingClientRect().left)<2,'selection geometry current');q('#dirty').hidden=false;")
        pump(250)
        test('Source child resize refreshes geometry without a click', "const tab=q('.tabbar button.active'),line=q('.selection-indicator-tabs');check(Math.abs(tab.getBoundingClientRect().left-line.getBoundingClientRect().left)<2,'preceding dirty marker moves active underline');trigger.click();key(trigger,'End');key(trigger,'Enter');window.feedback=value.getAnimations().find(a=>a.id==='control-value-commit');feedback.pause();")
        gtk_settings.set_property('gtk-enable-animations', False)
        wait_for("matchMedia('(prefers-reduced-motion: reduce)').matches&&feedback.playState==='idle'")
        test('Source reduced-motion change cancels running commit feedback', "check(!value.getAnimations().length,'running commit cancelled');trigger.click();key(trigger,'Home');key(trigger,'Enter');check(q('#source-select').value==='0'&&!value.getAnimations().length,'reduced motion commits immediately');check(!q('.precision-select-menu')&&document.activeElement===trigger,'dismissal and focus preserved');check(!bridge.errors.length,bridge.errors.join('; '));window.initialFrames=presentationFrames;")
        pump(250)
        test('Source controls settle without recurring frame work', "check(presentationFrames===initialFrames,'no idle frame loop');")

    try:
        source_control_checks()
        if '--source-controls' in sys.argv:
            (ARTIFACTS/'source-control-checks.json').write_text(json.dumps(checks,indent=2)+'\n')
            print(f'PASS: {len(checks)} direct-source control checks (no frontend build).')
            raise SystemExit(0)
        gtk_settings.set_property('gtk-enable-animations', True)
        wait_for("matchMedia('(prefers-reduced-motion: no-preference)').matches")
        view.load_uri(f'http://127.0.0.1:{server.server_port}/#global')
        pump(500)
        wait_for("!window.sourceControlsReady&&q('[data-global=scale]')?.value==='100'&&matchMedia('(prefers-reduced-motion: no-preference)').matches")
        pump()
        test('Clean settings have no draft entry animation', "check(q('.settings-save-bar').hidden,'clean bar hidden');check(!motion(q('.settings-save-bar'),'save-bar-enter'),'no hidden animation');")
        test('First edit animates usable draft actions', "editScale('105');window.bar=q('.settings-save-bar');const a=motion(bar,'save-bar-enter');check(a,'entry exists');check(a.effect.getTiming().duration<=140,'bounded duration');check(!bar.hidden&&!q('[data-action=save-global]').disabled,'actions immediately usable');a.pause();a.currentTime=70;")
        snap('motion-save-bar-entry')
        js("motion(bar,'save-bar-enter').play()")
        pump(250)
        test('Finished entry releases transforms and layer hints', "check(!motion(bar,'save-bar-enter'),'finished animation removed');check(getComputedStyle(bar).transform==='none','no retained transform');check(getComputedStyle(bar).willChange==='auto','no persistent layer hint');window.entryCount=bridge.motionStarts.filter(n=>n==='save-bar-enter').length;window.pollCount=bridge.calls.filter(c=>c.command==='daemon_status').length;editScale('110');")
        pump(2300)
        test('Further edits and real polling do not restart entry', "check(bridge.calls.filter(c=>c.command==='daemon_status').length>pollCount,'polling ran');check(q('.settings-save-bar')===bar,'bar retained');check(bridge.motionStarts.filter(n=>n==='save-bar-enter').length===entryCount,'no repeat animation');check(!motion(bar,'save-bar-enter'),'no idle animation');")
        test('Glide reuses the active underline across settings pages', """
            window.tabLine=q('.global-tabs > .selection-indicator-line');
            const left=tabLine.getBoundingClientRect().left;
            click('[data-global-tab=replay]');
            check(q('.global-tabs > .selection-indicator-line')===tabLine,'same underline');
            check(tabLine.hasAttribute('data-moving')&&tabLine.getBoundingClientRect().left===left,'starts at the previous tab');
        """)
        wait_for("!tabLine.hasAttribute('data-moving')")
        test('Glide settles on the selected tab without a retained transform', """
            const active=q('.global-tabs button.active').getBoundingClientRect(),line=tabLine.getBoundingClientRect();
            check(Math.abs(active.left-line.left)<1&&Math.abs(active.width-line.width)<1,'underline follows selection');
            check(line.height===2&&getComputedStyle(tabLine).transform==='none','stationary marker');
            check(getComputedStyle(tabLine,'::before').height==='38px','graphite selection');
            check(getComputedStyle(tabLine,'::after').width==='22px','fixed accent width');
            check(getComputedStyle(q('.global-tabs button.active'),'::after').content==='none','no second underline');
        """)
        test('Tab renders retain the draft without replaying entry', "check(!q('.settings-save-bar').hidden,'draft retained');check(bridge.motionStarts.filter(n=>n==='save-bar-enter').length===entryCount,'render did not restart');bridge.conflict=true;click('[data-action=save-global]');")
        wait_for("q('#toast').textContent.includes('changed elsewhere')")
        test('Failed save retains immediately usable retry without entry', "check(!q('.settings-save-bar').hidden,'draft retained');check(!q('[data-action=save-global]').disabled,'retry enabled');check(!motion(q('.settings-save-bar'),'save-bar-enter'),'failure did not restart');bridge.conflict=false;click('[data-action=discard-global]');")
        test('Discard hides actions without a closing delay', "check(q('.settings-save-bar').hidden,'immediate hide');check(document.body.dataset.unsaved==='false','clearance restored');check(!q('.settings-save-bar').getAnimations().length,'no hidden animation');click('[data-global-tab=overlay]');editScale('105');check(motion(q('.settings-save-bar'),'save-bar-enter'),'new draft animates');click('[data-action=discard-global]');check(q('.settings-save-bar').hidden&&!q('.settings-save-bar').getAnimations().length,'interrupted entry removed');")
        route('library')
        test('Library icons stay still until a refresh starts', """
            const button=q('[data-refresh-key=catalog]'),icon=button.querySelector('svg');
            button.focus();
            check(!icon.getAnimations({subtree:true}).length,'no focus gesture');
            button.click();
        """)
        wait_for("q('[data-refresh-key=catalog][data-refresh-state=success]')")
        test('A completed refresh announces the result and finishes a single turn', """
            const button=q('[data-refresh-key=catalog]'),glyph=button.querySelector('.refresh-symbol .icon');
            const animation=motion(glyph,'refresh-turn');
            check(animation&&animation.effect.getTiming().duration===1000&&animation.effect.getTiming().iterations===1,'one-second turn');
            check(button.getAttribute('aria-label')==='Refresh library'&&!button.hasAttribute('aria-busy'),'stable accessible name');
            check(button.querySelector('[aria-live=polite]').textContent==='Library refreshed','read acknowledged');
        """)
        wait_for("!motion(q('[data-refresh-key=catalog] svg'),'refresh-turn')")
        test('Inherited game drafts get their own entry and immediate discard', "setGameField('overlay','Off');const b=q('.game-save-bar');check(motion(b,'save-bar-enter'),'game entry');check(!q('[data-action=save-game]').disabled,'save ready');click('[data-action=discard-game]');check(q('[data-action=reset-game]').disabled,'inheritance restored');check(q('.game-save-bar').hidden,'immediate game hide');")
        test('Dialogs fade without moving their positioning context', "click('.library-more summary');q('[data-action=add-game]').focus();click('[data-action=add-game]');const d=q('#dialog'),a=motion(d,'dialog-enter');check(a,'dialog entry');check(a.effect.getTiming().duration===170,'bounded dialog');check(document.activeElement===q('#dialog-title'),'neutral focus');check(getComputedStyle(d).transform==='none','fixed-menu context stable');q('#dialog [name=name]').value='Retained fixture draft';a.pause();a.currentTime=70;")
        snap('motion-dialog-entry')
        test('Dialog entry can be cancelled immediately with focus restored', "click('#dialog [data-close]');check(!q('#dialog').open,'closed now');check(!q('#dialog').getAnimations().length,'animation cancelled');check(document.activeElement===q('.library-more summary'),'invoker focus restored');click('.library-more summary');click('[data-action=add-game]');check(motion(q('#dialog'),'dialog-enter'),'reopen animates');")
        pump(260)
        test('Completed dialog is fully visible without a retained animation', "check(getComputedStyle(q('#dialog')).opacity==='1','readable final state');check(!q('#dialog').getAnimations().length,'dialog animation released');")
        snap('motion-dialog-ready')
        js("click('#dialog [data-close]')")
        route('overview')
        test('Dropdown entry preserves placement and keyboard ownership', "window.select=q('#save-duration');window.trigger=select.nextElementSibling;trigger.focus();key(trigger,'ArrowDown');const menu=q('.precision-select-menu'),a=motion(menu,'dropdown-open');check(a,'menu entry');check(a.effect.getTiming().duration===200,'menu entry takes 200 ms');check(document.activeElement===trigger,'keyboard focus retained');const r=trigger.getBoundingClientRect(),m=menu.getBoundingClientRect();check(m.left>=6&&m.right<=innerWidth-6,'menu fits horizontally');check(m.top>=r.bottom-2||m.bottom<=r.top+2,'menu placed outside trigger');check(m.top>=0&&m.bottom<=innerHeight,'menu fits vertically');a.pause();a.currentTime=0;check(parseFloat(getComputedStyle(menu).opacity)===0,'entry starts transparent');a.currentTime=100;")
        snap('motion-dropdown-entry')
        test('Keyboard selection commits during entry and removes the menu', "key(trigger,'End');key(trigger,'Enter');check(select.value==='900','selection committed');check(!q('.precision-select-menu'),'no delayed removal');check(document.activeElement===trigger,'focus retained');trigger.click();check(motion(q('.precision-select-menu'),'dropdown-open'),'new opening animates');key(trigger,'Escape');check(!q('.precision-select-menu'),'Escape releases input immediately');check(q('.precision-select-exit').inert&&motion(q('.precision-select-exit'),'dropdown-close'),'closing surface is inert and animates');check(trigger.getAttribute('aria-expanded')==='false','accessible state closed');")
        test('Scroll dismisses a dropdown even during entry', "trigger.click();check(q('.precision-select-menu'),'open');q('.window-content').dispatchEvent(new Event('scroll'));check(!q('[data-select-surface]'),'scroll clears active and closing surfaces');")
        route('replay')
        wait_for("q('.clip-filter-panel summary')?.getBoundingClientRect().height>0")
        test('Filters unfold at shared timing and rapid reversal preserves the latest choice', "window.filters=q('.clip-filter-panel');const summary=filters.querySelector('summary');summary.click();let a=filters.getAnimations()[0];check(a&&a.effect.getTiming().duration===220,'shared duration');a.pause();a.currentTime=100;summary.click();check(filters.querySelector('.clip-filter-fields').inert,'closing content cannot take focus');a=filters.getAnimations()[0];a.pause();a.currentTime=100;summary.click();filters.getAnimations()[0].finish();")
        pump(80)
        test('Settled filter details release temporary dimensions and remain usable', "check(filters.open&&!filters.getAnimations().length,'latest open state');check(filters.style.height===''&&filters.style.overflow==='','layout constraints released');check(!filters.querySelector('.clip-filter-fields').inert,'controls restored');")
        snap('motion-filters-open')
        test('External close cannot be undone by a stale unfolding completion', "filters.querySelector('summary').click();filters.open=false;")
        pump(300)
        test('Externally closed Filters remain closed', "check(!filters.open&&!filters.getAnimations().length,'no late reopening');")
        js("window.compressionHeader=q('.clip-title-tools');window.compressionHeight=compressionHeader.getBoundingClientRect().height;check(!q('.clip-action-menu'),'no clip overflow menu');click('.clip-edit-actions [data-action=compress-selected-clip]')")
        wait_for("q('#trim-export-form')")
        test('Direct compression opens without a menu or editor reflow', "check(compressionHeader.getBoundingClientRect().height===compressionHeight,'header stays fixed');click('#dialog [data-close]');bridge.steamState={running:false,pending:[],saved:[[42,true]],error:null};bridge.steamSetup={available:true,app_id:42,configured:true,launch_options:'/usr/bin/redunar-steam-launch --app-id 42 -- %command%'};")
        route('library')
        wait_for("q('.game-more [data-action=manage-steam]:not([hidden])')")
        test('Game More folds when Steam management opens', """
            const more=q('.game-more');click('.game-more summary');
            check(more.querySelector(':scope>div').getAnimations().length,'floating Library content animates');
            click('.game-more [data-action=manage-steam]');
        """)
        wait_for("q('#manage-steam [data-steam-manual]:enabled')&&!q('.game-more').open")
        test('Steam management settles before manual removal', """
            check(!q('.game-more>div').getAnimations().length,'menu animation released');
            check(q('#manage-steam').dataset.operation==='remove','configured game offers removal');
            click('[data-steam-manual]');
        """)
        wait_for("q('#steam-launch-options')")
        test('Manual removal opens a stationary read-only command without changing Steam', """
            const command=q('#steam-launch-options');
            check(command.readOnly&&command.value===bridge.steamSetup.launch_options,'exact launch option');
            check(getComputedStyle(q('#dialog')).transform==='none','stable dialog');
            check(!bridge.calls.some(c=>['launch_game','change_steam_integration'].includes(c.command)),'no automatic changes');
        """)
        snap('motion-steam-open')
        js("click('#dialog-body [data-close]')")
        route('global')
        window.resize(640,720)
        pump()
        test('Narrow entry stays within the viewport', "editScale('105');const b=q('.settings-save-bar'),a=motion(b,'save-bar-enter');a.pause();a.currentTime=70;const r=b.getBoundingClientRect();check(r.left>=0&&r.right<=innerWidth&&r.bottom<=innerHeight,'bar fits');check(document.documentElement.scrollWidth<=innerWidth,'no horizontal overflow');")
        snap('motion-save-bar-narrow')
        js("click('[data-action=discard-global]')")
        gtk_settings.set_property('gtk-enable-animations', False)
        # Evaluate the production stylesheet afresh under the reduced preference.
        view.reload();pump(500)
        wait_for("q('[data-global=scale]')?.value==='100'&&matchMedia('(prefers-reduced-motion: reduce)').matches")
        test('Reduced motion places the underline immediately', """
            click('[data-global-tab=metrics]');
            const line=q('.global-tabs > .selection-indicator-line');
            check(!line.hasAttribute('data-moving'),'no glide');
            check(Math.abs(line.getBoundingClientRect().left-q('[data-global-tab=metrics]').getBoundingClientRect().left)<1,'new position');
            click('[data-global-tab=overlay]');
        """)
        test('Reduced motion keeps draft actions immediate and stationary', "editScale('105');const b=q('.settings-save-bar');check(!b.hidden&&!q('[data-action=save-global]').disabled,'actions ready');check(!b.getAnimations().length&&getComputedStyle(b).transform==='none','no bar motion: '+JSON.stringify({name:getComputedStyle(b).animationName,transform:getComputedStyle(b).transform,animations:b.getAnimations().map(a=>({name:a.animationName,state:a.playState}))}));click('[data-action=discard-global]');")
        route('overview')
        test('Reduced motion dropdowns release immediately', "const trigger=q('#save-duration').nextElementSibling;trigger.click();check(!q('.precision-select-menu').getAnimations().length,'no dropdown motion');key(trigger,'Escape');check(!q('[data-select-surface]'),'no retained surface');")
        route('library')
        wait_for("q('.game-cover-actions > [data-action=manage-steam]:not([hidden])')")
        js("click('.game-cover-actions > [data-action=manage-steam]')")
        wait_for("q('#manage-steam [data-steam-manual]:enabled')")
        test('Reduced motion Steam management opens and closes immediately', """
            check(q('#dialog').open&&!q('#dialog').getAnimations().length,'no Steam dialog animation');
            click('#dialog .dialog-close');
            check(!q('#dialog').open,'closed immediately');
        """)
        test('Reduced motion dialogs retain opening focus and cancellation', "click('.library-more summary');q('[data-action=add-game]').focus();click('[data-action=add-game]');check(q('#dialog').open&&!q('#dialog').getAnimations().length,'no dialog motion');check(document.activeElement===q('#dialog-title'),'neutral focus');click('#dialog [data-close]');check(document.activeElement===q('.library-more summary'),'focus restored');check(bridge.errors.length===0,bridge.errors.join('; '));")
        route('replay')
        wait_for("q('.clip-filter-panel[data-wide]')")
        test('A wide clip rail shows both filters without a disclosure', """
            const details=q('.clip-filter-panel');
            check(details.open&&!details.querySelector('summary').getClientRects().length,'wide filters exposed');
            const fields=qa('.clip-filter-fields .precision-select-trigger');
            check(fields.length===2&&fields.every(field=>field.offsetWidth>0),'both filters visible');
            check(!details.getAnimations().length,'no expansion animation');
        """)
        window.resize(1280,900)
        wait_for("q('.clip-filter-panel summary')?.getBoundingClientRect().height>0")
        test('Reduced motion Filters open and close without delayed state', "const details=q('.clip-filter-panel');details.querySelector('summary').click();check(details.open&&!details.getAnimations().length,'immediate open');details.querySelector('summary').click();check(!details.open&&!details.getAnimations().length,'immediate close');")
        test('Reduced motion export busy feedback is a stationary labelled spinner', "const button=document.createElement('button');button.innerHTML='<span class=\"clip-export-spinner\"></span>Exporting…';document.body.append(button);check(!button.querySelector('span').getAnimations().length,'no spinner rotation');check(getComputedStyle(button.querySelector('span')).animationName==='none','stationary spinner');button.remove();")
        pump(300)
        test('Settled workspace has no interaction animation work', "check(!bridge.errors.length,bridge.errors.join('; '));check(!document.getAnimations().some(a=>['dialog-enter','dropdown-open','dropdown-close','save-bar-enter'].includes(a.animationName||a.id)),'no residual interaction animation');")
        (ARTIFACTS/'motion-checks.json').write_text(json.dumps(checks,indent=2)+'\n')
        print(f'PASS: {len(checks)} motion checks. Screenshots: {ARTIFACTS}')
    finally:
        gtk_settings.set_property('gtk-enable-animations', original_animations)
        harness.close()
