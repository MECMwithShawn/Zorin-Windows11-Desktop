/* Exercise both links from the actual Settings and Explorer interfaces. */
const {chromium} = require(process.env.PLAYWRIGHT_PATH || 'playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
(async () => {
  const browser = await chromium.launch({headless:true, executablePath:process.env.PLAYWRIGHT_EXECUTABLE});
  try {
    const page = await browser.newPage({viewport:{width:1120,height:760}});
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.setDefaultTimeout(5500);
    await page.addInitScript(() => {
      window.actions = [];
      window.webkit = {messageHandlers:{desktop:{postMessage: raw => {
        const msg = JSON.parse(raw);
        window.actions.push(msg);
        if (msg.action === 'ready') {
          setTimeout(() => window.receive({type:'state',data:{mode:'settings',
            facts:{desktop:'GNOME',tools:{'ax-center':true}},apps:[],devices:[]}}), 0);
        }
      }}}};
    });
    await page.goto(pathToFileURL(path.join(process.argv[2] || path.join(__dirname,'dist'),'index.html')).href);
    const button = name => page.getByRole('button',{name,exact:true});
    const header = title => page.locator('h1').filter({hasText:title}).waitFor();
    const show = id => page.evaluate(page=>window.receive({type:'show',page}),id);
    const panel = name => page.locator('[data-panel="'+name+'"]').waitFor();
    await header('Home');
    assert.equal(await page.getByText('Control Center',{exact:true}).count(),0);
    assert.equal(await page.locator('.settings-sidebar nav button').count(),15);
    // Two rows sharing one key used to be left behind on every page opened after Personalization.
    for (const [id, title, wanted] of [['personalization','Personalization',1],['apps','Apps',0],
      ['personalization','Personalization',1],['accounts','Accounts',0],['home','Home',0]]) {
      await show(id);await header(title);
      assert.equal(await page.locator('.settings-content').getByText('Colors and materials',{exact:true}).count(),wanted,title);
    }
    await page.evaluate(()=>window.receive({type:'settings-navigation',command:'sample',overview:{
      health:{checks:[[false,'Review pending security updates','updates']]},
      meters:{resources:{CPU:[0,'test'],GPU:[null,'Unavailable'],Memory:[50], 'System disk':[82]}}
    }}));
    await page.getByText('0%',{exact:true}).waitFor();
    await page.getByText('N/A',{exact:true}).waitFor();
    await button('Review pending security updates').click();
    await header('Software Update');
    await button('Back').click();
    const sample = health=>page.evaluate(health=>window.receive({type:'settings-navigation',
      command:'sample',overview:{health,meters:{resources:{'System disk':[33,'42 GiB free']}}}}),health);
    const checks=[[true,'Review pending security updates','updates'],
      [true,'Restart when your work is saved','updates'],[true,'Review system disk space','explorer'],
      [true,'Review desktop repair','recovery']];
    await sample({checks});
    await page.locator('.health-link').click();
    await header('Diagnostics');
    const toggle=page.getByRole('button',{name:/^System health/});
    const results=page.getByRole('group',{name:'System health checks'});
    assert.equal(await toggle.getAttribute('aria-expanded'),'false');
    await toggle.click();
    await results.waitFor();
    assert.equal(await toggle.getAttribute('aria-expanded'),'true');
    for(const title of ['Security updates','Restart status','System disk space','Desktop repair'])
      await results.getByText(title,{exact:true}).waitFor();
    assert.equal(await results.getByText('Passed',{exact:true}).count(),4);
    assert.match(await results.innerText(),/42 GiB free/);
    await sample({checks:checks.slice(1,3)});
    await results.getByText('Desktop repair',{exact:true}).waitFor({state:'hidden'});
    assert.equal(await results.getByText('Passed',{exact:true}).count(),2);
    await toggle.press('Enter');
    await results.waitFor({state:'hidden'});
    await toggle.press('Space');
    await results.waitFor();
    await sample({checks:[[false,checks[2][1],checks[2][2]],checks[1]]});
    await results.getByText('Review',{exact:true}).waitFor();
    assert.equal(await page.getByText(checks[2][1],{exact:true}).count(),1);
    await results.getByRole('button',{name:/System disk space/}).click();
    await header('Storage');
    await show('diagnostics');
    await sample(null);
    await toggle.click();
    await results.getByText('Checks unavailable').waitFor();
    await sample({checks});
    await results.getByText('Security updates',{exact:true}).waitFor();
    await show('home');
    await header('Home');
    for(const [name,route] of [['Create restore point','recovery'],['Check for updates','update-management']]){
      await button(name).click();
      await panel(route);
      await page.waitForFunction(id=>window.actions.some(m=>m.action==='settings-page'&&m.page===id&&m.primary),route);
      await button('Back').click();
    }
    const search=page.getByPlaceholder('Find a setting');
    await search.fill('crash history');
    await search.press('Enter');
    await panel('reliability');
    await button('Add to favorites').click();
    assert.deepEqual(await page.evaluate(()=>window.actions.filter(m=>m.action==='settings-navigation').at(-1)),
      {action:'settings-navigation',operation:'favorite',page:'reliability'});
    await page.locator('h1 button').click();
    await header('Diagnostics');
    await page.keyboard.press('Alt+ArrowLeft');
    await panel('reliability');
    await show('home');
    await page.evaluate(()=>window.receive({type:'state',data:{...window.desktopState,
      navigation:{favorites:['reliability'],recent:['display','tools']},
      desktopGlass:true,glass:{installed:true,enabled:true},trayDrawer:true,taskViewButton:true,taskbarDisplays:{all:true}}}));
    await button('Clear recent').click();
    assert.equal(await page.evaluate(()=>window.actions.filter(m=>m.action==='settings-navigation').at(-1).operation),'clear');
    await page.locator('.settings-shortcuts').getByText('Reliability Monitor').click();
    await panel('reliability');
    const catalog=JSON.parse(require('fs').readFileSync(path.join(process.argv[2]||path.join(__dirname,'dist'),'../settings_catalog.json')));
    const routes=[...catalog.sections,...catalog.subpages];
    for(const width of [810,1440]){
      await page.setViewportSize({width,height:width===810?550:900});
      for(const [id,title] of routes){
        await show(id);
        await page.waitForFunction(t=>document.querySelector('h1')?.textContent.endsWith(t),title);
        const size=await page.evaluate(()=>{
          const content=document.querySelector('.settings-content');
          return [content.scrollWidth-content.clientWidth,!!content.querySelector('.settings-content-inner> :nth-child(2)')];
        });
        assert.ok(size[1],id+' missing content');
        assert.ok(size[0]<=1,id+' overflow '+size[0]);
      }
    }
    if(catalog.terms['desktop-about']){
      await show('personalization');
      for(const label of ['Window glass','Desktop glass','Tuck away tray icons','Show my taskbar on all displays'])
        await page.getByRole('switch',{name:label,exact:true}).waitFor();
      await show('taskbar');
      await page.getByRole('switch',{name:'Task View button',exact:true}).click();
      assert.equal(await page.evaluate(()=>window.actions.filter(m=>m.action==='settings-task-view-button').at(-1).value),false);
      await show('desktop-about'); await page.getByText('Installed parts').waitFor();
    }
    // Without a sound device there is nothing to set.
    const sound=(volume,outputs)=>page.evaluate(d=>window.receive({type:'state',data:{...window.desktopState,...d}}),{volume,outputs,muted:false});
    await sound(null,[]); await show('sound');
    await page.getByText('No output devices are available.').waitFor();
    for(const control of [page.getByRole('slider',{name:'Volume'}),page.getByRole('switch',{name:'Mute',exact:true})])
      assert.ok(await control.isDisabled());
    await sound(40,[{id:'speaker',name:'Speakers'}]);
    await page.getByText('No output devices are available.').waitFor({state:'detached'});
    assert.ok(await page.getByRole('switch',{name:'Mute',exact:true}).isEnabled());
    await page.evaluate(() => window.receive({type:'state',data:{mode:'explorer',path:'/tmp',
      title:'Test',entries:[],places:[],clouds:[]}}));
    await page.getByRole('button',{name:'More options',exact:true}).click();
    await page.getByText('Open dual-pane file tools',{exact:true}).click();
    assert.deepEqual(await page.evaluate(() => window.actions.at(-1)), {action:'file-workbench'});
    assert.deepEqual(errors, []);
    console.log('Unified Settings and folder-aware Explorer routes passed.');
  } finally {
    await browser.close();
  }
})().catch(e => {console.error(e);process.exitCode=1;});
