import React from 'react';

const metric=(v,unit='')=>v==null?'—':v+unit;
const temp=v=>metric(v,' °C');
const title=s=>s?s[0].toUpperCase()+s.slice(1):'Unavailable';
const stamp=t=>new Date(t*1000).toLocaleString();
const day=s=>s?new Date(s+'T12:00:00').toLocaleDateString(undefined,{month:'long',day:'numeric',year:'numeric'}):'—';
const seconds=ms=>ms==null?'—':(ms/1000).toFixed(1)+' s';

export function Support({data}){
 if(!data?.plan)return null;
 return <div className="setting-card settings-specs">
   <h2>Support &amp; warranty</h2>
   <dl>{[['Support plan',data.plan+' · '+data.status],['Coverage ends',day(data.end)],
    ['Service tag',data.tag||'—'],['Express service code',data.code||'—'],
    ['Ship date',day(data.ship)],['Coverage starts',day(data.start)],['Country',data.country],
    ['Services',data.service]].map(([k,v])=><React.Fragment key={k}><dt>{k}</dt><dd>{v}</dd></React.Fragment>)}</dl>
   <p className="settings-note">Based on your saved coverage dates. Battery and accessory terms may differ.</p>
 </div>;
}

export function CpuProfiles({data,Row,action,busy}){
 if(!data||data.mode==='unavailable')return null;
 const modes={cool:'Turbo Boost off. Lower heat during long workloads.',
              balanced:'Turbo Boost with a 70% Intel performance ceiling.',
              performance:'Full Turbo Boost range. Higher temperatures are possible.'};
 return <section>
   <h2 className="setting-section-title">CPU profile</h2>
   <Row title="Intel Turbo Boost" icon="cpu" detail={modes[data.mode]||'Custom Intel performance limits'}>
    <select aria-label="CPU profile" disabled={busy||!data.installed} value={data.mode}
      onChange={e=>action('cpu-profile',e.target.value)}>
     {!modes[data.mode]&&<option value={data.mode}>Custom</option>}
     {Object.keys(modes).map(k=><option key={k} value={k}>{title(k)}</option>)}
    </select>
   </Row>
   <p className="settings-note">{data.installed?'At startup · '+title(data.saved)+'. Administrator approval is required to change CPU limits.':'Install the hardware service to save CPU profiles.'}</p>
   <h2 className="setting-section-title">System power and battery</h2>
 </section>;
}

function Trend({rows,now}){
 const path=i=>{
  let prev;
  return rows.map(row=>{
   const [t]=row,v=row[i];
   if(v==null){prev=null;return '';}
   const move=!prev||t-prev>32;
   prev=t;
   return (move?'M':'L')+((t-now+1800)/3)+','+(110-v);
  }).join('');
 };
 return <div className="hw-trend">
  <div><span>CPU package</span><span>Core 0</span><small>Last 30 minutes · °C</small></div>
  <div className="hw-plot">
   <div><small>100</small><small>50</small><small>0</small></div>
   <svg viewBox="0 0 600 110" preserveAspectRatio="none" role="img" aria-label="Peak package and Core 0 temperatures in 15-second intervals">
    {[10,60,110].map(y=><path key={y} stroke="#ffffff26" d={'M0 '+y+'H600'}/>)}
    {[1,2].map(i=><path key={i} fill="none" vectorEffect="non-scaling-stroke" strokeWidth="2" stroke={i===1?'var(--accent)':'#c2b7ff'} d={path(i)}/>)}
   </svg>
  </div>
  <div><small>30 min ago</small><small>15 min ago</small><small>Latest sample</small></div>
 </div>;
}

export function Hardware({info,links,Row,Icon,action,busy}){
 const v=info?.latest;
 if(!v)return <><Row title="Hardware monitoring" detail={info?'No samples available. Check the hardware service.':'Reading sensor history…'} icon="pulse"/>{links('power','CPU profile and battery settings','battery')}</>;
 const gpu=v.gpu,b=v.battery;
 const tiles=[['cpu','Package',temp(v.temp),'sky'],['pulse','Core 0',temp(v.cores['0']),'lilac'],
              ['cpu','CPU load',metric(v.busy,'%'),'mint'],['battery','CPU power',metric(v.watts,' W'),'amber']];
 return <div className="hw-details">
   <div className="dashboard-title"><small role="status">{info.running?'Recording every 5 seconds':'Recording paused or stale'} · {stamp(info.stamp)}</small>
    <button className="setting-button" disabled={busy} onClick={()=>action('hardware-export')}>Export warranty report</button>
   </div>
   <div className="setting-card">
    <div className="live-meters">{tiles.map(([icon,name,value,tone])=><div key={name} className={'live-meter '+tone}>
     <span><Icon name={icon} size={18}/>{name}</span><strong>{value}</strong></div>)}</div>
    <Trend rows={info.trend} now={info.stamp}/>
   </div>
   {links('power',title(v.profile)+' CPU profile · '+seconds(v.package_ms)+' of package throttling since boot','cpu')}
   <details className="setting-card"><summary>CPU cores and threads · {Object.keys(v.cores).length} sensors · {Object.keys(v.threads).length} threads</summary>
    <table><thead><tr><th>Core</th><th>Temp</th><th>Throttled since boot</th><th>Thread · Load · MHz</th></tr></thead>
    <tbody>{Object.entries(v.throttle).map(([id,ms])=><tr key={id}><td>{id}</td><td>{temp(v.cores[id])}</td><td>{seconds(ms)}</td>
     <td>{Object.entries(v.threads).filter(([,t])=>t[0]===id).map(([thread,[,load,freq]])=><div key={thread}>{thread} · {metric(load,'%')} · {metric(freq)}</div>)}</td></tr>)}</tbody></table>
   </details>
   <h2 className="setting-section-title">Temperatures by CPU profile · Last 24 hours</h2>
   <div className="setting-card">{info.profiles.map(([name,count,mean,peak,zero])=><Row key={name} title={title(name)+' · '+count+' samples'} icon="cpu"
    detail={'Package average '+temp(mean)+' · Peak '+temp(peak)+' · Core 0 peak '+temp(zero)}/>)}</div>
   <h2 className="setting-section-title">Components</h2>
   <div className="setting-card">
    <Row icon="gpu" title="Graphics" detail={Object.keys(gpu).length?[temp(gpu.temp),metric(gpu.busy,'% load'),metric(gpu.watts,' W')].join(' · '):'Asleep or unavailable'}/>
    <Row icon="pulse" title="Cooling fans" detail={Object.entries(v.fans).map(([k,n])=>k+' · '+n+' RPM').join('    /    ')||'No readings'}/>
    {Object.keys({...v.smart,...v.disks}).sort().map(key=>{
     const d=v.smart[key];
     return <Row key={key} icon="drive" title={key+' · '+temp(v.disks[key])} detail={d?
      [metric(d.percentage_used,'% of rated life used'),metric(d.media_errors,' media errors'),'Critical warning '+metric(d.critical_warning)].join(' · '):'SMART data unavailable'}/>;
    })}
    <Row icon="battery" title="Battery health" detail={b.health!=null?
     b.health+'% of design capacity · '+metric(b.cycles,' cycles')+' · '+b.full+' / '+b.design+' '+b.unit:'Unavailable'}/>
   </div>
   <h2 className="setting-section-title">Hardware events · Last seven days</h2>
   <div className="setting-card">
    <Row icon="pulse" title={'Machine-check recorder '+(info.ras?'active':'unavailable')}
      detail={'Kernel journal · '+(info.running?info.journal:'offline')+' · '+(info.events.length?'Latest recorded events':'No matching events recorded')}/>
    {info.events.map(([t,k,m],i)=><Row key={i} title={k+' · '+stamp(t)} detail={m} icon="document"/>)}
    {links('reliability','Review hardware, system and application events','pulse')}
    {links('about','Device specifications and support information','desktop')}
   </div>
   <p className="settings-note">Local history keeps 90 days of readings. Reports include a PDF, 24 hours of samples and up to 90 days of incident messages. Review them before sharing.</p>
 </div>;
}
