"""Expanded overlay settings in the production UI with isolated native responses."""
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
    extra="bridge.idle=true;bridge.startupUpdateAvailable=false;bridge.automaticUpdates=false;"
    manager.add_script(WebKit2.UserScript.new(extra,WebKit2.UserContentInjectedFrames.TOP_FRAME,WebKit2.UserScriptInjectionTime.START,None,None))
    try:
        view.load_uri(f'http://127.0.0.1:{server.server_port}/#global');pump(1200)
        test('Default remains Compact',"check(q('#hud').dataset.preset==='Compact','Compact selected');check(qa('.hud-telemetry-row').length===6,'six default metrics');")
        test('Spacing-only draft marks the tab and save owner',"const spacing=q('[data-global=edgeSpacing]');spacing.value=24;spacing.dispatchEvent(new Event('input',{bubbles:true}));check(q('[data-global-tab=overlay][data-unsaved]'),'overlay tab marked');check(!q('.settings-save-bar').hidden&&!q('[data-action=save-global]').disabled,'save enabled');check(q('#global-save-feedback').textContent.includes('Overlay appearance'),'scope named');")
        snap('spacing-changed')
        test('Reverting spacing clears its tab and save actions',"const spacing=q('[data-global=edgeSpacing]');spacing.value=12;spacing.dispatchEvent(new Event('input',{bubbles:true}));check(!q('[data-global-tab=overlay][data-unsaved]'),'tab clean');check(q('.settings-save-bar').hidden,'no draft actions');")
        js("const spacing=q('[data-global=edgeSpacing]');spacing.value=24;spacing.dispatchEvent(new Event('input',{bubbles:true}));click('[data-action=save-global]');")
        wait_for("q('.settings-save-bar').hidden")
        test('Saved spacing becomes the discard baseline',"check(bridge.calls.findLast(c=>c.command==='save_global_settings').args.input.edgeSpacing===24,'spacing saved');const spacing=q('[data-global=edgeSpacing]');spacing.value=36;spacing.dispatchEvent(new Event('input',{bubbles:true}));click('[data-action=discard-global]');check(q('[data-global=edgeSpacing]').value==='24','saved spacing restored');check(!q('[data-global-tab=overlay][data-unsaved]'),'discard clears tab');")
        snap('default')
        js("click('[data-global-tab=metrics]')")
        wait_for("q('.global-tabs .selection-indicator-line:not([data-moving])')")
        test('Metrics opens with the Compact selection and its own controls', """
            const tab=q('[data-global-tab=metrics][aria-pressed=true]').getBoundingClientRect();
            const line=q('.global-tabs .selection-indicator-line').getBoundingClientRect();
            check(Math.abs(tab.left-line.left)<1&&Math.abs(tab.right-line.right)<1,'underline reached Metrics');
            check(q('button[data-preset=Compact][aria-pressed=true]'),'Compact selected');
            check(q('[data-global=captureMetrics]')&&!q('[data-global=edgeSpacing]'),'metrics controls only');
            click('button[data-preset=Detailed]');
            check(q('[data-global-tab=metrics][data-unsaved]')&&!q('[data-global-tab=overlay][data-unsaved]'),'only Metrics marked');
        """)
        wait_for("q('.preset-switcher .selection-indicator:not([data-moving])')")
        test('Detailed selects the eight requested metrics without a graph',"check(qa('[data-metric]').length===17,'seventeen choices');check(qa('[data-metric]:checked').length===8,'Detailed selection');check(qa('.hud-telemetry-row').length===8,'Detailed preview rows');check(!q('#hud canvas')&&!q('#hud svg'),'no graph');check(!q('.settings-save-bar').hidden,'draft actions');check(q('[data-metric=RAM]').closest('.metric-group').getAttribute('aria-label')==='Hardware metrics','RAM belongs to hardware');")
        test('Metric groups use balanced columns',"const rows=qa('[aria-label=\"Hardware metrics\"] .metric-toggle-row');check(rows.length===12,'all hardware choices');check(Math.abs(rows[0].getBoundingClientRect().top-rows[1].getBoundingClientRect().top)<2,'CPU and GPU align');check(rows[1].getBoundingClientRect().left>rows[0].getBoundingClientRect().right,'two columns');")
        js("q('[aria-label=\"Hardware metrics\"]').scrollIntoView({block:'center'})");pump(200)
        snap('detailed')
        js("click('button[data-preset=Custom]');q('[data-metric=\"CPU power\"]').click()");pump(200)
        test('Custom selection and concise labels work',"check(qa('[data-metric]:checked').length===7,'one deselected');check(qa('.metric-description').length===1,'only API has a description');check(q('[data-metric=CPU]').getAttribute('aria-label')==='CPU load','CPU load label');check(q('[data-metric=GPU]').getAttribute('aria-label')==='GPU load','GPU load label');check(q('[data-metric=\"Graphics API\"]').closest('label').textContent.includes('DirectX'),'API explanation');click('[data-action=discard-global]');check(qa('.hud-telemetry-row').length===6,'discard restores Compact');check(q('.settings-save-bar').hidden,'clean after discard');")
        js("click('button[data-preset=Detailed]');click('[data-action=save-global]')");pump(400)
        test('Saved Detailed retains the requested selection',"const saved=bridge.calls.findLast(c=>c.command==='save_global_settings').args.input;check(saved.preset==='Detailed','Detailed saved');check(qa('[data-metric]:checked').length===8,'saved Detailed selection');check(saved.metrics.join(',')==='FPS','remembered custom choice retained');check(q('.settings-save-bar').hidden,'clean saved state');click('[data-global-tab=overlay]');click('[data-layout=Ribbon]');")
        pump(200);snap('ribbon')
        test('Ribbon preview fits the preview area',"const h=q('#hud').getBoundingClientRect(),s=q('.overlay-scene').getBoundingClientRect();check(h.right<=s.right+1&&h.left>=s.left-1,'ribbon fits');click('[data-action=discard-global]');")
        test('Position offers all four corners', """
            const group=q('[data-global=position]').closest('.choice-switcher');
            const choices=[...group.querySelectorAll('button')];
            check(choices.length===4&&choices.every(b=>b.offsetWidth&&!b.disabled),'four visible choices');
            choices.find(item=>item.textContent==='Bottom right').click();
        """)
        wait_for("q('[data-choice-group=Position] .selection-indicator:not([data-moving])')")
        test('Changing position retains Detailed metrics', """
            const chosen=q('[data-choice-group=Position] [aria-pressed=true]');
            check(chosen.textContent==='Bottom right'&&q('#hud').dataset.position==='Bottom right','position changed');
            check(qa('.hud-telemetry-row').length===8,'metrics retained');
            click('[data-action=discard-global]');
            check(q('[data-global=position]').value==='Top left','saved position restored');
        """)
        js("click('[data-global-tab=replay]')");pump(200);snap('replay-reference')
        test('No runtime script errors',"check(bridge.errors.length===0,bridge.errors.join('; '));")
        (ARTIFACTS/'checks.json').write_text(json.dumps(checks,indent=2))
        print(json.dumps(checks,indent=2))
    finally:
        harness.close()
