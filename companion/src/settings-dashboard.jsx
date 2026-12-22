import React from 'react';
import './settings-dashboard.css';

const hardware = [
 ['CPU','cpu','sky'], ['GPU','gpu','mint'], ['Memory','memory','lilac'], ['System disk','drive','amber']
];

// The native dashboard supplies [passed, action, target]. Only available
// checks are sent, and security updates and restart share the same target.
function checkText(action,health,meters){
 switch(action){
  case 'Review pending security updates':
   return ['Security updates','No security updates pending'+(health.last_check?' · '+health.last_check:'')];
  case 'Restart when your work is saved':
   return ['Restart status','No restart required'];
  case 'Review system disk space': {
   const free=meters?.resources?.['System disk']?.[1];
   return ['System disk space',free?free+' · More than 5 GiB required':'More than 5 GiB free'];
  }
  case 'Review desktop repair':
   return ['Desktop repair','The update recovery helper has no repairs flagged for review'];
  default:
   return [action,''];
 }
}

function HealthChecks({health,meters,checks,status,notices,go,Icon,Row}){
 const [expanded,setExpanded]=React.useState(false);
 return <>
  <button type="button" className="setting-row health-toggle" aria-expanded={expanded}
    aria-controls="health-results" onClick={()=>setExpanded(open=>!open)}>
   <span className="setting-row-icon tone-pulse"><Icon name="pulse"/></span>
   <span className="setting-row-text"><span>System health</span><small>{status}</small></span>
   <Icon name="down" size={16}/>
  </button>
  <div id="health-results" role="group" aria-label="System health checks" hidden={!expanded}>
   {checks.length?checks.map(([passed,action,target])=>{
    const [title,detail]=checkText(action,health,meters);
    return <Row key={action} title={title} detail={passed?detail:action}
      icon={target==='explorer'?'drive':target==='recovery'?'restorePoint':'refresh'}
      onClick={passed?undefined:()=>go(target==='explorer'?'storage':target)}>
     <span className={'health-result '+(passed?'passed':'review')}>
      <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor"
        strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
       <circle cx="8" cy="8" r="6.5"/><path d={passed?'m5 8 2 2 4-4':'M8 4.8v3.7M8 11v.1'}/>
      </svg>
      {passed?'Passed':'Review'}
     </span>
    </Row>;
   }):<div className="setting-row" role="status">{status}</div>}
  </div>
  {!expanded&&notices}
 </>;
}

export function Dashboard({page,overview={},go,Icon,Row,links,tool,shortcut,maintenance,device}){
 const {health,meters,restore}=overview;
 const checks=health?.checks||[];
 const warnings=checks.filter(([ok])=>!ok);
 const status=health===undefined?'Checking…':!checks.length?'Checks unavailable':
   warnings.length?(checks.length-warnings.length)+' of '+checks.length+' passed · '+warnings.length+' to review':
   checks.length+(checks.length===1?' check passed':' checks passed');
 const healthLink=<button className={'health-link'+(warnings.length?' review':'')} onClick={()=>go('diagnostics')}>
   <Icon name="pulse" size={25}/><span>System health<small>{status}</small></span>
 </button>;
 const notices=<div aria-live="polite">
   {warnings.map(([,title,key])=><Row key={title} title={title} icon="pulse"
     onClick={()=>go(key==='explorer'?'storage':key)}/>)}
 </div>;
 const live=<section aria-label="Live performance">
   <div className="dashboard-title"><h2>Live performance</h2>
    {page==='home'&&<button className="setting-text-link" onClick={()=>go('performance')}>View details <Icon name="forward" size={12}/></button>}
   </div>
   <div className="setting-card live-meters">
    {hardware.map(([key,icon,tone])=>{
     const [value,detail]=meters?.resources?.[key]||[];
     const name=key==='System disk'?'Storage':key;
     return <button key={key} className={'live-meter '+tone} title={detail}
       onClick={()=>go(key==='System disk'?'storage':page==='home'?'performance':'about')}>
       <span><Icon name={icon} size={19}/>{name}</span>
       <strong>{value==null?(meters===undefined?'…':'N/A'):value+'%'}</strong>
       <span className="meter-track" aria-hidden="true"><i style={{width:(value??0)+'%'}}/></span>
       {page==='performance'&&<small>{detail||'No reading'}</small>}
     </button>;
    })}
   </div>
 </section>;
 if(page==='performance')return <>{live}
   <h2 className="setting-section-title">Hardware sensors</h2>
   <div className="setting-card">
    <Row icon="cpu" title="Temperatures" detail={meters?.sensors?.[0]||'No reading'}/>
    <Row icon="gpu" title="Fan speeds" detail={meters?.sensors?.[1]||'No reading'}/>
   </div>
   <h2 className="setting-section-title">Startup</h2>
   <div className="setting-card">
    <Row title="Boot time" detail={health?.boot||'Unavailable'} icon="restorePoint"/>
    <Row title="Longest activation" detail={health?.slowest||'Unavailable'} icon="apps"/>
   </div>{links('about','Processor, memory and operating system','desktop')}</>;
 if(page==='diagnostics')return <>
   <div className="setting-card">
    <HealthChecks health={health} meters={meters} checks={checks} status={status}
      notices={notices} go={go} Icon={Icon} Row={Row}/>
    <Row title="Software and firmware" icon="refresh" detail={[health?.packages,health?.firmware].filter(Boolean).join(' · ')} onClick={()=>go('updates')}/>
    <Row title="Desktop protection" icon="restorePoint" detail={health?.backup} onClick={()=>go('recovery')}/>
    <Row title="Sync services" icon="folder" detail={health?.drives}/>
   </div>
   {links('performance','Live usage, temperature, fans and startup timing','cpu')}
   {links('hardware','Per-core temperatures, hardware errors and warranty reports','pulse')}
   {links('reliability','Seven-day history, crash reports and update failures','pulse')}
   {tool('events','Event Viewer','Inspect system, application and kernel logs','document')}
 </>;
 return <>{device(healthLink)}{notices}{live}
   <div className="dashboard-title"><h2>Maintenance</h2></div>
   <section aria-label="Maintenance" className="setting-card maintenance-list">
    {maintenance('recovery','Recovery',restore||'Desktop backups and restore points','restorePoint','Create restore point')}
    {maintenance('update-management','Software Update',health?.last_check||'Check available sources','refresh','Check for updates','updates')}
   </section>
   {shortcut}
 </>;
}
