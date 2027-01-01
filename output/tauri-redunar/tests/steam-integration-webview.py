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
    window.openManager=()=>{
     const target=q('.game-cover-actions [data-action=manage-steam]:not([hidden])');
     if(target.closest('.game-more'))click('.game-more summary');
     target.click();
    };
    window.edits=()=>bridge.calls.filter(c=>c.command==='change_steam_integration');
    """)
    h.view.load_uri(f'http://127.0.0.1:{h.server.server_port}/#library')
    h.pump(650)
    h.wait_for("q('.library-more')")
    h.wait_for("q('.game-cover-actions [data-action=manage-steam]:not([hidden])')")
    h.js("window.launches=()=>bridge.calls.filter(c=>c.command==='launch_game')")
    launch = '.game-cover-actions [data-action=launch-game]:enabled'
    skip = '#dialog[open] [data-action=launch-without-integration]'
    h.wait_for(f"q('{launch}')")
    h.js(f"click('{launch}')")
    h.wait_for(f"q('{skip}')")
    h.pump(300)
    h.snap('steam-launch-choice')
    h.test('Cancel leaves the game and Steam untouched', """
        check(q('#dialog-body').textContent.includes('Elden Ring'),'selected game');
        click('#dialog-body [data-close]');
        check(!launches().length&&!edits().length,'no launch or edit');
    """)
    h.js(f"click('{launch}')")
    h.wait_for(f"q('{skip}')")
    h.js("click('#dialog-body [data-action=manage-steam]')")
    h.wait_for("q('#manage-steam [data-steam-manual]:enabled')")
    h.test('Setup opens the existing editor without launching', """
        check(!launches().length&&!edits().length,'no launch or edit');
        click('#dialog [data-close]');
    """)
    h.js(f"click('{launch}')")
    h.wait_for(f"q('{skip}')")
    h.js(f"click('{skip}')")
    h.wait_for("launches().length===1&&!document.body.classList.contains('native-busy')")
    h.test('The one-time launch carries the game and Steam identity', """
        const args=launches()[0].args;
        check(args.gameId==='1'&&args.withoutIntegration===42&&!edits().length,'launch once');
    """)
    h.wait_for(f"q('{launch}')")
    h.js(f"click('{launch}')")
    h.wait_for(f"q('{skip}')")
    h.js("click('#dialog-body [data-close]');bridge.steamState.saved[0][1]=true")
    h.js(f"click('{launch}')")
    h.wait_for("launches().length===2&&!document.body.classList.contains('native-busy')")
    h.test('Configured games launch directly with the saved profile', """
        check(!q('#dialog').open&&launches()[1].args.withoutIntegration===null,'direct launch');
        bridge.steamState.saved[0][1]=false;
        window.dispatchEvent(new Event('focus'));
    """)
    h.wait_for("q('.game-cover-actions > [data-action=manage-steam]:not([hidden])')")
    h.js("click('.game-cover-actions [data-action=manage-steam]:not([hidden])')")
    h.wait_for("q('#manage-steam [data-steam-manual]:enabled')")
    h.snap('game-menu')
    h.js("click('[data-steam-manual]')")
    h.wait_for("q('#steam-launch-options')")
    h.snap('copy-options')
    h.test('Manual setup offers a command without starting setup',"""
        check(q('#steam-launch-options').readOnly&&!edits().length,'read-only command');
        click('#dialog-body [data-close]');
        bridge.steamState.saved[0][1]=true;window.dispatchEvent(new Event('focus'));
    """,300)
    h.test('Configured games offer removal under More',"""
        check(q('.game-more [data-action=manage-steam]:not([hidden])'),'configured');
        bridge.steamState.saved[0][1]=false;window.dispatchEvent(new Event('focus'));
    """,300)
    h.js("bridge.steamState.error='Queue could not apply';bridge.steamState.pending.push({game:'removed',app:1200,enable:false});window.dispatchEvent(new Event('focus'))")
    h.wait_for("q('[data-action=review-queued]:not([hidden])')")
    h.js("click('[data-action=review-queued]')")
    h.wait_for("q('#manage-steam')")
    h.test('Recovery only lists removed games and identifies each app', """
        check(qa('#manage-steam [name=steamGame]').length===1,'known games stay separate');
        check(q('#manage-steam').textContent.includes('1200'),'removed app identified');
        click('#dialog .dialog-close');
        bridge.steamState.pending.pop();bridge.steamState.error=null;
    """)
    h.js("pickGame('5')")
    h.wait_for("q('.game-more [data-action=manage-steam]:not([hidden])')")
    h.js("openManager()")
    h.wait_for("q('#manage-steam [name=steamGame]:checked')")
    h.test('Cancellation does not restart Steam',"""
        check(q('.steam-timing').hidden,'cancellation never restarts Steam');
        click('#manage-steam [type=submit]');
    """,250)
    h.test('Cancellation uses the queued identity',"""
        check(edits().length===1&&edits()[0].args.when==='cancel'&&edits()[0].args.changes[0].app===1091500,'pending change');
        pickGame('1');
    """,300)
    h.js("openManager()")
    h.wait_for("q('#manage-steam [type=submit]:enabled')")
    h.snap('manage-steam')
    h.test('Individual setup targets the selected game',"""
        check(q('#dialog-title').textContent.includes('Elden Ring'),'correct game');
        check(q('#manage-steam [type=submit]').textContent==='Apply and restart Steam','explicit restart');
        bridge.failSteamEdit=true;click('#manage-steam [type=submit]');
    """,300)
    h.test('A rejected restart preserves the form',"""
        check(!q('#dialog-error').hidden&&q('#dialog').open,'error retained');
        check(edits().at(-1).args.when==='restart','explicit restart');
        check(JSON.stringify(edits().at(-1).args.changes)==='[{"game":"1","app":42,"enable":true}]','both IDs');
        bridge.failSteamEdit=false;click('#dialog [data-close]');
        bridge.steamState.saved[0][1]=true;window.dispatchEvent(new Event('focus'));
    """,300)
    h.js("openManager()")
    h.wait_for("q('#manage-steam [data-steam-manual]:enabled')")
    h.test('Configured games offer automatic or manual removal',"""
        check(q('#manage-steam').dataset.operation==='remove','only removal');
        check(q('[data-steam-manual]').textContent==='Remove manually','manual option');
        check(q('#manage-steam [type=submit]').textContent==='Remove and restart Steam','explicit restart');
    """)
    h.snap('configured-games')
    h.js("click('#dialog [data-close]');bridge.steamState.saved[0][1]=null;window.dispatchEvent(new Event('focus'))")
    h.wait_for("q('.game-cover-actions > [data-action=manage-steam]:not([hidden])')")
    h.js("openManager()")
    h.wait_for("q('#manage-steam [data-steam-manual]:enabled')")
    h.test('Custom launch options remain read-only',"""
        check(!q('#manage-steam [type=submit]'),'no automatic action');
        check(q('#dialog-body').textContent.includes('Keep your existing launch options'),'custom warning');
        click('#dialog [data-close]');bridge.steamState.saved[0][1]=false;
    """)
    h.js("click('[data-action=scan-games]')")
    h.wait_for("q('#discovery-form')")
    h.pump(300)
    h.snap('scan-results')
    h.test('Rescanning skips saved games and keeps setup separate',"""
        check(q('#dialog-title').textContent==='Add New game to your library?','single new game');
        check(!q('#discovery-form [data-action=manage-steam]')&&!q('[data-when]'),'no management in scan');
        check(q('#discovery-form [type=submit]').textContent==='Add game','import only');
        bridge.steamState.saved.push([123,false]);bridge.setHandler('import_discovered_games',async()=>[...bridge.catalog,{...games[0],id:'6',steam_app_id:123}]);
        click('#discovery-form [type=submit]');
    """,400)
    h.test('Import leaves Steam alone',"""
        check(edits().length===2,'no new Steam edits');
        const request=bridge.calls.filter(c=>c.command==='import_discovered_games').at(-1);
        check(JSON.stringify(request.args.candidateIds)==='["steam:123"]','only the new game');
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
    h.wait_for("q('#dialog-title').textContent==='No new games'")
    h.test('A scan with no eligible games offers manual entry',"""
        check(!q('#discovery-form'),'cannot add duplicates');
        check(q('#dialog-body [data-action=add-game]'),'manual entry');
    """)
    h.snap('already-saved')
    h.test('Flatpak games do not offer the native launch command',"""
        click('#dialog-body [data-close]');pickGame('7');
        click('[data-action=edit-launch]');
        check(q('#edit-launch-form').textContent.includes('native Steam client'),'native requirement');
        check(!q('.steam-setup-card')&&!q('#edit-launch-form .manage-saved'),'no native setup');
    """)
    (h.artifacts/'steam-integration-checks.json').write_text(json.dumps(h.checks,indent=2)+'\n')
    print(f'PASS: {len(h.checks)} Steam integration checks.')
