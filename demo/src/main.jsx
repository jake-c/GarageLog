import React,{useEffect,useState} from 'react';
import {createRoot} from 'react-dom/client';
import {api,due,fmt,isPreview,money,name,readDate,title,today} from './data.js';
import {serviceCalendar} from './calendar.js';
import {garageExport} from './garage-export.js';
import {IMPORT_LIMIT,inspectGarageExport} from './garage-import.js';
import './style.css';

const paths={garage:'M3 10L12 3l9 7v10H3z M8 20v-7h8v7',car:'M5 17v2m14-2v2M3 13l2-5a2 2 0 012-1h10a2 2 0 012 1l2 5v4H3zm0 0h18M6 15h1m10 0h1',clock:'M12 7v5l4 2 M12 22a10 10 0 100-20 10 10 0 000 20z',wrench:'M14.7 6.3a4.5 4.5 0 01-5.6 5.6L4 17a2.1 2.1 0 003 3l5.1-5.1a4.5 4.5 0 005.6-5.6l-3.1 3.1-3-3z',flag:'M4 22V3h13l-2 4 2 4H4',plus:'M12 5v14M5 12h14',chev:'M9 18l6-6-6-6',arrow:'M5 12h14m-6-6 6 6-6 6',gauge:'M4 18a9 9 0 1116 0z M12 15l4-5',close:'M6 6l12 12M18 6L6 18',check:'M5 12l4 4L19 6',logout:'M11 4H4v16h7m4-12 4 4-4 4m-6-4h10',search:'M21 21l-5-5m2-5a7 7 0 11-14 0 7 7 0 0114 0z'};
function Icon({type,size=20}){return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[type]}/></svg>}
function Blueprint(){return <svg className="blueprint" viewBox="0 0 420 190" aria-hidden="true">
  <defs><pattern id="grid" width="17" height="17" patternUnits="userSpaceOnUse"><path d="M17 0H0v17" fill="none" stroke="#75a394" strokeOpacity=".18"/></pattern></defs>
  <path fill="url(#grid)" d="M0 0h420v190H0z"/>
  <g fill="none" stroke="#9bd0b5" strokeWidth="1.2" strokeLinejoin="round">
  <path d="M30 123l10-17 41-9 34-38 121-4 58 38 54 8 29 14 8 27-35 5m-63 0H132m-61 0-45-4v-12z"/>
  <path d="M87 96l33-30 53-2v32zm95-32 52-2 45 32-97 2zM31 123h26m308-6h13m-326-12 48-3 3 16m74-19 2 41m111-45 3 16m-125 0h-17m119 0h-17m-131 36h171M39 159h328M31 174h350"/>
  <circle cx="101" cy="144" r="29"/><circle cx="101" cy="144" r="18"/><circle cx="101" cy="144" r="5"/>
  <circle cx="318" cy="144" r="29"/><circle cx="318" cy="144" r="18"/><circle cx="318" cy="144" r="5"/>
  <path opacity=".42" d="M101 16v160m217-160v160M22 96h372M101 34h217m-217-5v10m217-10v10"/>
  </g><text x="181" y="26" fill="#9bd0b5" fontSize="9" fontFamily="monospace" letterSpacing="3">GL / 001</text>
</svg>}
const nav=[['Overview','garage'],['Service history','wrench'],['Problems','flag']];
function Button({children,icon,onClick,kind='primary',type='button',disabled}){return <button type={type} className={'btn '+kind} onClick={onClick} disabled={disabled}>{icon&&<Icon type={icon} size={17}/>} {children}</button>}
function Field({label,children,wide=false}){return <label className={wide?'wide':''}>{label}{children}</label>}
const input=(key,opts={})=><input name={key} {...opts}/>;
const notes=(key,placeholder)=><textarea name={key} rows="3" maxLength="2000" placeholder={placeholder}/>;
const fd=e=>Object.fromEntries(new FormData(e.currentTarget));
function Blank({icon='garage',heading,text,children}){return <div className="empty"><Icon type={icon} size={31}/><h3>{heading}</h3><p>{text}</p>{children}</div>}
function downloadFile(contents,type,filename){
  const url=URL.createObjectURL(new Blob([contents],{type}));
  const a=document.createElement('a');
  a.href=url;
  a.download=filename;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function ImportGarage({busy,error,onImport,onCancel,onFileChange}){
  const [staged,setStaged]=useState(null),[reading,setReading]=useState(false),[fileError,setFileError]=useState('');
  async function read(e){
    const file=e.target.files?.[0];
    setStaged(null);setFileError('');onFileChange();
    if(!file)return;
    setReading(true);
    try{
      if(file.size>IMPORT_LIMIT)throw new Error('Choose a garage export smaller than 64 KiB.');
      setStaged(inspectGarageExport(await file.text()));
    }catch(e){setFileError(e.message||'Could not read this file.')}
    finally{setReading(false)}
  }
  return <div className="form">
    <p className="wide">Copy a JSON export into this empty account. Nothing will be saved until you confirm. Preview exports may contain fictional sample vehicles.</p>
    <Field label="Garage export file" wide><input type="file" accept=".json,application/json" onChange={read} disabled={busy||reading}/></Field>
    {reading&&<p role="status" className="wide">Reading export…</p>}
    {staged&&<div className="wide"><p><strong>{staged.vehicles.length} vehicle(s), {staged.services} service record(s), {staged.problems} problem(s)</strong></p><ul>{staged.vehicles.map((v,i)=><li key={i}>{v}</li>)}</ul><p>Only import if these are the records you want in this account.</p></div>}
    {(fileError||error)&&<p role="alert" className="error wide">{fileError||error}</p>}
    <div className="form-actions wide"><Button kind="outline" onClick={onCancel} disabled={busy}>Cancel</Button><Button icon="check" disabled={busy||reading||!staged} onClick={()=>onImport(staged.data)}>{busy?'Importing…':'Confirm import'}</Button></div>
  </div>
}
function App(){
  const [user,U]=useState(undefined),[vehicles,V]=useState([]),[selected,S]=useState(''),[tab,T]=useState('Overview'),[modal,M]=useState(null),[err,E]=useState(''),[busy,B]=useState(false),[toast,N]=useState(''),[query,Q]=useState(''),[filter,F]=useState('All'),[register,R]=useState(false),[loadError,L]=useState('');
  const [allowSignup,setAllowSignup]=useState(true);
  const [garageLoaded,setGarageLoaded]=useState(false);
  const getGarage=()=>api('/garage').then(garage=>{V(garage);setGarageLoaded(true)});
  useEffect(()=>{api('/session').then(async s=>{setAllowSignup(s.allowSignup!==false);U(s.user);if(s.user)await getGarage()}).catch(e=>{L(e.message);U(null)})},[]);
  useEffect(()=>{if(!toast)return;const timer=setTimeout(()=>N(''),3200);return()=>clearTimeout(timer)},[toast]);
  const vehicle=vehicles.find(x=>x.id===selected) || vehicles[0];
  const allDue=vehicles.flatMap(v=>due(v).map(r=>({...r,vehicle:v})));
  const urgent=allDue.filter(r=>r.level!=='Scheduled').length;
  const open=vehicles.reduce((s,v)=>s+v.problems.filter(r=>r.status==='open').length,0);
  const total=vehicles.reduce((s,v)=>s+v.maintenance.length,0);
  const choose=(t,v)=>{T(t);Q('');F('All');if(v)S(v.id)};
  const show=(type,data)=>{E('');M({type,data})};
  async function run(fn,success,view){B(true);E('');try{await fn();if(success)N(success);if(view)choose(view);M(null)}catch(e){E(e.message||'Please try again.')}finally{B(false)}}
  async function auth(e){e.preventDefault();const d=fd(e);await run(async()=>{const s=await api(register?'/register':'/login','POST',d);U(s.user);await getGarage()},register?'Your garage is ready.':'Welcome back.')}
  async function submit(e){e.preventDefault();const d=fd(e), type=modal.type;
    const base=vehicle?'/vehicles/'+vehicle.id:'';
    let url,method='POST',body,message,view;
    if(type==='vehicle'){url='/vehicles';body={...d,year:Number(d.year),mileage:Number(d.mileage)};message='Vehicle added.';view='Overview'}
    if(type==='editVehicle'){url=base;method='PATCH';body={...d,year:Number(d.year)};message='Vehicle details saved.'}
    if(type==='mileage'){url=base;method='PATCH';body={mileage:Number(d.mileage)};message='Odometer updated.'}
    if(type==='maintenance'){url=base+'/maintenance';body={...d,mileage:Number(d.mileage),nextMileage:d.nextMileage?Number(d.nextMileage):null,costCents:d.cost?Math.round(Number(d.cost)*100):null};delete body.cost;message='Service logged.';view='Service history'}
    if(type==='problem'){url=base+'/problems';body=d;message='Problem added.';view='Problems'}
    if(type==='editProblem'){url=base+'/problems/'+modal.data.id;method='PATCH';body=d;message='Problem details saved.'}
    if(type==='resolve'){url=base+'/problems/'+modal.data.id;method='PATCH';body={status:modal.data.status==='open'?'resolved':'open',resolution:d.resolution};message='Problem updated.'}
    await run(async()=>{const r=await api(url,method,body);await getGarage();if(type==='vehicle'&&r.id)S(r.id)},message,view);
  }
  async function importGarage(data){
    if(isPreview||!garageLoaded||vehicles.length||busy)return;
    await run(async()=>{
      await api('/garage/import','POST',data);
      try{await getGarage();N('Garage imported.')}
      catch{setGarageLoaded(false);N('Garage imported. Reload the page to see your records.')}
      S('');choose('Overview');
    });
  }
  function exportData(){
    const {contents,filename}=garageExport(vehicles,isPreview);
    downloadFile(contents,'application/json',filename);
    N('Garage exported.');
  }
  function exportCalendar(record){
    const calendar=serviceCalendar(record,name(record.vehicle));
    if(!calendar){N('A valid service due date is required.');return}
    downloadFile(calendar,'text/calendar;charset=utf-8','garagelog-service.ics');
    N('Calendar file ready. Open it in your calendar to add the event.');
  }
  if(user===undefined)return <div className="auth-shell"><p>Opening GarageLog…</p></div>;
  if(!user)return <div className="auth-shell"><form className="auth-card" onSubmit={auth}><div className="brand auth-brand"><span className="brand-icon"><Icon type="wrench"/></span>GarageLog</div><p className="kicker">YOUR VEHICLE WORKSPACE</p><h1>{register?'Open your garage':'Welcome back.'}</h1><p>Keep every service and repair in one place.</p><Field label="Email">{input('email',{type:'email',required:true,autoComplete:'email'})}</Field><Field label="Password">{input('password',{type:'password',required:true,minLength:10,maxLength:128,autoComplete:register?'new-password':'current-password'})}</Field>{(err||loadError)&&<p className="error" role="alert">{err||loadError}</p>}<Button type="submit" icon="arrow" disabled={busy}>{register?'Create account':'Sign in'}</Button>{allowSignup?<button type="button" className="text-btn" onClick={()=>{R(!register);E('')}}>{register?'Already have an account? Sign in':'New here? Create an account'}</button>:<small>New accounts are closed.</small>}</form></div>;
  const list=(tab==='Service history'?vehicle?.maintenance:vehicle?.problems)||[];
  const visible=[...list].filter(r=>(filter==='All'|| r.status===filter)&&[r.title,r.notes,r.hypotheses,r.resolution].join(' ').toLowerCase().includes(query.toLowerCase())).sort((a,b)=>b.date.localeCompare(a.date));
  const status=(s)=> <span className={'pill '+(s==='Due now'||s==='Open'?'warm':s==='Due soon'?'gold':s==='Resolved'?'mint':'')}>{s}</span>;
  return <div className="app">
    <aside className="rail">
      <div className="brand"><span className="brand-icon"><Icon type="wrench" size={22}/></span><div>GarageLog<small>VEHICLE WORKSPACE</small></div></div>
      <p className="rail-label">WORKSPACE</p>
      <nav>{nav.map(([t,i])=><button key={t} className={tab===t?'active':''} aria-current={tab===t?'page':undefined} onClick={()=>choose(t)}><Icon type={i} size={18}/>{t}</button>)}</nav>
      <p className="rail-label cars-label">YOUR VEHICLES</p>
      <div className="rail-cars">{vehicles.map(v=><button key={v.id} className={vehicle?.id===v.id?'picked':''} onClick={()=>choose('Overview',v)}><Icon type="car" size={18}/><span>{name(v)}<small>{[v.year,v.make,v.model].join(' ')}</small></span></button>)}</div>
      <button className="rail-add" onClick={()=>show('vehicle')}><Icon type="plus" size={17}/> Add vehicle</button>
      <div className="rail-bottom"><div className="avatar">{isPreview?'D':user.email[0].toUpperCase()}</div><div><b>{isPreview?'Preview mode':user.email}</b><small>{isPreview?'Sample data · this browser':'Local account'}</small></div>{!isPreview&&<button className="icon-btn" aria-label="Sign out" onClick={()=>run(async()=>{await api('/logout','POST',{});U(null);V([]);setGarageLoaded(false);S('');choose('Overview')})}><Icon type="logout" size={17}/></button>}</div>
    </aside>
    <main>
      <header className="top"><div><span>Workspace</span><Icon type="chev" size={14}/><b>{tab}</b></div>{isPreview&&<span className="demo-badge">● Interactive demo</span>}</header>
      <div className="content">
      {tab==='Overview' ? <>
        {vehicle&&<section className="mobile-service panel"><label>Quick actions for<select value={vehicle.id} onChange={e=>S(e.target.value)}>{vehicles.map(v=><option key={v.id} value={v.id}>{v.nickname?name(v)+' · '+title(v):title(v)}</option>)}</select></label><div className="mobile-service-actions"><Button icon="wrench" onClick={()=>show('maintenance')}>Log service</Button><Button kind="outline" icon="flag" onClick={()=>show('problem')}>Track problem</Button></div></section>}
        <section className="hero"><div><p className="kicker">THE DIGITAL SERVICE BAY</p><h1>My garage</h1><p>Every mile, every fix, all in one place.</p><Button icon="plus" onClick={()=>show('vehicle')}>Add vehicle</Button></div><Blueprint/></section>
        <div className="stats">{[['car','Vehicles',vehicles.length],['clock','Due now or soon',urgent],['flag','Open problems',open],['wrench','Services logged',total]].map(([i,label,n])=><div className="stat" key={i}><span className="stat-icon"><Icon type={i} size={19}/></span><span><strong>{n}</strong><small>{label}</small></span></div>)}</div>
        <div className="column-grid"><section className="panel"><div className="section-head"><div><p className="kicker">THE FLEET</p><h2>Your vehicles</h2></div><Button kind="ghost" icon="plus" onClick={()=>show('vehicle')}>Add</Button></div>
          {vehicles.length===0?<Blank heading="Your garage is empty" text="Add a vehicle to start keeping its history.">{!isPreview&&garageLoaded&&<Button kind="outline" onClick={()=>show('import')}>Import garage</Button>}</Blank>:vehicles.map(v=><article className={'car-card '+(vehicle?.id===v.id?'selected':'')} key={v.id}><button aria-label={'Select '+name(v)} className="car-select" aria-pressed={vehicle?.id===v.id} onClick={()=>choose('Overview',v)}><span className="car-icon"><Icon type="car" size={24}/></span><span><strong>{name(v)}</strong><small>{title(v)}</small></span><Icon type="chev" size={17}/></button><div className="car-foot"><span><Icon type="gauge" size={15}/> {fmt(v.mileage)} mi</span><button className="text-btn" onClick={()=>choose('Service history',v)}>View history <Icon type="arrow" size={14}/></button></div></article>)}
          </section><section className="panel"><div className="section-head"><div><p className="kicker">STAY AHEAD</p><h2>Upcoming service</h2></div><Icon type="clock" size={22}/></div>
          {allDue.length===0?<Blank icon="clock" heading="Nothing scheduled" text="Add a next service date or mileage when you log a service."/>:[...allDue].sort((a,b)=>['Due now','Due soon','Scheduled'].indexOf(a.level)-['Due now','Due soon','Scheduled'].indexOf(b.level)).map(r=><div className="due-row" key={r.id}><div><b>{r.title}</b><small>{name(r.vehicle)} · {r.miles==null?readDate(r.nextDate):r.miles<=0?fmt(-r.miles)+' mi over':fmt(r.miles)+' mi left'}{r.nextDate&&r.miles!==null?' · '+readDate(r.nextDate):''}</small>{r.nextDate&&<button type="button" className="text-btn" aria-label={'Add to calendar: '+r.title+' for '+name(r.vehicle)} onClick={()=>exportCalendar(r)}>Add to calendar</button>}</div>{status(r.level)}</div>)}
        </section></div>
        {vehicle&&<section className="quick panel"><div><p className="kicker">QUICK ACTIONS</p><h2>{name(vehicle)}</h2></div><div className="actions"><Button kind="outline" onClick={()=>show('editVehicle')}>Edit vehicle</Button><Button kind="outline" icon="gauge" onClick={()=>show('mileage')}>Update mileage</Button><span className="desktop-service"><Button kind="outline" icon="flag" onClick={()=>show('problem')}>Track a problem</Button></span><span className="desktop-service"><Button icon="wrench" onClick={()=>show('maintenance')}>Log service</Button></span></div></section>}
      </>:<>
        <section className="page-head"><p className="kicker">{tab==='Problems'?'DIAGNOSIS JOURNAL':'THE SERVICE BOOK'}</p><h1>{tab}</h1><p>{tab==='Problems'?'Capture symptoms, keep possible fixes separate, and record what actually worked.':'A searchable service record for each vehicle in your garage.'}</p></section>
        {vehicle?<section className="panel records"><div className="record-tools"><label>Vehicle<select value={vehicle.id} onChange={e=>S(e.target.value)}>{vehicles.map(v=><option key={v.id} value={v.id}>{name(v)}</option>)}</select></label><Button icon="plus" onClick={()=>show(tab==='Problems'?'problem':'maintenance')}>{tab==='Problems'?'Track a problem':'Log service'}</Button></div>
          <div className="filters"><label className="search"><Icon type="search" size={17}/><input aria-label="Search records" placeholder="Search records…" value={query} onChange={e=>Q(e.target.value)}/></label>{tab==='Problems'&&<select value={filter} onChange={e=>F(e.target.value)} aria-label="Problem status"><option>All</option><option value="open">Open</option><option value="resolved">Resolved</option></select>}</div>
          {!visible.length?<Blank icon={tab==='Problems'?'flag':'wrench'} heading={list.length?'No matching records':'Nothing here yet'} text={list.length?'Try a different search or filter.':'Add your first record to get started.'}/>:visible.map(r=><article className="record" key={r.id}><div className="record-head"><div><h3>{r.title}</h3><small>{readDate(r.date)}{r.mileage!=null?' · '+fmt(r.mileage)+' mi':''}</small></div>{r.status?status(r.status==='open'?'Open':'Resolved'):r.costCents!=null&&<b>{money(r.costCents)}</b>}</div>{r.notes&&<p>{r.notes}</p>}
          {r.hypotheses&&<div className="hypothesis"><b>Possible fixes</b><p>{r.hypotheses}</p></div>}{r.resolution&&<div className="hypothesis resolved"><b>What worked</b><p>{r.resolution}</p></div>}{r.status&&<div className="actions">{r.status==='open'&&<Button kind="outline" onClick={()=>show('editProblem',r)}>Edit</Button>}<Button kind="outline" icon={r.status==='open'?'check':'clock'} onClick={()=>show('resolve',r)}>{r.status==='open'?'Resolve problem':'Reopen'}</Button></div>}
          {!r.status&&(r.nextMileage!=null||r.nextDate)&&<small>Next: {r.nextMileage!=null?fmt(r.nextMileage)+' mi':''}{r.nextDate?(r.nextMileage!=null?' or ':'')+readDate(r.nextDate):''}</small>}</article>)}
        </section>:<section className="panel"><Blank heading="Add a vehicle first" text="Records are always attached to a vehicle."><Button icon="plus" onClick={()=>show('vehicle')}>Add vehicle</Button></Blank></section>}
      </>}
      <footer><span>{isPreview?'Preview with sample data. Changes stay in this browser.':'GarageLog · local demo'}</span><div><button className="text-btn" onClick={exportData}>Export garage</button>{isPreview&&<button className="text-btn" onClick={()=>show('reset')}>Reset sample data</button>}</div></footer>
      </div>
    </main>
    {toast&&<div className="toast" role="status"><Icon type="check" size={17}/>{toast}</div>}
    {modal&&<Dialog close={()=>{if(!busy)M(null)}} heading={{vehicle:'Add a vehicle',editVehicle:'Edit vehicle details',maintenance:'Log a service',problem:'Track a problem',editProblem:'Edit problem',mileage:'Update odometer',resolve:modal.data?.status==='open'?'Resolve problem':'Reopen problem',reset:'Reset the preview?',import:'Import garage'}[modal.type]}>
      {modal.type==='import'?<ImportGarage busy={busy} error={err} onImport={importGarage} onCancel={()=>M(null)} onFileChange={()=>E('')}/>:modal.type==='reset'?<><p>This replaces the vehicles and records saved in this browser with the starting samples.</p><Button disabled={busy} onClick={()=>run(async()=>{await api('/reset','POST',{});await getGarage();S('');choose('Overview')},'Sample data restored.')}>Reset sample data</Button></>:<form onSubmit={submit} className="form">
      {['vehicle','editVehicle'].includes(modal.type)&&<><Field label="Make">{input('make',{required:true,maxLength:55,placeholder:'Toyota',defaultValue:modal.type==='editVehicle'?vehicle.make:undefined})}</Field><Field label="Model">{input('model',{required:true,maxLength:55,placeholder:'4Runner',defaultValue:modal.type==='editVehicle'?vehicle.model:undefined})}</Field><Field label="Year">{input('year',{type:'number',required:true,min:1886,max:new Date().getFullYear()+2,placeholder:'2004',defaultValue:modal.type==='editVehicle'?vehicle.year:undefined})}</Field>{modal.type==='vehicle'&&<Field label="Mileage">{input('mileage',{type:'number',required:true,min:0,max:2000000,placeholder:'182450'})}</Field>}<Field label="Nickname (optional)" wide>{input('nickname',{maxLength:70,placeholder:'Trail Runner',defaultValue:modal.type==='editVehicle'?vehicle.nickname:undefined})}</Field></>}
      {modal.type==='mileage'&&<Field label="Current mileage" wide>{input('mileage',{type:'number',required:true,min:vehicle.mileage,max:2000000,defaultValue:vehicle.mileage})}</Field>}
      {['maintenance','problem'].includes(modal.type)&&<><Field label={modal.type==='problem'?'Problem title':'Service title'} wide>{input('title',{required:true,maxLength:100,placeholder:modal.type==='problem'?'Clunk over bumps':'Engine oil & filter'})}</Field><Field label={modal.type==='problem'?'Date noticed':'Service date'}>{input('date',{type:'date',required:true,defaultValue:today()})}</Field></>}
      {modal.type==='maintenance'&&<><p className="wide">Vehicle: <strong>{name(vehicle)}</strong> · {title(vehicle)}</p><Field label="Service mileage">{input('mileage',{type:'number',required:true,min:0,max:2000000,defaultValue:vehicle.mileage})}</Field><Field label="Cost (optional, USD)">{input('cost',{type:'number',min:0,max:1000000,step:0.01,placeholder:'0.00'})}</Field><Field label="Next due mileage (optional)">{input('nextMileage',{type:'number',min:0,max:2000000})}</Field><Field label="Next due date (optional)" wide>{input('nextDate',{type:'date'})}</Field><Field label="Notes (optional)" wide>{notes('notes','Parts, shop, or details to remember…')}</Field></>}
      {modal.type==='problem'&&<><p className="wide">Vehicle: <strong>{name(vehicle)}</strong> · {title(vehicle)}</p><Field label="Symptoms (optional)" wide>{notes('notes','When does it happen? What do you hear or feel?')}</Field><Field label="Possible fixes (optional)" wide>{notes('hypotheses','Record ideas to investigate, not a confirmed diagnosis.')}</Field></>}
      {modal.type==='editProblem'&&<><Field label="Problem title" wide>{input('title',{required:true,maxLength:100,defaultValue:modal.data.title})}</Field><Field label="Symptoms (optional)" wide><textarea rows="3" name="notes" maxLength="2000" defaultValue={modal.data.notes} placeholder="Add new observations…"/></Field><Field label="Possible fixes (optional)" wide><textarea rows="5" name="hypotheses" maxLength="2000" defaultValue={modal.data.hypotheses} placeholder="Add ideas to investigate…"/></Field></>}
      {modal.type==='resolve'&&<Field label="What worked? (optional)" wide><textarea rows="4" name="resolution" maxLength="2000" defaultValue={modal.data.resolution}/></Field>}
      {err&&<p className="error wide" role="alert">{err}</p>}<div className="form-actions wide"><Button kind="outline" disabled={busy} onClick={()=>M(null)}>Cancel</Button><Button type="submit" icon="check" disabled={busy}>{busy?'Saving…':'Save'}</Button></div></form>}
    </Dialog>}
  </div>;
}
function Dialog({close,heading,children}){
  const ref=React.useRef(null);
  useEffect(()=>{const d=ref.current;d.showModal();return()=>d.close()},[]);
  return <dialog ref={ref} onCancel={e=>{e.preventDefault();close()}}><div className="dialog-title"><h2>{heading}</h2><button className="icon-btn" aria-label="Close dialog" onClick={close}><Icon type="close"/></button></div>{children}</dialog>
}
createRoot(document.getElementById('root')).render(<App/>);
