import React,{useEffect,useRef,useState} from 'react';
import {Glyph} from './explorer.jsx';
import {FilePreview} from './file-preview.jsx';
import {FileThumbnail,canThumbnail} from './file-thumbnail.jsx';
import './search-window.css';
const send=(action,payload={})=>window.webkit.messageHandlers.desktop.postMessage(JSON.stringify({action,...payload}));
let sequence=0;
const tabs=[['all','All'],['app','Apps'],['document','Documents'],['image','Photos'],['video','Videos'],['music','Music'],['folder','Folders'],['setting','Settings'],['archive','Archives'],['code','Code']];
const dates=[['any','Any time'],['today','Today'],['week','Past 7 days'],['month','Past month'],['year','Past year']];
const sorts=[['best','Best match'],['newest','Newest first'],['largest','Largest first']];
const labels={app:'App',folder:'Folder',setting:'Setting'};
const glyphs={image:'image',music:'music',folder:'folder'};
const SHOWN=100;

export function size(bytes){
 if(!Number.isFinite(bytes)||bytes<0)return '';
 const units=['bytes','KB','MB','GB','TB'];let i=0;
 while(bytes>=1024&&i<4){bytes/=1024;i++;}
 return `${i&&bytes<10?bytes.toFixed(1):Math.round(bytes)} ${units[i]}`;
}
export function folderLabel(path,home){return (home&&(path===home||path.startsWith(home+'/'))?'Home'+path.slice(home.length):path).split('/').filter(Boolean).slice(-3).join(' › ');}
function date(seconds){return new Date(seconds*1000).toLocaleDateString(undefined,{year:'numeric',month:'short',day:'numeric'});}
function describe(item,home){
 if(item.kind==='app')return item.description||'App';
 if(item.kind==='setting')return 'Settings';
 return [item.kind==='folder'?'Folder':item.ext?item.ext.toUpperCase():'File',folderLabel(item.description,home),item.inside?'Found inside the file':''].filter(Boolean).join(' · ');
}
// PDF covers and photos; a cloud file is drawn only when it is already on this PC.
function pictured(item){return item.kind==='file'&&canThumbnail(item);}
function Icon({item,size:pixels=32}){
 if(item.kind==='app')return <img src={item.icon} width={pixels} height={pixels} alt=""/>;
 const glyph=<Glyph name={item.kind==='setting'?'settings':glyphs[item.category]||'document'} size={Math.min(40,Math.round(pixels*.75))}/>;
 return pictured(item)?<FileThumbnail item={item} size={pixels} fallback={glyph}/>:<span className="search-glyph" style={{width:pixels,height:pixels}}>{glyph}</span>;
}

export function SearchWindow({data,toast}){
 const [query,setQuery]=useState(''),[tab,setTab]=useState('all'),[type,setType]=useState(''),[modified,setModified]=useState('any'),[sort,setSort]=useState('best');
 const [exact,setExact]=useState(false),[response,setResponse]=useState(null),[selected,setSelected]=useState(null),[revision,setRevision]=useState(0);
 const input=useRef(null),list=useRef(null),types=useRef([]),state=useRef({});
 const text=query.trim(),fileTab=!['app','setting'].includes(tab);
 state.current={query};
 useEffect(()=>{
  const receive=e=>{
   const message=e.detail;
   if(message.type==='show'){setQuery('');setTab('all');setType('');setModified('any');setSort('best');setExact(false);setSelected(null);setRevision(n=>n+1);setTimeout(()=>input.current?.focus(),40);}
   if(message.type==='search-refresh')setRevision(n=>n+1);
  };
  const escape=()=>{if(state.current.query){setQuery('');input.current?.focus();}else send('close');};
  window.addEventListener('desktop-message',receive);window.addEventListener('start-escape',escape);input.current?.focus();
  return()=>{window.removeEventListener('desktop-message',receive);window.removeEventListener('start-escape',escape);};
 },[]);
 // Results stay on screen until the next ones arrive, so typing never flickers.
 useEffect(()=>{
  const id=++sequence;
  const receive=e=>{if(e.detail.type==='search-results'&&e.detail.id===id){setResponse({...e.detail,query:text});if(!type&&e.detail.types&&!e.detail.searching)types.current=e.detail.types;}};
  window.addEventListener('desktop-message',receive);
  const timer=setTimeout(()=>send('search-query',{id,query:text,category:fileTab&&tab!=='all'?tab:null,skipFiles:!fileTab,ext:type||null,modified,sort,exact}),50);
  return()=>{clearTimeout(timer);window.removeEventListener('desktop-message',receive);send('search-cancel');};
 },[text,tab,type,modified,sort,exact,revision]);
 useEffect(()=>{setExact(false);setSelected(null);list.current?.scrollTo(0,0);},[text]);

 const all=response?.results||[],narrowed=type||modified!=='any';
 const apps=narrowed||!['all','app'].includes(tab)?[]:all.filter(i=>i.kind==='app').slice(0,tab==='app'?SHOWN:4);
 const settings=narrowed||!['all','setting'].includes(tab)?[]:all.filter(i=>i.kind==='setting').slice(0,tab==='setting'?SHOWN:3);
 const files=fileTab?all.filter(i=>['file','folder'].includes(i.kind)).slice(0,SHOWN):[];
 const sections=[[text?'Apps':'Recent apps',text?apps:(tab==='all'||tab==='app')&&!narrowed?data.recentApps||[]:[]],['Settings',settings],[text?'Files and folders':'Recent files',files]].filter(s=>s[1].length);
 const items=sections.flatMap(s=>s[1]),index=Math.max(0,items.findIndex(i=>i.key===selected)),item=items[index],grid=tab==='image';
 const open=(result,location=false)=>result&&(result.recent?send('launch',{id:result.id}):send(location?'search-location':'search-open',{key:result.key}));
 const move=next=>{setSelected(items[next].key);requestAnimationFrame(()=>list.current?.querySelector('[aria-selected=true]')?.scrollIntoView({block:'nearest'}));};
 const keys=e=>{
  if(e.target.tagName==='SELECT'||!items.length)return;
  const columns=grid?Math.max(1,Math.floor((list.current.clientWidth-8)/132)):1;
  const step={ArrowDown:columns,ArrowUp:-columns,...(grid&&!query?{ArrowRight:1,ArrowLeft:-1}:{})}[e.key];
  if(step){e.preventDefault();move(Math.max(0,Math.min(items.length-1,index+step)));}
  else if(e.key==='Enter'&&(e.target===input.current||e.target===list.current)){e.preventDefault();open(item,e.ctrlKey);}
 };
 const choose=id=>{setTab(id);setType('');types.current=[];setSelected(null);input.current?.focus();};
 const offered=[...new Set([...(type?[type]:[]),...types.current])];
 const waiting=!response||response.searching;
 const status=response?.error?'Search is unavailable: '+response.error:waiting&&!items.length?'Searching…':
  !items.length?(text?'Nothing found. Try fewer words or another file type.':'No recent files yet.'):
  response?.partial?'No file has every word. These match most of them.':text?`${items.length}${files.length===SHOWN||response?.limited?'+':''} ${items.length===1?'result':'results'}`:'';
 return <main className="start-shell search-window" onKeyDown={keys} data-searching={!!waiting} data-query={response?.query} data-milliseconds={response?.milliseconds}>
  <header className="search-top">
   <div className="search-box search-window-box"><Glyph name="search" size={18}/>
    <input ref={input} aria-label="Search apps, files, folders and settings" placeholder="Search everything, for example: resume + pdf" value={query} maxLength={160} onChange={e=>setQuery(e.target.value)} role="combobox" aria-expanded="true" aria-controls="search-list" aria-activedescendant={item?'search-item-'+index:undefined}/>
    {query&&<button aria-label="Clear search" className="icon-button" onClick={()=>{setQuery('');input.current.focus();}}>×</button>}</div>
   <nav className="search-tabs" aria-label="Search categories">{tabs.map(([id,label])=><button key={id} aria-pressed={tab===id} onClick={()=>choose(id)}>{label}</button>)}</nav>
   {fileTab&&<div className="search-narrow">
    <div role="group" aria-label="File types" className="search-types">{offered.map(ext=><button key={ext} aria-pressed={type===ext} onClick={()=>{setType(type===ext?'':ext);setSelected(null);input.current?.focus();}}>{ext.toUpperCase()}</button>)}</div>
    <select aria-label="Modified date" value={modified} onChange={e=>setModified(e.target.value)}>{dates.map(([id,label])=><option key={id} value={id}>{label}</option>)}</select>
    <select aria-label="Sort by" value={sort} onChange={e=>setSort(e.target.value)}>{sorts.map(([id,label])=><option key={id} value={id}>{label}</option>)}</select>
   </div>}
  </header>
  <div className="search-notes" role="status">
   {response?.corrected&&<span>Showing results for <strong>{response.corrected}</strong>. <button onClick={()=>setExact(true)}>Search for “{text}” instead</button></span>}
   {response?.understood?.length>0&&!type&&!exact&&<span>Showing only <strong>{response.understood.join(', ')}</strong>. <button onClick={()=>setExact(true)}>Search for those words instead</button></span>}
   {response?.indexing&&<span>Learning where your files are. More results will appear in a minute.</span>}
   <span>{status}</span>
  </div>
  <div className="search-columns">
   <div id="search-list" ref={list} className={'search-list'+(grid?' grid':'')} role="listbox" aria-label="Search results" tabIndex={-1}>
    {sections.map(([title,rows])=><section key={title} role="group" aria-label={title}>{(sections.length>1||!text)&&<h2>{title}</h2>}<div className="search-rows">{rows.map(result=>{
     const position=items.indexOf(result),current=position===index;
     return <div key={result.key} id={'search-item-'+position} role="option" aria-selected={current} className="search-row" title={result.path||result.name} onClick={()=>result.kind==='app'||result.kind==='setting'?open(result):setSelected(result.key)} onDoubleClick={()=>result.path&&open(result)}>
      <Icon item={result} size={grid?116:32}/><span className="search-row-text"><strong>{result.name}</strong>{!grid&&<small>{describe(result,data.home)}</small>}</span>{!grid&&result.kind==='file'&&<time>{date(result.modified)}</time>}</div>;})}</div></section>)}
   </div>
   {item&&<aside className="search-detail" aria-label="Selected result">
    {!(item.kind==='file')&&<div className="search-detail-icon"><Icon item={item} size={64}/></div>}
    {item.kind==='file'?<FilePreview item={item} location={text} actionPrefix="search"/>:<h2>{item.name}</h2>}
    <dl>{item.path?<><div><dt>Type</dt><dd>{item.folder?'Folder':item.ext?item.ext.toUpperCase()+' file':'File'}</dd></div>{!item.folder&&<div><dt>Size</dt><dd>{size(item.size)}</dd></div>}<div><dt>Modified</dt><dd>{date(item.modified)}</dd></div><div><dt>Folder</dt><dd>{item.description}</dd></div></>:<div><dt>{labels[item.kind]}</dt><dd>{item.description}</dd></div>}</dl>
    <div className="search-actions"><button className="primary" onClick={()=>open(item)}>Open</button>{item.path&&<><button onClick={()=>open(item,true)}>Open file location</button><button onClick={()=>send('search-copy-path',{key:item.key})}>Copy path</button></>}</div>
   </aside>}
  </div>
  <footer className="search-foot"><span>Enter opens · Ctrl+Enter shows the folder</span><button onClick={()=>send('settings',{page:'search-start'})}>Search settings</button></footer>
  {toast&&<div className="toast" role="alert">{toast}</div>}
 </main>;
}
