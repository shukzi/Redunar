"""Steam setup in the production frontend with isolated client responses."""
import json
from webview_fixture import WebviewFixture

with WebviewFixture(__file__) as h:
    h.add_script("""
    bridge.idle=true; bridge.automaticUpdates=false;
    bridge.catalog=structuredClone(games);
    bridge.catalog[0].name='Elden Ring';
    for (const [id,name,app] of [['3','Stardew Valley',413150],['4','Counter-Strike 2',730],['5','Cyberpunk 2077',1091500]]){
     bridge.catalog.push({...games[0],id,name,steam_app_id:app});
    }
    bridge.catalog.push({...games[0],id:'7',name:'Flatpak game',executable:'/usr/bin/flatpak',native_steam:false,steam_app_id:333});
    bridge.steamState={running:true,pending:[{game:'5',app:1091500,enable:true}],saved:[[42,false],[413150,true],[730,null],[1091500,false]],error:null};
    bridge.discovered=[{candidate_id:'steam:42',name:'Elden Ring',source:'Steam',source_id:42,importable:true,launch_executable:'/usr/bin/steam'},
     {candidate_id:'steam:123',name:'New game',source:'Steam',source_id:123,importable:true,launch_executable:'/usr/bin/steam'}];
    window.openManager=()=>{click('.library-more summary');click('.library-more [data-action=manage-steam]')};
    window.edits=()=>bridge.calls.filter(c=>c.command==='change_steam_integration');
    """)
    h.view.load_uri(f'http://127.0.0.1:{h.server.server_port}/#library')
    h.pump(650)
    h.wait_for("q('.library-more')")
    h.wait_for("q('.game-more .steam-reminder')")
    h.js("click('.game-more summary')")
    h.pump(300)
    h.snap('game-menu')
    h.js("click('[data-action=steam-options]')")
    h.wait_for("q('#steam-options-form #steam-launch-options')")
    h.pump(300)
    h.snap('copy-options')
    h.test('The game shortcut offers a command without starting setup',"""
        check(q('#steam-launch-options').readOnly&&!edits().length,'read-only command');
        click('#steam-options-form [data-close]');
        bridge.steamState.saved[0][1]=true;window.dispatchEvent(new Event('focus'));
    """,300)
    h.test('The reminder clears after setup',"""
        check(!q('.steam-reminder')&&q('[data-action=steam-options]').hidden,'configured');
        bridge.steamState.saved[0][1]=false;window.dispatchEvent(new Event('focus'));
    """,300)
    h.test('Library keeps management in the actions menu',"""
        check(!q('#workspace .steam-setup-card'),'no permanent card');
        click('.library-more summary');check(q('.library-more').open,'menu opens');
    """,300)
    h.snap('library-actions')
    h.js("click('.library-more [data-action=manage-steam]')")
    h.wait_for("q('#manage-steam')")
    h.test('Bulk selection excludes custom and configured entries',"""
        click('[name=steamGame]:enabled');check(qa('[name=steamGame]:checked').length===1,'one eligible');
        check(q('[name=steamGame]:checked').value==='1','selected profile');
        check(q('[data-when=closed]').getAttribute('aria-pressed')==='true','default deferred');
    """)
    h.pump(300)
    h.snap('manage-steam')
    h.test('Changing operation clears the previous selection',"""
        click('[data-mode=remove]');check(!q('[name=steamGame]:checked'),'cleared');
        click('[name=steamGame]:enabled');check(q('[name=steamGame]:checked').value==='3','only configured');
        click('[data-mode=cancel]');click('[name=steamGame]');
        check(q('.steam-timing').hidden,'cancellation never restarts Steam');
        click('#manage-steam [type=submit]');
    """,250)
    h.test('Cancellation uses the queued identity',"""
        check(edits().length===1&&edits()[0].args.when==='cancel'&&edits()[0].args.changes[0].app===1091500,'pending change');
        click('.game-more summary');click('[data-action=edit-launch]');
        q('[name=workingDirectory]').value='/draft';click('#edit-launch-form .manage-saved');
    """,300)
    h.test('Individual setup targets the edited game',"""
        check(q('[name=steamGame]:checked').value==='1','correct game');
        click('[data-when=restart]');bridge.failSteamEdit=true;click('#manage-steam [type=submit]');
    """,300)
    h.test('A rejected restart preserves the form',"""
        check(!q('#dialog-error').hidden&&q('#dialog').open,'error retained');
        check(edits().at(-1).args.when==='restart','explicit restart');
        bridge.failSteamEdit=false;click('#manage-steam [data-close]');
    """,300)
    h.test('Returning from Steam setup preserves unsaved launch fields',"""
        check(q('#dialog').open&&q('[name=workingDirectory]').value==='/draft','draft retained');
    """)
    h.snap('launch-settings')
    h.js("window.fieldTop=q('[name=workingDirectory]').getBoundingClientRect().top;click('.steam-configured-details summary')")
    h.pump(350)
    h.test('Expanding Steam options keeps launch fields in place',"""
        check(q('.steam-configured-details').open,'options expanded');
        check(q('[name=workingDirectory]').getBoundingClientRect().top===fieldTop,'stable fields');
        click('#edit-launch-form [data-close]');
        bridge.steamState.pending=[];
        bridge.steamState.saved=bridge.steamState.saved.map(([app])=>[app,true]);
        openManager();
    """,300)
    h.wait_for("q('#manage-steam')")
    h.test('Configured games only offer removal',"""
        check(!q('.steam-modes')&&q('#manage-steam').dataset.operation==='remove','only removal');
        check(q('.select-games').textContent.trim()==='Select all','no selection counter');
        click('[data-all]');
        check(q('[data-when=closed]').getAttribute('aria-pressed')==='true','remove when Steam closes');
    """)
    h.snap('configured-games')
    h.js("click('#manage-steam [data-close]');bridge.steamState.saved=[[42,null]];openManager()")
    h.wait_for("q('#manage-steam')")
    h.test('Custom and unknown launch options remain read-only',"""
        check(!q('#manage-steam [type=submit]')&&!q('.steam-modes'),'no setup action');
        check(!q('.select-games').getClientRects().length&&!q('.steam-timing').getClientRects().length,'no controls');
        click('#manage-steam [data-close]');bridge.steamState.saved=[[42,false]];
    """)
    h.js("click('[data-action=scan-games]')")
    h.wait_for("q('#discovery-form')")
    h.pump(300)
    h.snap('scan-results')
    h.test('Rescanning skips saved games and keeps setup separate',"""
        check(q('[value="steam:42"]').disabled,'existing game');
        check(!q('#discovery-form [data-action=manage-steam]'),'no manager in scan');
        check(q('[value="steam:123"]').checked,'new game retained');
        check(qa('[data-when]').map(b=>b.textContent).join()==='Yes,No','scan choices');
        click('[data-when=restart]');
        check(q('#discovery-form [type=submit]').textContent==='Add and restart Steam','explicit restart');
        bridge.steamState.saved.push([123,false]);bridge.setHandler('import_discovered_games',async()=>[...bridge.catalog,{...games[0],id:'6',steam_app_id:123}]);
        click('#discovery-form [type=submit]');
    """,400)
    h.test('Only the newly imported native Steam game requests a restart',"""
        check(edits().length===3&&edits().at(-1).args.when==='restart','one restart request');
        check(JSON.stringify(edits().at(-1).args.changes)==='[{"game":"6","app":123,"enable":true}]','both IDs');
    """)
    h.js("""
        bridge.discovered=Array.from({length:65},(_,i)=>({candidate_id:'steam:'+(8000+i),name:'Example '+i,source:'Steam',source_id:8000+i,importable:true,launch_executable:'/usr/bin/steam'}));
        click('[data-action=scan-games]');
    """)
    h.wait_for("q('#discovery-form')")
    h.test('A large library respects the import limit and allows a different selection',"""
        check(qa('[name=candidateId]:checked').length===64,'64 initially');
        check(q('#discovery-form [type=submit]').textContent==='Add games','no selection count');
        const last=q('[value="steam:8064"]');check(last.disabled,'blocked extra selection');
        click('[value="steam:8000"]');check(!last.disabled,'another row available');
        last.click();check(qa('[name=candidateId]:checked').length===64,'swapped selection');
        click('[data-all]');check(q('#discovery-form [type=submit]').disabled,'clear selection');
        click('[data-all]');check(qa('[name=candidateId]:checked').length===64,'select within bound');
    """)
    h.js("click('#discovery-form [data-close]');bridge.discovered=[bridge.discovered[0]];bridge.discovered[0].source_id=42;click('[data-action=scan-games]')")
    h.wait_for("q('#discovery-form')")
    h.test('A scan with no eligible games hides bulk controls',"""
        check(!q('.select-games').getClientRects().length,'no bulk selection');
        check(q('#discovery-form [type=submit]').disabled,'cannot add duplicates');
    """)
    h.snap('already-saved')
    h.test('Flatpak games do not offer the native launch command',"""
        click('#discovery-form [data-close]');pickGame('7');
        click('.game-more summary');click('[data-action=edit-launch]');
        check(q('#edit-launch-form').textContent.includes('native Steam client'),'native requirement');
        check(!q('.steam-setup-card')&&!q('#edit-launch-form .manage-saved'),'no native setup');
    """)
    (h.artifacts/'steam-integration-checks.json').write_text(json.dumps(h.checks,indent=2)+'\n')
    print(f'PASS: {len(h.checks)} Steam integration checks.')
