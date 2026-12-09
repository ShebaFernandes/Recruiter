(() => {
  const $ = id => document.getElementById(id);
  const form = $('analytics-filters');
  const format = value => Number(value).toLocaleString('en-IN');
  const rows = report => (report?.rows || []).map(row => [...(row.dimensionValues || []), ...(row.metricValues || [])].map(value => value.value));
  const dateLabel = value => new Date(value + 'T12:00:00').toLocaleDateString('en-IN', {day:'numeric', month:'short', year:'numeric'});
  function card(target, label, value, note = '', live = false) {
    const item = document.createElement('div'); item.className = 'analytics-card' + (live ? ' wa-live' : '');
    const title = document.createElement('span'); title.className = 'wa-card-label'; title.textContent = label;
    const number = document.createElement('strong'); number.textContent = value; item.append(title, number);
    if (note) { const detail = document.createElement('span'); detail.className = 'wa-card-note'; detail.textContent = note; item.append(detail); }
    $(target).append(item);
  }
  function emptyTrend(title, detail) {
    $('analytics-trend').hidden = true; const empty = $('analytics-trend-empty'); empty.hidden = false;
    empty.querySelector('strong').textContent = title; empty.querySelector('p').textContent = detail;
  }
  function drawTrend(values) {
    const svg = $('analytics-trend'); svg.replaceChildren(); svg.hidden = false; $('analytics-trend-empty').hidden = true;
    const max = Math.max(1, ...values.map(row => Number(row[1])));
    function node(name, attrs, text) { const el = document.createElementNS('http://www.w3.org/2000/svg', name); for (const [key,value] of Object.entries(attrs)) el.setAttribute(key,value); if (text) el.textContent=text; svg.append(el); return el; }
    for (const fraction of [0, .5, 1]) {
      const y=125-fraction*110; node('line',{x1:40,y1:y,x2:785,y2:y,stroke:'var(--wa-line)','stroke-width':1});
      node('text',{x:28,y:y+4,fill:'var(--wa-muted)','font-size':10,'text-anchor':'end'},format(Math.round(max*fraction)));
    }
    const points=values.map((row,index)=>`${40+index*745/Math.max(1,values.length-1)},${125-Number(row[1])*110/max}`).join(' ');
    node('polyline',{points,fill:'none',stroke:'#3c9b78','stroke-width':2,'stroke-linejoin':'round','stroke-linecap':'round'});
    if(values.length===1) node('circle',{cx:40,cy:125-Number(values[0][1])*110/max,r:3,fill:'#3c9b78'});
    for (const [index,anchor] of [[0,'start'],[values.length-1,'end']]) {
      const raw=values[index][0]; const label=raw.length===8?`${raw.slice(6)} ${new Date(`${raw.slice(0,4)}-${raw.slice(4,6)}-${raw.slice(6)}T12:00:00`).toLocaleDateString('en-IN',{month:'short'})}`:raw;
      node('text',{x:index===0?40:785,y:151,fill:'var(--wa-muted)','font-size':10,'text-anchor':anchor},label);
    }
    svg.setAttribute('aria-label',`Daily sessions from ${values[0][0]} to ${values.at(-1)[0]}`);
  }
  function table(report, title, metric, available) {
    const section=document.createElement('section'); const heading=document.createElement('h2'); heading.textContent=title; section.append(heading);
    const table=document.createElement('table');const head=table.createTHead().insertRow();
    for (const name of [title,metric]) { const th=document.createElement('th');th.scope='col';th.textContent=name;head.append(th); }
    const body=table.createTBody(); const values=rows(report);
    for (const row of values) {const tr=body.insertRow();tr.insertCell().textContent=row[0]==='(direct)'?'Direct':row[0];tr.insertCell().textContent=format(row[1]);}
    if (!values.length) {const td=body.insertRow().insertCell();td.colSpan=2;td.className='wa-table-empty';td.textContent=available?'No activity in this period':'Waiting for Google Analytics';}
    section.append(table);$('analytics-tables').append(section);
  }
  function render(data) {
    for(const id of ['analytics-cards','analytics-business','analytics-conversions','analytics-tables']) $(id).replaceChildren();
    const traffic=data.traffic;const available=Boolean(traffic.reports);const summary=rows(traffic.reports?.summary)[0] || ['0','0','0','0','0','0'];
    $('analytics-status').dataset.state=traffic.state;
    const states={live:'Live report',cached:'Saved report',stale:'Saved report · refresh unavailable',error:'Google Analytics unavailable',unavailable:'Google Analytics not connected'};
    $('analytics-status').textContent=(data.start?`${dateLabel(data.start)} – ${dateLabel(data.end)} · `:'')+(states[traffic.state]||'Report ready');
    $('analytics-status').title=traffic.message||'';
    $('analytics-updated').textContent=traffic.timestamp?'Updated '+new Date(traffic.timestamp*1000).toLocaleTimeString('en-IN',{hour:'2-digit',minute:'2-digit'}):'';
    ['Total users','New users','Sessions','Page views'].forEach((label,index)=>card('analytics-cards',label,available?format(summary[index]):'—'));
    card('analytics-cards','Avg. engagement',available&&Number(summary[5])?(Number(summary[4])/Number(summary[5])).toFixed(1)+'s':'—','Per active user');
    card('analytics-cards','Active now',data.realtime?format(rows(data.realtime)[0]?.[0]||0):'—','Last 30 minutes',true);
    for (const [label,value] of Object.entries(data.business)) card('analytics-business',label,format(value));
    for (const [label,key] of [['Application ratio','Job applications'],['Registration ratio','Candidate registrations']]) card('analytics-conversions',label,available&&Number(summary[2])?(100*data.business[key]/Number(summary[2])).toFixed(1)+'%':'—',key+' ÷ GA sessions');
    const trend=rows(traffic.reports?.trend);
    if(trend.length) drawTrend(trend); else emptyTrend(available?'No traffic recorded yet':'Traffic report unavailable',available?'Try another date range. Activity appears after consented visits are collected.':'Your database activity is shown below. Update the view to try again.');
    for(const [key,title,metric] of [['sources','Traffic sources','Sessions'],['pages','Top pages','Page views'],['countries','Countries','Active users'],['devices','Devices','Active users']]) table(traffic.reports?.[key],title,metric,available);
  }
  function customDates() { const custom=form.elements.period.value==='custom';form.querySelectorAll('.wa-custom').forEach(label=>{label.hidden=!custom;label.querySelector('input').required=custom;}); }
  async function load() {
    const button=form.querySelector('button');button.disabled=true;$('analytics-status').dataset.state='loading';$('analytics-status').textContent='Updating your report…';$('analytics-cards').setAttribute('aria-busy','true');
    const controller=new AbortController();const timeout=setTimeout(()=>controller.abort(),90000);
    try {
      const response=await fetch('data/?'+new URLSearchParams(new FormData(form)),{credentials:'same-origin',cache:'no-store',signal:controller.signal});
      if(!response.ok) throw Error(response.status===400?'Choose a valid date range and try again.':'Could not load this report. Update the view to try again.');
      render(await response.json());
    } catch(error) {
      $('analytics-status').dataset.state='error';$('analytics-status').textContent=error.name==='AbortError'?'This report is taking too long. Update the view to try again.':error.message;
      if(!$('analytics-cards').querySelector('.analytics-card')) { $('analytics-cards').replaceChildren();emptyTrend('Report could not be loaded','Your data has not changed. Update the view to try again.'); }
    } finally {clearTimeout(timeout);button.disabled=false;$('analytics-cards').setAttribute('aria-busy','false');}
  }
  for(let index=0;index<6;index++){const skeleton=document.createElement('div');skeleton.className='wa-skeleton';skeleton.setAttribute('aria-hidden','true');$('analytics-cards').append(skeleton);}
  form.elements.period.addEventListener('change',customDates);customDates();
  form.addEventListener('submit',event=>{event.preventDefault();load();});load();
})();
