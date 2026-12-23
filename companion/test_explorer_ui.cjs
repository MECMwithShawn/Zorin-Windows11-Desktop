const {chromium}=require(process.env.PLAYWRIGHT_PATH||'playwright');
const assert=require('assert/strict');const path=require('path');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.PLAYWRIGHT_EXECUTABLE});
 const page=await browser.newPage({viewport:{width:1120,height:760}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>{
  window.messages=[];
  window.fileFixture={mode:'explorer',path:'/test',title:'test',places:[{name:'Documents',path:'/test/Documents',symbol:'document'}],clouds:[{name:'OneDrive - Personal',path:'/test/OneDrive',icon:'axentra-onedrive'}],entries:[{path:'/test/folder',name:'folder',folder:true,symbol:'folder',date:'10/17/2026',type:'File folder'},{path:'/test/notes.txt',name:'notes.txt',folder:false,symbol:'document',size:100,date:'10/17/2026',type:'TXT file'}]};
  window.webkit={messageHandlers:{desktop:{postMessage(raw){const m=JSON.parse(raw);window.messages.push(m);if(m.action==='ready')setTimeout(()=>window.receive({type:'state',data:window.fileFixture}),0);if(m.action==='file-navigate'){window.fileFixture={...window.fileFixture,path:m.path,title:m.path.split('/').pop()};window.receive({type:'state',data:window.fileFixture});}}}}};
 });
 await page.goto('file://'+path.join(__dirname,'dist/index.html'));await page.waitForSelector('.file-item');
 const cdp=await page.context().newCDPSession(page);
 for(const [scale,raster] of [[1,24],[1.25,32],[1.5,32],[2,48],[1,24]]){
  await cdp.send('Emulation.setDeviceMetricsOverride',{width:Math.round(1120/scale),height:760,deviceScaleFactor:scale,mobile:false});
  await page.waitForFunction(size=>document.querySelector('.file-item img')?.src.endsWith('?size='+size),raster,{timeout:4000});
  assert.equal(await page.locator('.file-item img').first().getAttribute('width'),'20');
 }
 await page.getByRole('option',{name:/^folder/}).dblclick();
 assert.equal(await page.evaluate(()=>window.messages.filter(m=>m.action==='file-navigate').at(-1).path),'/test/folder');
 await page.getByRole('button',{name:'Back',exact:true}).click();
 assert.equal(await page.evaluate(()=>window.messages.filter(m=>m.action==='file-navigate').at(-1).path),'/test');
 await page.getByRole('option',{name:/notes.txt/}).click();await page.getByRole('button',{name:'Copy',exact:true}).click();
 assert.deepEqual(await page.evaluate(()=>window.messages.find(m=>m.action==='file-copy').paths),['/test/notes.txt']);
 await page.getByRole('button',{name:'Details pane',exact:true}).click();
 assert.equal(await page.getByRole('complementary',{name:'Item details'}).getByRole('heading').innerText(),'notes.txt');
 await page.getByRole('button',{name:'Details pane',exact:true}).click();
 await page.getByRole('button',{name:'Rename',exact:true}).click();await page.getByRole('textbox',{name:'Name',exact:true}).fill('renamed.txt');await page.getByRole('button',{name:'Save',exact:true}).click();
 assert.equal(await page.evaluate(()=>window.messages.find(m=>m.action==='file-rename').name),'renamed.txt');
 await page.getByRole('button',{name:'New',exact:true}).click();await page.getByRole('textbox',{name:'Name',exact:true}).fill('New folder');await page.getByRole('button',{name:'Save',exact:true}).click();
 assert(await page.evaluate(()=>window.messages.some(m=>m.action==='file-new-folder')));
 // A button must keep its native Enter action when a row is selected.
 await page.getByRole('option',{name:/notes.txt/}).click();
 const preview=page.getByRole('button',{name:'Preview pane',exact:true});
 await preview.focus();await page.keyboard.press('Enter');
 assert.equal(await preview.getAttribute('aria-pressed'),'true');
 assert.equal(await page.evaluate(()=>window.messages.some(m=>m.action==='file-open')),false);
 await preview.click();
 const search=page.getByRole('textbox',{name:'Search this folder'});
 await page.keyboard.press('Control+f');
 assert(await search.evaluate(e=>document.activeElement===e));
 await search.fill('folder');
 assert(await page.getByRole('button',{name:'Cut',exact:true}).isDisabled());
 await page.locator('.explorer-shell').focus();
 await page.keyboard.press('Control+x');await page.keyboard.press('Delete');
 assert.deepEqual(await page.evaluate(()=>window.messages.filter(m=>['file-cut','file-trash'].includes(m.action))),[]);
 await page.keyboard.press('F3');
 assert.equal(await search.evaluate(e=>e.selectionEnd-e.selectionStart),6);
 await search.press('Escape');
 assert.equal(await search.inputValue(),'');
 await page.keyboard.press('Control+e');
 assert(await search.evaluate(e=>document.activeElement===e));
 await search.fill('strasse');
 await page.waitForFunction(()=>window.messages.some(m=>m.action==='file-search'&&m.query==='strasse'));
 await page.evaluate(()=>window.receive({type:'state',data:{...window.fileFixture,search:'strasse',
  entries:[{path:'/test/Straße.txt',name:'Straße.txt',folder:false,symbol:'document',size:1}]}}));
 await page.getByRole('option',{name:/Straße/}).click();
 // A same-path refresh can remove the selection without any navigation.
 await page.evaluate(()=>window.receive({type:'state',data:{...window.fileFixture,search:'strasse',entries:[]}}));
 await page.waitForFunction(()=>!document.querySelector('.file-item'));
 assert(await page.getByRole('button',{name:'Copy',exact:true}).isDisabled());
 await page.getByRole('button',{name:'Clear folder search'}).click();
 await page.waitForFunction(()=>document.querySelectorAll('.file-item').length===2);
 await page.getByRole('textbox',{name:'Search this folder'}).fill('notes');assert.equal(await page.getByRole('option').count(),1);
 await page.getByRole('textbox',{name:'Search this folder'}).fill('*.TXT');assert.equal(await page.getByRole('option').count(),1);
 await page.waitForFunction(()=>window.messages.some(m=>m.action==='file-search'&&m.query==='*.TXT'));
 await page.evaluate(()=>window.receive({type:'state',data:{...window.fileFixture,title:'Search results in test',search:'*.TXT',entries:[{path:'/test/a/deep.txt',name:'deep.txt',within:'/test/a',folder:false,symbol:'document',size:1,date:'10/17/2026',type:'TXT file'}]}}));
 assert.equal(await page.locator('.file-within').innerText(),'/test/a');
 await page.getByRole('textbox',{name:'Search this folder'}).fill('');
 await page.waitForFunction(()=>window.messages.at(-1).action==='file-navigate'&&window.messages.at(-1).path==='/test');
 await page.getByRole('button',{name:'Network',exact:true}).click();
 assert(await page.evaluate(()=>window.messages.some(m=>m.action==='file-network')));
 await page.getByRole('button',{name:'Recycle Bin',exact:true}).click();
 assert(await page.evaluate(()=>window.messages.some(m=>m.action==='file-trash-view')));
 assert.deepEqual((await page.locator('.explorer-sidebar button').allInnerTexts()).slice(0,3),['Home','OneDrive - Personal','Documents']);
 await page.getByRole('button',{name:'OneDrive - Personal',exact:true}).click();
 assert.equal(await page.evaluate(()=>window.messages.filter(m=>m.action==='file-navigate').at(-1).path),'/test/OneDrive');
 assert(await page.getByRole('button',{name:'OneDrive - Personal',exact:true}).evaluate(e=>e.classList.contains('selected')));
 await page.getByRole('button',{name:'Back',exact:true}).click();
 await page.getByRole('button',{name:'New tab',exact:true}).click();assert.equal(await page.locator('.explorer-tab').count(),2);
 await page.getByRole('button',{name:'Large icons',exact:true}).click();assert(await page.locator('.explorer-files').evaluate(e=>e.classList.contains('icons')));
 await page.evaluate(()=>window.receive({type:'state',data:{...window.fileFixture,path:'::computer',title:'This PC',entries:[
  {path:'/media/usb',name:'AXENTRA_OS (E:)',driveLetter:'E',folder:true,symbol:'drive',total:30,free:20},
  {path:'/media/os',name:'OS (D:)',driveLetter:'D',folder:true,symbol:'drive',total:5000,free:2000},
  {path:'/',name:'Local Disk (C:)',driveLetter:'C',folder:true,symbol:'drive',total:4000,free:3000}
 ]}}));
 await page.waitForFunction(()=>document.querySelector('.file-item')?.title==='Local Disk (C:)');
 assert.deepEqual(await page.locator('.file-item').evaluateAll(items=>items.map(e=>e.title)),['Local Disk (C:)','OS (D:)','AXENTRA_OS (E:)']);
 await page.getByRole('button',{name:'Sort',exact:true}).click();await page.getByRole('button',{name:'Size',exact:true}).click();
 assert.equal(await page.locator('.file-item').first().getAttribute('title'),'Local Disk (C:)');
 await page.getByRole('option',{name:/Local Disk/}).click({button:'right'});
 const context=page.getByRole('menu',{name:'Explorer menu'});
 if(process.env.ZORIN11_TEST_PREVIEWS){require('fs').mkdirSync(process.env.ZORIN11_TEST_PREVIEWS,{recursive:true});await page.screenshot({path:path.join(process.env.ZORIN11_TEST_PREVIEWS,'drive-menu.png')});}
 assert(await context.getByRole('menuitem',{name:'Rename',exact:true}).isEnabled());
 assert.equal(await context.getByRole('menuitem',{name:'Paste',exact:true}).count(),0);
 await context.getByRole('menuitem',{name:'Properties',exact:true}).click();
 const properties=page.getByRole('dialog',{name:'Properties',exact:true});
 assert((await properties.innerText()).includes('Capacity'));
 assert((await properties.innerText()).includes('Free space'));
 if(process.env.ZORIN11_TEST_PREVIEWS)await page.screenshot({path:path.join(process.env.ZORIN11_TEST_PREVIEWS,'drive-properties.png')});
 await properties.getByRole('button',{name:'OK',exact:true}).click();
 await page.getByRole('option',{name:/Local Disk/}).click({button:'right'});
 await context.getByRole('menuitem',{name:'Rename',exact:true}).click();
 await page.getByRole('textbox',{name:'Name',exact:true}).fill('Zorin System');
 await page.getByRole('button',{name:'Save',exact:true}).click();
 assert.deepEqual(await page.evaluate(()=>window.messages.filter(m=>m.action==='file-rename-drive').at(-1)),{action:'file-rename-drive',name:'Zorin System',path:'/'});
 await page.getByRole('option',{name:/Local Disk/}).click({button:'right'});
 await context.getByRole('menuitem',{name:'Copy as path',exact:true}).click();
 assert.deepEqual(await page.evaluate(()=>window.messages.filter(m=>m.action==='file-copy-path').at(-1).paths),['/']);
 await page.getByRole('region',{name:'Files',exact:true}).click({button:'right',position:{x:600,y:450}});
 assert.equal(await context.getByRole('menuitem',{name:'Rename',exact:true}).count(),0);
 await page.keyboard.press('Escape');
 await page.getByRole('option',{name:/Local Disk/}).dblclick();
 assert.equal(await page.evaluate(()=>window.messages.filter(m=>m.action==='file-navigate').at(-1).path),'/');
 await page.evaluate(()=>window.receive({type:'state',data:{mode:'quick',wifi:true,networkType:'wifi',network:'Test network',bluetooth:true,dnd:false,volume:40,muted:false,sink:'Speakers'}}));
 await page.setViewportSize({width:368,height:430});await page.getByRole('button',{name:'Mute',exact:true}).click();
 assert(await page.evaluate(()=>window.messages.some(m=>m.action==='quick-set'&&m.name==='muted'&&m.value)));
 await page.getByRole('slider',{name:'Volume',exact:true}).fill('55');await page.getByRole('slider',{name:'Volume',exact:true}).dispatchEvent('keyup',{key:'ArrowRight'});
 assert.equal(await page.evaluate(()=>window.messages.filter(m=>m.action==='quick-set'&&m.name==='volume').at(-1).value),55);
 await page.getByRole('button',{name:'Do not disturb',exact:true}).click();assert(await page.evaluate(()=>window.messages.some(m=>m.action==='quick-set'&&m.name==='dnd'&&m.value)));
 // A photo whose name holds bytes that aren't text (old archives, USB sticks) must not blank the window.
 await page.evaluate(()=>window.receive({type:'state',data:{...window.fileFixture,path:'/odd',title:'odd',entries:[{path:'/odd/caf\udce9.jpg',name:'caf\udce9.jpg',folder:false,symbol:'image',size:9,modified:1,date:'10/17/2026',type:'JPG file'},{path:'/odd/fine.jpg',name:'fine.jpg',folder:false,symbol:'image',size:9,modified:1,date:'10/17/2026',type:'JPG file'}]}}));
 await page.getByRole('option',{name:/^fine/}).waitFor({timeout:4000});assert.equal(await page.locator('.file-item').count(),2);
 assert.deepEqual(errors,[]);console.log('Explorer and Quick Settings UI passed.');await browser.close();
})().catch(e=>{console.error(e);process.exit(1)});
