import React,{useState,useEffect,useMemo,useRef} from 'react';
import fluentPaths from './fluent-paths.js';
import {WindowEdges,MaximizeButton} from './window-chrome.jsx';
import {FilePreview} from './file-preview.jsx';
import {FileThumbnail,canThumbnail} from './file-thumbnail.jsx';
import {TransferDialog} from './transfer-dialog.jsx';
const send=(action,payload={})=>window.webkit.messageHandlers.desktop.postMessage(JSON.stringify({action,...payload}));
// Like the Windows search box: * and ? are wildcards, anything else matches part of the name.
export const nameMatcher=query=>{const q=query.trim().toLowerCase();if(!/[*?]/.test(q))return name=>name.toLowerCase().includes(q);const pattern=new RegExp('^'+q.replace(/[.+^${}()|[\]\\]/g,'\\$&').replace(/\*/g,'.*').replace(/\?/g,'.')+'$','s');return name=>pattern.test(name.toLowerCase());};
export function Glyph({name,size=18}){
 if(fluentPaths[name])return <svg width={size} height={size} viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">{fluentPaths[name].map((d,i)=><path key={i} d={d}/>)}</svg>;
 const captions={min:'M1 5.5H11',max:'M1.5 1.5H10.5V10.5H1.5Z',restore:'M3.5 3.5V.5H11.5V8.5H8.5M.5 3.5H8.5V11.5H.5Z',close:'M1 1 11 11M11 1 1 11'};
 if(captions[name])return <svg width={12} height={12} viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1" aria-hidden="true"><path d={captions[name]}/></svg>;
 const paths={home:<><path d="m3 11 9-8 9 8v10H3Z"/><path d="M9 21v-8h6v8"/></>,folder:<path d="M3 6h7l2 3h9v11H3ZM3 6V4h7l2 2h7v3"/>,drive:<><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 14h18M16 17h2"/></>,document:<><path d="M6 3h8l4 4v14H6ZM14 3v5h4M9 12h6M9 16h6"/></>,download:<><path d="M12 3v13m-5-5 5 5 5-5M4 18v3h16v-3"/></>,image:<><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8" cy="8" r="2"/><path d="m3 18 6-6 4 4 3-5 5 6"/></>,desktop:<><rect x="3" y="3" width="18" height="14" rx="1"/><path d="M12 17v4M8 21h8"/></>,music:<><path d="M9 18V5l11-2v13M9 8l11-2"/><ellipse cx="6" cy="18" rx="3" ry="2"/><ellipse cx="17" cy="16" rx="3" ry="2"/></>,video:<><rect x="3" y="4" width="18" height="16" rx="2"/><path d="m10 8 6 4-6 4Z"/></>,back:<path d="m14 6-6 6 6 6M8 12h13"/>,forward:<path d="m10 6 6 6-6 6M3 12h13"/>,up:<path d="M12 21V4m-6 6 6-6 6 6"/>,down:<path d="m6 9 6 6 6-6"/>,refresh:<><path d="M20 8a8 8 0 1 0 0 8M20 3v6h-6"/></>,search:<><circle cx="10" cy="10" r="6"/><path d="m15 15 6 6"/></>,plus:<path d="M12 4v16M4 12h16"/>,close:<path d="m2 2 20 20M22 2 2 22"/>,min:<path d="M2 12h20"/>,restore:<><path d="M7 2h15v15M7 2v5m10 10h5"/><rect x="2" y="7" width="15" height="15"/></>,max:<rect x="2" y="2" width="20" height="20"/>,copy:<><rect x="8" y="8" width="12" height="13" rx="2"/><path d="M15 8V3H3v12h5"/></>,cut:<><circle cx="6" cy="17" r="3"/><circle cx="18" cy="17" r="3"/><path d="m4 3 12 12M20 3 8 15"/></>,paste:<><path d="M8 5H4v16h16V5h-4"/><rect x="8" y="3" width="8" height="4" rx="1"/></>,rename:<><path d="M9 4h6M12 4v16M9 20h6M8 8H3v9h5M16 8h5v9h-5"/></>,trash:<><path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7"/></>,sort:<><path d="M7 3v18m-4-4 4 4 4-4M13 5h8M13 11h6M13 17h3"/></>,view:<><rect x="3" y="4" width="18" height="16" rx="1"/><path d="M3 9h18M8 9v11"/></>,more:<><circle cx="4" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="20" cy="12" r="1"/></>,pin:<path d="M8 3h8l-1 7 4 4H5l4-4ZM12 14v7"/>,wifi:<><path d="M2 8a16 16 0 0 1 20 0M5 12a11 11 0 0 1 14 0M8 16a6 6 0 0 1 8 0"/><circle cx="12" cy="20" r="1"/></>,wired:<><rect x="3" y="3" width="18" height="13" rx="1"/><path d="M12 16v5M7 21h10"/></>,offline:<><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a20 20 0 0 1 0 18 20 20 0 0 1 0-18M5 5l14 14"/></>,volume:<><path d="M3 9h4l5-5v16l-5-5H3ZM16 8a6 6 0 0 1 0 8M19 5a10 10 0 0 1 0 14"/></>,mute:<><path d="M3 9h4l5-5v16l-5-5H3ZM16 9l6 6M22 9l-6 6"/></>,bluetooth:<path d="m7 7 10 10-5 4V3l5 4L7 17"/>,bell:<><path d="M5 17h14l-2-3V8a5 5 0 0 0-10 0v6ZM10 21h4M4 3l16 18"/></>,settings:<><circle cx="12" cy="12" r="4"/><path d="m9 2-1 3-3 1-2 4 2 3v4l4 3 3-1 3 1 4-3v-4l2-3-2-4-3-1-1-3Z"/></>};
 return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.45" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name]||paths.document}</svg>;
}
const themeIcons={home:'user-home',desktop:'user-desktop',document:'folder-documents',download:'folder-download',image:'folder-pictures',music:'folder-music',video:'folder-videos',drive:'drive-harddisk',computer:'computer',folder:'folder'};
function ThemeIcon({name,size=20}) {
 const pixels=size*(window.devicePixelRatio||1);
 const raster=[16,24,32,48,64,96,128,256].find(n=>n>=pixels)||256;
 return <img src={'zorin11://theme-icon/'+name+'?size='+raster} width={size} height={size} alt="" aria-hidden="true" draggable="false" style={{flexShrink:0,objectFit:'contain'}}/>;
}
function PlaceIcon({name,size=16}) {
 if(name==='home')return <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true"><path fill="#e59b4d" d="m2 11 10-9 10 9-2 2-8-7-8 7Z"/><path fill="#e9edf0" d="M5 11v11h14V11l-7-6Z"/><path fill="#35a8d4" d="M10 14h5v8h-5Z"/></svg>;
 return themeIcons[name]?<ThemeIcon name={themeIcons[name]} size={size}/>:<Glyph name={name} size={size}/>;
}
function FileIcon({item,size=20}){
 const icon=item.symbol==='drive'?(item.icon||'drive-harddisk'):item.folder?'folder':item.symbol==='image'?'image-x-generic':'text-x-generic';
 const fallback=<ThemeIcon name={icon} size={size}/>;
 return canThumbnail(item)?<FileThumbnail item={item} size={size} fallback={fallback}/>:fallback;
}
const human=n=>n==null?'':n>=1073741824?(n/1073741824).toFixed(1)+' GB':n>=1048576?(n/1048576).toFixed(1)+' MB':n>=1024?Math.ceil(n/1024)+' KB':n+' bytes';
function ContextItem({icon,label,shortcut,onClick,disabled=false}){return <button role="menuitem" aria-label={label} disabled={disabled} onClick={onClick}><Glyph name={icon} size={18}/><span>{label}</span>{shortcut&&<kbd aria-hidden="true">{shortcut}</kbd>}</button>;}
export function Explorer({data,toast}){
 const [tabs,setTabs]=useState([{id:1,path:'::home',title:'Home',history:['::home'],index:0}]),[active,setActive]=useState(1);
 const [selection,setSelected]=useState([]),[query,setQuery]=useState(''),[view,setView]=useState('details'),[sort,setSort]=useState('name'),[hidden,setHidden]=useState(false);
 const [details,setDetails]=useState(false);
 const [transfer,setTransfer]=useState(null);
 const [preview,setPreview]=useState(false);
 const [address,setAddress]=useState(null),[menu,setMenu]=useState(null),[dialog,setDialog]=useState(null),[value,setValue]=useState(''),[busy,setBusy]=useState(false);
 const key=useRef(1),anchor=useRef(null),previous=useRef(''),shell=useRef(null);
 // One resolution listener per Explorer, even in folders with thousands of icons.
 const [scale,setScale]=useState(window.devicePixelRatio||1);
 useEffect(()=>{
  const media=window.matchMedia('(resolution: '+scale+'dppx)');
  const changed=()=>setScale(window.devicePixelRatio||1);
  media.addEventListener('change',changed);
  window.addEventListener('resize',changed);
  changed();
  return()=>{
   media.removeEventListener('change',changed);
   window.removeEventListener('resize',changed);
  };
 },[scale]);
 const searchInput=useRef(null),searchSent=useRef(null);
 const term=query.trim();
 const changeQuery=value=>{
  setQuery(value);
  setSelected([]);
  anchor.current=null;
 };
 const clearSearch=()=>{
  changeQuery('');
  shell.current?.focus();
 };
 useEffect(()=>{
  if(data.path.startsWith('::'))return;
  if(!term){
   // Cancel a running search even when its first response has not arrived.
   if(data.search||searchSent.current===data.path)send('file-navigate',{path:data.path,hidden});
   searchSent.current=null;
   return;
  }
  if(term===data.search)return;
  const timer=setTimeout(()=>{
   searchSent.current=data.path;
   send('file-search',{query:term,hidden});
  },350);
  return()=>clearTimeout(timer);
 },[term,data.path,data.search,hidden]);
 useEffect(()=>{if(menu?.kind==='context')document.querySelector('.context-menu button:not(:disabled)')?.focus();},[menu]);
 useEffect(()=>{setBusy(false);setTabs(ts=>ts.map(t=>t.id===active?{...t,path:data.path,title:data.title,history:t.history.map((p,i)=>i===t.index?data.path:p)}:t));if(previous.current!==data.path){setSelected([]);setQuery('');previous.current=data.path;shell.current?.focus();}},[data]);
 useEffect(()=>{const handler=e=>{if(e.detail.type==='file-transfer')setTransfer(e.detail.transfer);if(e.detail.type==='file-loading')setBusy(true);if(['error','file-loaded'].includes(e.detail.type))setBusy(false);};window.addEventListener('desktop-message',handler);return()=>window.removeEventListener('desktop-message',handler);},[]);
 const tab=tabs.find(t=>t.id===active)||tabs[0];
 const navigate=(path,history=true)=>{if(history)setTabs(ts=>ts.map(t=>t.id===active?{...t,path,history:[...t.history.slice(0,t.index+1),path],index:t.index+1}:t));setMenu(null);setAddress(null);requestAnimationFrame(()=>shell.current?.focus());send('file-navigate',{path,hidden});};
 const travel=direction=>{const index=tab.index+direction;if(index<0||index>=tab.history.length)return;setTabs(ts=>ts.map(t=>t.id===active?{...t,index}:t));navigate(tab.history[index],false);};
 const newTab=path=>{const id=++key.current;setTabs(ts=>[...ts,{id,path,title:'Home',history:[path],index:0}]);setActive(id);send('file-navigate',{path,hidden});};
 const closeTab=(e,id)=>{e.stopPropagation();if(tabs.length===1){send('close');return;}const rest=tabs.filter(t=>t.id!==id);setTabs(rest);if(active===id){const next=rest[rest.length-1];setActive(next.id);send('file-navigate',{path:next.path,hidden});}};
 // Use the quick local filter only until the worker has matched this query.
 // Python casefold handles names such as Straße that toLowerCase misses.
 const entries=useMemo(()=>{
  const matches=term && term!==data.search ? nameMatcher(term) : null;
  const rows=matches?data.entries.filter(e=>matches(e.name)):data.entries.slice();
  const computer=data.path==='::computer';
  return rows.sort((a,b)=>{
   if(computer&&a.path!==b.path){
    if(a.path==='/')return -1;
    if(b.path==='/')return 1;
   }
   if(a.folder!==b.folder)return Number(b.folder)-Number(a.folder);
   if(sort==='date')return b.modified-a.modified;
   if(sort==='size')return (b.total||b.size||0)-(a.total||a.size||0);
   const driveOrder=computer?(a.driveLetter||'~').localeCompare(b.driveLetter||'~'):0;
   return driveOrder||a.name.localeCompare(b.name);
  });
 },[data.entries,data.path,data.search,term,sort]);
 // A refresh can remove items even without a path change. Use only visible
 // paths for commands, details, selection counts and the Shift-click anchor.
 const visible=useMemo(()=>new Map(entries.map(item=>[item.path,item])),[entries]);
 const selected=selection.filter(path=>visible.has(path));
 const selectedPaths=new Set(selected);
 const chosen=selected.map(path=>visible.get(path));
 useEffect(()=>{
  if(selected.length!==selection.length)setSelected(selected);
  if(!visible.has(anchor.current))anchor.current=null;
 },[selection,visible]);
 const canRename=chosen.length===1&&(!data.path.startsWith('::')||data.path==='::computer');
 const fileAction=action=>{
  setMenu(null);
  if(!selected.length&&!['new-folder','paste'].includes(action))return;
  if(data.path.startsWith('::')&&['trash','cut','new-folder','paste'].includes(action))return;
  if(action==='new-folder'){
   setValue('New folder');setDialog('new-folder');
  }else if(action==='rename'){
   if(!canRename)return;
   setValue(chosen[0].label||chosen[0].name);
   setDialog(data.path==='::computer'?'rename-drive':'rename');
  }else if(action==='properties'){
   setDialog('properties');
  }else send('file-'+action,{paths:selected,path:selected[0]});
 };
 const open=item=>item.folder?navigate(item.path):send('file-open',{path:item.path});
 const select=(e,item)=>{if(e.shiftKey&&visible.has(anchor.current)){const a=entries.findIndex(x=>x.path===anchor.current),b=entries.findIndex(x=>x.path===item.path);setSelected(entries.slice(Math.min(a,b),Math.max(a,b)+1).map(x=>x.path));}else if(e.ctrlKey){setSelected(s=>s.includes(item.path)?s.filter(p=>p!==item.path):[...s,item.path]);anchor.current=item.path;}else {setSelected([item.path]);anchor.current=item.path;}};
 const context=(e,item)=>{e.preventDefault();e.stopPropagation();if(item&&!selectedPaths.has(item.path)){setSelected([item.path]);anchor.current=item.path;}if(!item){setSelected([]);anchor.current=null;}setMenu({kind:'context',x:Math.max(8,Math.min(e.clientX,innerWidth-292)),y:Math.max(8,Math.min(e.clientY,innerHeight-400))});};
 const toolbar=(name,label,fn,disabled=false)=> <button title={label} aria-label={label} disabled={disabled} onClick={fn}><Glyph name={name}/></button>;
 const parent=data.path.startsWith('::')?null:data.path.replace(/\/?[^/]+\/?$/,'')||'/';
 const crumbs=data.path.startsWith('::')?[{name:data.title,path:data.path}]:[{name:'This PC',path:'::computer'},...data.path.split('/').filter(Boolean).map((name,i,parts)=>({name,path:'/'+parts.slice(0,i+1).join('/')}))];
 return <main ref={shell} className={'explorer-shell'+(data.maximized?' maximized':'')+(data.focused===false?' inactive':'')} tabIndex={0} onClick={()=>setMenu(null)} onKeyDown={e=>{
  if(transfer)return;
  if(dialog){if(e.key==='Escape'){e.preventDefault();setDialog(null);}return;}
  if((e.ctrlKey&&['f','e'].includes(e.key.toLowerCase()))||e.key==='F3'){
   e.preventDefault();setMenu(null);searchInput.current?.focus();searchInput.current?.select();return;
  }
  if(e.key==='Escape'&&e.target===searchInput.current&&!e.isComposing){
   e.preventDefault();clearSearch();return;
  }
  if((e.ctrlKey&&e.key.toLowerCase()==='l')||(e.altKey&&e.key.toLowerCase()==='d')||e.key==='F4'){
   e.preventDefault();setAddress(data.path.startsWith('::')?'':data.path);
   requestAnimationFrame(()=>{const input=shell.current?.querySelector('.address input');input?.focus();input?.select();});return;
  }
  if(e.target.matches('input'))return;
  // Let the focused control handle Enter instead of opening a selected file.
  if(e.key==='Enter'&&e.target.closest('button,[role=button]'))return;
  const ctrl=e.ctrlKey;let handled=true;
  if(ctrl&&e.key.toLowerCase()==='a')setSelected(entries.map(x=>x.path));
  else if(ctrl&&e.shiftKey&&e.key.toLowerCase()==='c')fileAction('copy-path');else if(ctrl&&e.key.toLowerCase()==='c')fileAction('copy');else if(ctrl&&e.key.toLowerCase()==='x')fileAction('cut');else if(ctrl&&e.key.toLowerCase()==='v')fileAction('paste');
  else if(ctrl&&e.key.toLowerCase()==='t')newTab('::home');else if(ctrl&&e.key.toLowerCase()==='w')closeTab(e,active);
  else if(e.altKey&&e.key.toLowerCase()==='p'){setPreview(!preview);setDetails(false);}
  else if(e.altKey&&e.key==='Enter')fileAction('properties');else if(e.key==='F2')fileAction('rename');else if(e.key==='F5')navigate(data.path,false);else if(e.key==='Delete')fileAction('trash');else if(e.key==='Enter'&&chosen[0])open(chosen[0]);
  else if(e.altKey&&e.key==='ArrowLeft')travel(-1);else if(e.altKey&&e.key==='ArrowRight')travel(1);else if(e.altKey&&e.key==='ArrowUp'&&parent)navigate(parent);
  else if(['ArrowDown','ArrowUp','Home','End'].includes(e.key)&&entries.length){const current=entries.findIndex(x=>x.path===selected[selected.length-1]);const next=e.key==='Home'?0:e.key==='End'?entries.length-1:Math.max(0,Math.min(entries.length-1,current+(e.key==='ArrowDown'?1:-1)));setSelected([entries[next].path]);document.querySelectorAll('.file-item')[next]?.focus();}
  else if(e.key==='Escape'){setDialog(null);setMenu(null);setSelected([]);}else handled=false;if(handled)e.preventDefault();
 }}>
 <header className="explorer-title" onMouseDown={e=>{if(e.button===0&&!e.target.closest('button,input'))send('file-move');}} onDoubleClick={e=>{if(!e.target.closest('button'))send('file-maximize');}}>
  <div className="explorer-tabs">{tabs.map(t=><button className={'explorer-tab '+(t.id===active?'active':'')} key={t.id} onClick={()=>{setActive(t.id);send('file-navigate',{path:t.path,hidden});}}>{t.path.startsWith('::')?<PlaceIcon name={t.path==='::home'?'home':'computer'} size={16}/>:<FileIcon item={{folder:true}} size={16}/>}<span>{t.title}</span><span role="button" tabIndex={0} aria-label={'Close '+t.title+' tab'} onClick={e=>closeTab(e,t.id)} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();closeTab(e,t.id);}}}><Glyph name="close" size={10}/></span></button>)}<button className="tab-add" aria-label="New tab" onClick={()=>newTab('::home')}><Glyph name="plus" size={16}/></button></div>
  <div className="window-controls">{toolbar('min','Minimize',()=>send('file-minimize'))}<MaximizeButton maximized={data.maximized} onMaximize={()=>send('file-maximize')}><Glyph name={data.maximized?'restore':'max'}/></MaximizeButton><button className="window-close" aria-label="Close window" onClick={()=>send('close')}><Glyph name="close" size={16}/></button></div>
 </header>
 <div className="explorer-addressbar"><div className="navigation-buttons">{toolbar('back','Back',()=>travel(-1),tab.index===0)}{toolbar('forward','Forward',()=>travel(1),tab.index===tab.history.length-1)}{toolbar('up','Up',()=>navigate(parent),!parent)}{toolbar('refresh','Refresh',()=>navigate(data.path,false))}</div>
 <div className="address" title="Click to edit or copy the folder path (Ctrl+L)" onClick={e=>{if(!e.target.closest('button,input'))setAddress(data.path.startsWith('::')?'':data.path);}} onDoubleClick={()=>setAddress(data.path.startsWith('::')?'':data.path)}><Glyph name={data.path==='::home'?'home':data.path==='::computer'?'desktop':'folder'} size={18}/>{address!==null?<input autoFocus aria-label="Folder address" value={address} onChange={e=>setAddress(e.target.value)} onFocus={e=>e.target.select()} onBlur={()=>setAddress(null)} onKeyDown={e=>{if(e.key==='Enter'){e.preventDefault();e.stopPropagation();if(address.trim())navigate(address);}if(e.key==='Escape'){e.preventDefault();e.stopPropagation();setAddress(null);shell.current?.focus();}}}/>:<div className="breadcrumbs">{crumbs.map((c,i)=><React.Fragment key={c.path}>{i>0&&<span>›</span>}<button title={i===crumbs.length-1?'Edit or copy folder path':c.path} onClick={()=>i===crumbs.length-1?setAddress(data.path.startsWith('::')?'':data.path):navigate(c.path)}>{c.name}</button></React.Fragment>)}</div>}</div>
 <div className="folder-search" onClick={e=>{if(!e.target.closest('button'))searchInput.current?.focus();}}>
  <input ref={searchInput} aria-label="Search this folder" aria-keyshortcuts="Control+F Control+E F3"
   title="Search this folder (Ctrl+F)" placeholder={'Search '+data.title} maxLength={260}
   value={query} onChange={e=>changeQuery(e.target.value)}/>
  {query?<button aria-label="Clear folder search" title="Clear search (Esc)" onClick={clearSearch}><Glyph name="close" size={12}/></button>:<Glyph name="search" size={16}/>}
 </div></div>
 <div className="explorer-commandbar"><button disabled={data.path.startsWith('::')} onClick={()=>fileAction('new-folder')}><Glyph name="plus"/><span>New</span><Glyph name="down" size={12}/></button><i/>{toolbar('cut','Cut',()=>fileAction('cut'),!selected.length||data.path.startsWith('::'))}{toolbar('copy','Copy',()=>fileAction('copy'),!selected.length)}{toolbar('paste','Paste',()=>fileAction('paste'),data.path.startsWith('::'))}{toolbar('rename','Rename',()=>fileAction('rename'),!canRename)}{toolbar('trash','Move to Recycle Bin',()=>fileAction('trash'),!selected.length||data.path.startsWith('::'))}<i/>
 <button onClick={e=>{e.stopPropagation();setMenu({kind:'sort',x:e.currentTarget.offsetLeft,y:142});}}><Glyph name="sort"/><span>Sort</span><Glyph name="down" size={12}/></button>
 <button onClick={e=>{e.stopPropagation();setMenu({kind:'view',x:e.currentTarget.offsetLeft,y:142});}}><Glyph name="view"/><span>View</span><Glyph name="down" size={12}/></button><i/>
 <button aria-label="More options" onClick={e=>{e.stopPropagation();setMenu({kind:'more',x:e.currentTarget.offsetLeft,y:142});}}><Glyph name="more"/></button><button className="details-toggle" aria-label="Preview pane" aria-pressed={preview} title="Preview pane (Alt+P)" onClick={()=>{setPreview(!preview);setDetails(false);}}><Glyph name="image"/><span>Preview</span></button><button aria-label="Details pane" aria-pressed={details} onClick={()=>{setDetails(!details);setPreview(false);}}><Glyph name="details"/><span>Details</span></button></div>
 <div className="explorer-workarea"><nav className="explorer-sidebar" aria-label="Folder navigation"><button className={data.path==='::home'?'selected':''} onClick={()=>navigate('::home')}><PlaceIcon name="home"/><span>Home</span></button>{(data.clouds||[]).map(c=><button key={'cloud:'+c.path} className={'cloud-place'+(data.path===c.path?' selected':'')} title={c.name} onClick={()=>navigate(c.path)}><span className="place-icon cloud"><ThemeIcon name={c.icon} size={16}/></span><span>{c.name}</span></button>)}<div className="side-divider"/>{data.places.map(p=><button key={p.path} className={data.path===p.path?'selected':''} onClick={()=>navigate(p.path)}><span className={'place-icon '+p.symbol}><PlaceIcon name={p.symbol}/></span><span>{p.name}</span><Glyph name="pin" size={12}/></button>)}<div className="side-divider"/><button className={data.path==='::computer'?'selected':''} onClick={()=>navigate('::computer')}><PlaceIcon name="computer"/><span>This PC</span></button><button onClick={()=>send('file-network')}><ThemeIcon name="network-workgroup" size={16}/><span>Network</span></button><button onClick={()=>send('file-trash-view')}><ThemeIcon name="user-trash" size={16}/><span>Recycle Bin</span></button></nav>
 <section className={'explorer-files '+view+(data.path==='::computer'?' computer-view':'')} aria-label="Files" onContextMenu={e=>context(e)} onClick={e=>{if(e.target===e.currentTarget)setSelected([]);}}>
 {data.path==='::home'&&<h2 className="quick-access-title">Quick access</h2>}{data.path==='::computer'&&<h2 className="drives-title"><Glyph name="down" size={12}/> Devices and drives</h2>}{busy&&<div className="file-progress"/>}{data.search&&data.limited&&<p className="folder-search-limit">Showing the first matches only. Type more of the name to narrow the search.</p>}
 {view==='details'&&data.path!=='::home'&&data.path!=='::computer'&&<div className="file-columns"><span onClick={()=>setSort('name')}>Name</span><span onClick={()=>setSort('date')}>Date modified</span><span>Type</span><span onClick={()=>setSort('size')}>Size</span></div>}
 <div className={data.path.startsWith('::')?'location-grid':'file-rows'}>{entries.map(item=><div role="option" aria-selected={selectedPaths.has(item.path)} tabIndex={0} className={'file-item '+(selectedPaths.has(item.path)?'selected':'')+(data.path.startsWith('::')?' location-card':'')} key={item.path} title={item.name} onClick={e=>select(e,item)} onDoubleClick={()=>open(item)} onContextMenu={e=>context(e,item)}>
 <span className="file-name"><FileIcon item={item} size={data.path.startsWith('::')?48:view==='icons'?(canThumbnail(item)?80:48):20}/><span title={item.within?item.path:item.name}>{item.name}{item.within&&<small className="file-within">{item.within}</small>}</span></span>{item.total?<span className="drive-info"><progress aria-label={item.name+' storage used'} className={item.free/item.total<.1?'low-space':''} max={item.total} value={item.total-item.free}/>{human(item.free)} free of {human(item.total)}</span>:!data.path.startsWith('::')&&<><span className="file-date">{item.date}</span><span className="file-type">{item.type}</span><span className="file-size">{human(item.size)}</span></>}
 </div>)}</div>{!entries.length&&<p className="folder-empty">{query?(busy?'Searching…':'No items match your search.'):'This folder is empty.'}</p>}</section>{preview&&<FilePreview item={chosen.length===1?chosen[0]:null} location={data.path} onClose={()=>setPreview(false)}/>}{details&&<aside className="explorer-details" aria-label="Item details"><h2>{chosen.length===1?chosen[0].name:chosen.length?chosen.length+' items selected':data.title}</h2>{chosen.length===1?<><FileIcon item={chosen[0]} size={64}/><dl><dt>Type</dt><dd>{chosen[0].type}</dd><dt>Location</dt><dd>{chosen[0].path}</dd>{!chosen[0].folder&&<><dt>Size</dt><dd>{human(chosen[0].size)}</dd></>}{chosen[0].date&&<><dt>Date modified</dt><dd>{chosen[0].date}</dd></>}</dl></>:<p>Select a file to see its details.</p>}</aside>}</div>
 <footer className="explorer-status"><span>{entries.length} {entries.length===1?'item':'items'}{selected.length>0?' · '+selected.length+' selected':''}</span><span>{selected.length===1&&!chosen[0]?.folder?human(chosen[0]?.size):''}</span><div/>{toolbar('view','Details view',()=>setView('details'))}{toolbar('image','Large icons',()=>setView('icons'))}<button className="file-resize" aria-label="Resize window" onMouseDown={()=>send('file-resize')}>◢</button></footer>
 {menu&&<div className={'explorer-menu'+(menu.kind==='context'?' context-menu':'')} role="menu" aria-label="Explorer menu" style={{left:menu.x,top:menu.y,maxHeight:'calc(100% - '+menu.y+'px - 8px)'}} onClick={e=>e.stopPropagation()} onKeyDown={e=>{e.stopPropagation();if(e.key==='Escape')setMenu(null);if(['ArrowDown','ArrowUp','Home','End'].includes(e.key)){e.preventDefault();const buttons=[...e.currentTarget.querySelectorAll('button:not(:disabled)')],index=buttons.indexOf(document.activeElement);buttons[e.key==='Home'?0:e.key==='End'?buttons.length-1:(index+(e.key==='ArrowUp'?-1:1)+buttons.length)%buttons.length]?.focus();}}}>

 {menu.kind==='context'&&<>{chosen.length>0?<>
 {!data.path.startsWith('::')&&<div className="context-tools" role="group" aria-label="Edit actions">{toolbar('cut','Cut',()=>fileAction('cut'))}{toolbar('copy','Copy',()=>fileAction('copy'))}{toolbar('paste','Paste',()=>fileAction('paste'))}{toolbar('rename','Rename',()=>fileAction('rename'),!canRename)}{toolbar('trash','Move to Recycle Bin',()=>fileAction('trash'))}</div>}
 <ContextItem icon="folder" label="Open" shortcut="Enter" onClick={()=>{open(chosen[0]);setMenu(null);}}/>
 {chosen.length===1&&chosen[0].folder&&<ContextItem icon="plus" label="Open in new tab" onClick={()=>{newTab(chosen[0].path);setMenu(null);}}/>}
 {chosen.length===1&&!chosen[0].folder&&<ContextItem icon="apps" label="Open with…" onClick={()=>fileAction('open-with')}/>}
 <div className="menu-separator"/>
 <ContextItem icon="copy" label="Copy as path" shortcut="Ctrl+Shift+C" onClick={()=>fileAction('copy-path')}/>
 <ContextItem icon="rename" label="Rename" shortcut="F2" disabled={!canRename} onClick={()=>fileAction('rename')}/>
 <div className="menu-separator"/>
 <ContextItem icon="details" label="Properties" shortcut="Alt+Enter" onClick={()=>fileAction('properties')}/>
 </>:<>
 <ContextItem icon="view" label="View" onClick={()=>setMenu({...menu,kind:'view'})}/>
 <ContextItem icon="sort" label="Sort by" onClick={()=>setMenu({...menu,kind:'sort'})}/>
 <ContextItem icon="refresh" label="Refresh" shortcut="F5" onClick={()=>navigate(data.path,false)}/>
 {!data.path.startsWith('::')&&<><div className="menu-separator"/><ContextItem icon="paste" label="Paste" shortcut="Ctrl+V" onClick={()=>fileAction('paste')}/><ContextItem icon="plus" label="New folder" onClick={()=>fileAction('new-folder')}/></>}
 </>}</>}
 {menu.kind==='sort'&&['name','date','size'].map(v=><button key={v} onClick={()=>{setSort(v);setMenu(null);}}>{sort===v?'✓ ':''}{v==='date'?'Date modified':v[0].toUpperCase()+v.slice(1)}</button>)}
 {menu.kind==='view'&&<>{['details','icons'].map(v=><button key={v} onClick={()=>{setView(v);setMenu(null);}}>{view===v?'✓ ':''}{v==='details'?'Details':'Large icons'}</button>)}<button onClick={()=>{setHidden(!hidden);send('file-navigate',{path:data.path,hidden:!hidden});setMenu(null);}}>{hidden?'✓ ':''}Hidden items</button></>}
 {menu.kind==='more'&&<><button onClick={()=>{send('file-workbench');setMenu(null);}}>Open dual-pane file tools</button><button onClick={()=>{send('file-native');setMenu(null);}}>Open in system file manager</button><button onClick={()=>{setAddress(data.path.startsWith('::')?'':data.path);setMenu(null);}}>Edit folder address</button></>}
 </div>}
 {dialog&&<div className="file-modal"><form role="dialog" aria-modal="true" aria-label={dialog==='properties'?'Properties':dialog.startsWith('rename')?'Rename':'New folder'} onSubmit={e=>{e.preventDefault();if(dialog==='properties'||(dialog.startsWith('rename')&&!canRename)){setDialog(null);return;}send('file-'+dialog,{name:value,path:selected[0]});setDialog(null);}}><h2>{dialog==='new-folder'?'New folder':dialog==='properties'?'Properties':'Rename'}</h2>
 {dialog==='properties'?<div className="properties">{chosen.map(item=><section key={item.path}><div className="properties-heading"><FileIcon item={item} size={40}/><strong>{item.name}</strong></div><div className="properties-tab">General</div><dl><dt>Type</dt><dd>{item.type}</dd>{item.filesystem&&<><dt>File system</dt><dd>{item.filesystem.toUpperCase()}</dd></>}{item.total!=null?<><dt>Used space</dt><dd>{human(item.total-item.free)}</dd><dt>Free space</dt><dd>{human(item.free)}</dd><dt>Capacity</dt><dd>{human(item.total)}</dd></>:!item.folder&&<><dt>Size</dt><dd>{human(item.size)}</dd></>}<dt>Location</dt><dd>{item.path}</dd>{item.date&&item.symbol!=='drive'&&<><dt>Modified</dt><dd>{item.date}</dd></>}</dl>{item.total!=null&&<progress aria-label="Drive storage used" max={item.total} value={item.total-item.free}/>}</section>)}</div>:<><input aria-label="Name" autoFocus maxLength={dialog==='rename-drive'?64:undefined} value={value} onChange={e=>setValue(e.target.value)} onFocus={e=>e.target.select()}/>{dialog==='rename-drive'&&<p className="rename-note">Change this drive’s display name in File Explorer.</p>}</>}
 <div className="dialog-buttons">{dialog!=='properties'&&<button type="button" onClick={()=>setDialog(null)}>Cancel</button>}<button className="primary" type="submit">{dialog==='properties'?'OK':'Save'}</button></div></form></div>}
 {transfer&&<TransferDialog job={transfer} onDismiss={()=>{setTransfer(null);requestAnimationFrame(()=>shell.current?.focus());}}/>}
 {!data.maximized&&<WindowEdges/>}
 {toast&&<div className="file-toast" role="alert">{toast}</div>}
 </main>;
}
