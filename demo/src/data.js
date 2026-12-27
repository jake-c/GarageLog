export const today = () => {
  const d = new Date();
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
};
export const readDate = s => new Date(s + 'T00:00:00').toLocaleDateString('en-US', {month:'short', day:'numeric', year:'numeric'});
export const fmt = n => new Intl.NumberFormat('en-US').format(n);
export const money = n => new Intl.NumberFormat('en-US', {style:'currency', currency:'USD'}).format(n / 100);
export const name = v => v.nickname || v.make + ' ' + v.model;
export const title = v => [v.year,v.make,v.model].join(' ');
export const due = v => {
  const seen = new Set();
  return [...v.maintenance].sort((a,b)=>b.date.localeCompare(a.date)|| b.mileage-a.mileage).filter(r=>{
    const key = r.title.trim().toLowerCase().replace(/\s+/g,' ');
    if (seen.has(key)) return false;
    seen.add(key);
    return r.nextMileage != null || Boolean(r.nextDate);
  }).map(r => {
    const miles = r.nextMileage == null ? null : r.nextMileage - v.mileage;
    const days = !r.nextDate ? null : Math.round((Date.parse(r.nextDate) - Date.parse(today())) / 86400000);
    return {...r, miles, days, level: miles <= 0 && miles !== null || days <= 0 && days !== null ? 'Due now' :
        miles <= 500 && miles !== null || days <= 30 && days !== null ? 'Due soon' : 'Scheduled'};
  }).sort((a,b)=>['Due now','Due soon','Scheduled'].indexOf(a.level)-['Due now','Due soon','Scheduled'].indexOf(b.level));
};
export const seed = () => {
  const past = d => new Date(Date.now()-d*86400000).toISOString().slice(0,10);
  return [
    {id:'starter-suv',year:2004,make:'Toyota',model:'4Runner',nickname:'Trail Runner',mileage:182450,
      maintenance:[
        {id:'s1',title:'Engine oil & filter',date:past(31),mileage:178000,costCents:6450,nextMileage:183000,nextDate:'',notes:'Full synthetic oil and a fresh filter.'},
        {id:'s2',title:'Tire rotation',date:past(62),mileage:177300,costCents:2500,nextMileage:182300,nextDate:'',notes:'Rotated all four tires.'},
        {id:'s3',title:'Cabin air filter',date:past(92),mileage:175800,costCents:2100,nextMileage:null,nextDate:past(-71),notes:'Replaced cabin filter.'}],
      problems:[{id:'p1',title:'Clunk over bumps',date:past(3),notes:'Intermittent noise from the rear over low-speed bumps.',hypotheses:'Ask a shop to inspect sway bar links and bushings. These are possibilities, not a diagnosis.',status:'open',resolution:''}]},
    {id:'starter-coupe',year:2009,make:'Ford',model:'Mustang GT',nickname:'Weekend GT',mileage:107610,maintenance:[],problems:[]}
  ];
};
export const isPreview = import.meta.env.MODE === 'preview';
const KEY = 'garagelog-preview-v1';
const fetchApi = async (path, method, body) => {
  const response = await fetch('/api' + path, {method, headers: body === undefined ? {} : {'Content-Type':'application/json'},
    body:body === undefined ? undefined : JSON.stringify(body)});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Could not save your changes.');
  return data;
};
export async function api(path, method='GET', body) {
  if (!isPreview) return fetchApi(path, method, body);
  const saved = localStorage.getItem(KEY);
  let vehicles = saved ? JSON.parse(saved) : seed();
  let newVehicleId;
  if (path === '/session') return {user:{email:'Demo garage'}};
  if (path === '/garage') return vehicles;
  if (path === '/reset') vehicles = seed();
  else if (path === '/vehicles' && method === 'POST') {
    newVehicleId = crypto.randomUUID();
    vehicles.push({...body,id:newVehicleId,maintenance:[],problems:[]});
  }
  else {
    const [, ,id, kind,record] = path.split('/');
    const v = vehicles.find(item=>item.id===id);
    if (!v) throw new Error('Vehicle not found.');
    if (!kind) {
      const fields = Object.keys(body).sort().join(',');
      if (fields === 'mileage') {
        if (!Number.isInteger(body.mileage) || body.mileage < v.mileage || body.mileage > 2000000)
          throw new Error('Enter a valid mileage.');
        v.mileage = body.mileage;
      } else if (fields === 'make,model,nickname,year') {
        if (!Number.isInteger(body.year) || body.year < 1886 || body.year > new Date().getFullYear()+2)
          throw new Error('Enter a valid year.');
        for (const [key, limit] of [['make',55],['model',55],['nickname',70]]) {
          if (typeof body[key] !== 'string' || body[key].length > limit || (key !== 'nickname' && !body[key].trim()))
            throw new Error('Enter a valid '+key+'.');
        }
        Object.assign(v,{year:body.year,make:body.make.trim(),model:body.model.trim(),nickname:body.nickname.trim()});
      } else throw new Error('Send vehicle details or mileage separately.');
    }
    else if (record) {
      const p = v.problems.find(x=>x.id===record);
      if (!p) throw new Error('Problem not found.');
      if ('status' in body) {
        p.status = body.status;
        p.resolution = body.resolution;
      } else {
        if (p.status !== 'open') throw new Error('Reopen this problem before editing it.');
        if ('title' in body) {
          const title = body.title.trim();
          if (!title || title.length > 100) throw new Error('Enter a valid title.');
          p.title = title;
        }
        if ('notes' in body) {
          if (typeof body.notes !== 'string' || body.notes.length > 2000) throw new Error('Use at most 2,000 characters for symptoms.');
          p.notes = body.notes.trim();
        }
        if ('hypotheses' in body) {
          const hypotheses = body.hypotheses.trim();
          if (hypotheses.length > 2000) throw new Error('Use at most 2,000 characters for possible fixes.');
          p.hypotheses = hypotheses;
        }
      }
    } else {
      if (kind === 'maintenance') {
        if (body.nextMileage != null && body.nextMileage <= body.mileage) throw new Error('Next due mileage must be above service mileage.');
        if (body.nextDate && body.nextDate <= body.date) throw new Error('Next due date must be after the service date.');
        v.mileage = Math.max(body.mileage,v.mileage);
      }
      v[kind].unshift({id:crypto.randomUUID(),...body,...(kind==='problems'?{status:'open',resolution:''}:{})});
    }
  }
  localStorage.setItem(KEY,JSON.stringify(vehicles));
  return {ok:true,id:newVehicleId};
}
