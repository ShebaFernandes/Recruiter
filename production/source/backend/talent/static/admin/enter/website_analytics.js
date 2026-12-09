(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const form = $('analytics-filters');
  const metrics = ['Visitors', 'New visitors', 'Sessions', 'Page views'];
  const format = value => Number(value).toLocaleString('en-IN');
  const dateLabel = value => new Date(value + 'T12:00:00').toLocaleDateString('en-IN', {day:'numeric',month:'short',year:'numeric'});
  const rows = report => (report?.rows || []).map(row => [...(row.dimensionValues || []), ...(row.metricValues || [])].map(value => value.value));
  const valid = report => report !== undefined && report !== null;
  const values = report => valid(report) ? (rows(report)[0] || ['0','0','0','0','0','0']).map(Number) : null;
  let current = null, selected = 0;
  function element(tag, className, text) { const el=document.createElement(tag); if(className) el.className=className; if(text!==undefined) el.textContent=text; return el; }
  function comparison(now, before) {
    if(now===null || before===null || !Number.isFinite(now) || !Number.isFinite(before)) return ['— comparison unavailable',''];
    if(before===0) return [now===0?'No change':'No previous activity',''];
    const percent=(now-before)/before*100;
    return [`${percent>0?'↑ ':percent<0?'↓ ':''}${Math.abs(percent).toFixed(1)}%`,percent>0?'up':percent<0?'down':''];
  }
  function metricCards(data) {
    const totals=values(data.traffic.reports?.summary), previous=values(data.traffic.reports?.previous);
    $('analytics-cards').replaceChildren();
    metrics.forEach((label,index)=>{
      const button=element('button','wa-metric');button.type='button';button.setAttribute('aria-pressed',String(selected===index));button.setAttribute('aria-label',`${label}: show daily chart`);
      button.append(element('span','wa-label',label),element('strong','wa-value',totals?format(totals[index]):'—'));
      const [text,direction]=comparison(totals?.[index]??null,previous?.[index]??null);
      const change=element('span','wa-change',text);change.dataset.direction=direction;button.append(change);
      button.addEventListener('click',()=>{selected=index;metricCards(current);drawTrend(current);});$('analytics-cards').append(button);
    });
    const seconds=totals && totals[5]>0 ? totals[4]/totals[5] : null;
    $('analytics-engagement').textContent='Avg. engagement '+(seconds===null?'—':seconds>=60?`${Math.floor(seconds/60)}m ${Math.round(seconds%60)}s`:`${seconds.toFixed(1)}s`)+' per active user';
    $('analytics-engagement').title='GA4 user engagement duration ÷ active users. Time the website was in the foreground, not average session duration.';
  }
  function emptyTrend(title, detail) {
    $('analytics-trend').hidden=true;$('analytics-tooltip').hidden=true;
    const empty=$('analytics-trend-empty');empty.hidden=false;empty.querySelector('strong').textContent=title;empty.querySelector('p').textContent=detail;
  }
  function drawTrend(data) {
    $('analytics-chart-title').textContent=metrics[selected]+' over time';$('analytics-tooltip').hidden=true;
    const report=data.traffic.reports?.trend, list=rows(report);
    if(!valid(report)){emptyTrend('Traffic unavailable','Select a date range to retry. Business activity is shown separately.');return;}
    if(!list.length){emptyTrend('No traffic reported','Google reports can take time to update.');return;}
    const svg=$('analytics-trend');svg.replaceChildren();svg.hidden=false;$('analytics-trend-empty').hidden=true;
    const points=list.map(row=>({date:`${row[0].slice(0,4)}-${row[0].slice(4,6)}-${row[0].slice(6)}`,value:Number(row[selected+1])}));
    const maximum=Math.max(1,...points.map(p=>p.value)); const top=Math.max(4,Math.ceil(maximum/4)*4);
    const start=Date.parse(data.start),end=Date.parse(data.end),span=Math.max(86400000,end-start);
    const x=point=>end===start?410:42+(Date.parse(point.date)-start)/span*738;
    const y=point=>170-point.value/top*150;
    function node(name,attrs,text){const el=document.createElementNS('http://www.w3.org/2000/svg',name);for(const [key,value] of Object.entries(attrs))el.setAttribute(key,value);if(text!==undefined)el.textContent=text;svg.append(el);return el;}
    for(let i=0;i<=4;i++){const height=170-i*37.5;node('line',{x1:42,y1:height,x2:780,y2:height,stroke:'var(--wa-line)','stroke-dasharray':'3 5'});node('text',{x:31,y:height+4,fill:'var(--wa-muted)','font-size':10,'text-anchor':'end'},format(top*i/4));}
    const coordinates=points.map(p=>`${x(p)},${y(p)}`).join(' ');
    node('polygon',{points:`${x(points[0])},170 ${coordinates} ${x(points.at(-1))},170`,fill:'var(--wa-fill)'});
    node('polyline',{points:coordinates,fill:'none',stroke:'var(--wa-accent)','stroke-width':2,'stroke-linejoin':'round','stroke-linecap':'round'});
    points.forEach(point=>{
      const dot=node('circle',{cx:x(point),cy:y(point),r:4,fill:'var(--wa-accent)',tabindex:0,role:'img','aria-label':`${dateLabel(point.date)}: ${format(point.value)} ${metrics[selected]}`});
      const show=()=>{const tooltip=$('analytics-tooltip');tooltip.textContent=`${dateLabel(point.date)} · ${format(point.value)} ${metrics[selected]}`;tooltip.style.left=`${Math.max(16,Math.min(84,x(point)/800*100))}%`;tooltip.style.top=`${Math.max(0,y(point)/210*svg.getBoundingClientRect().height-30)}px`;tooltip.hidden=false;};
      dot.addEventListener('mouseenter',show);dot.addEventListener('focus',show);dot.addEventListener('mouseleave',()=>{$('analytics-tooltip').hidden=true;});dot.addEventListener('blur',()=>{$('analytics-tooltip').hidden=true;});
      dot.addEventListener('keydown',event=>{if(event.key==='Escape')$('analytics-tooltip').hidden=true;});
    });
    const tickCount=end===start?1:Math.min(5,Math.round((end-start)/86400000)+1);
    for(let i=0;i<tickCount;i++){const day=new Date(start+(end-start)*i/Math.max(1,tickCount-1)).toISOString().slice(0,10);node('text',{x:tickCount===1?410:42+i*738/(tickCount-1),y:198,fill:'var(--wa-muted)','font-size':10,'text-anchor':i===0&&tickCount>1?'start':i===tickCount-1&&tickCount>1?'end':'middle'},dateLabel(day).replace(/ \d{4}$/,''));}
    svg.setAttribute('aria-label',`${metrics[selected]} by day, ${dateLabel(data.start)} to ${dateLabel(data.end)}. Focus points for values.`);
  }
  function breakdown(report,title,metric,devices=false) {
    const section=element('section','wa-breakdown');const header=element('header');header.append(element('h2','',title),element('span','',metric));section.append(header);
    const list=rows(report);
    if(!valid(report)||!list.length){section.append(element('p','wa-empty-breakdown',valid(report)?'No activity reported':'Data unavailable'));$('analytics-tables').append(section);return;}
    const maximum=Math.max(1,...list.map(row=>Number(row[1]))),total=list.reduce((sum,row)=>sum+Number(row[1]),0);
    if(devices&&total>0){let offset=0;const colors=['#87c7a7','#5e9278','#385e4b','#b0d5c0'];const gradient=list.map((row,index)=>{const start=offset;offset+=Number(row[1])/total*100;return `${colors[index%colors.length]} ${start}% ${offset}%`;});const donut=element('div','wa-donut');donut.style.background=`conic-gradient(${gradient.join(',')})`;donut.setAttribute('aria-hidden','true');const center=element('span');const biggest=list.reduce((a,b)=>Number(a[1])>=Number(b[1])?a:b);center.append(element('strong','',Math.round(Number(biggest[1])/total*100)+'%'),element('small','',biggest[0]));donut.append(center);section.append(donut);}
    const ranks=element('ul','wa-ranks');
    list.forEach((row,index)=>{const li=element('li','wa-rank');li.hidden=index>=5;const line=element('div','wa-rank-line');const label=row[0]==='(direct)'?'Direct':row[0];line.append(element('span','wa-rank-label',label),element('span','wa-rank-value',format(row[1])+(devices&&total>0?` · ${(Number(row[1])/total*100).toFixed(0)}%`:'')));const track=element('div','wa-track');track.setAttribute('aria-hidden','true');const fill=element('span');fill.style.width=Number(row[1])/maximum*100+'%';track.append(fill);li.append(line,track);ranks.append(li);});section.append(ranks);
    if(list.length>5){const more=element('button','wa-more',`View all ${list.length}`);more.type='button';more.setAttribute('aria-expanded','false');more.addEventListener('click',()=>{const open=more.getAttribute('aria-expanded')!=='true';more.setAttribute('aria-expanded',String(open));[...ranks.children].forEach((li,index)=>{li.hidden=!open&&index>=5;});more.textContent=open?'Show less':`View all ${list.length}`;});section.append(more);}
    $('analytics-tables').append(section);
  }
  function render(data){
    current=data;const traffic=data.traffic;
    const states={live:'Updated',cached:'Cached · refreshes every 5 min',stale:'Saved report · refresh failed',error:'Google Analytics unavailable',unavailable:'Google Analytics not connected'};
    $('analytics-status').dataset.state=traffic.state;$('analytics-status').textContent=`${dateLabel(data.start)} – ${dateLabel(data.end)} · ${states[traffic.state]||'Report ready'}`;
    $('analytics-updated').textContent=traffic.timestamp?'As of '+new Date(traffic.timestamp*1000).toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit'})+' IST':'';
    $('analytics-active').replaceChildren(document.createTextNode((data.realtime?format(rows(data.realtime)[0]?.[0]||0):'—')+' active'),element('small','','last 30 min'));$('analytics-active').dataset.unavailable=String(!data.realtime);
    const start=new Date(data.start+'T12:00:00Z'),end=new Date(data.end+'T12:00:00Z'),duration=end-start+86400000;const beforeEnd=new Date(start-86400000),beforeStart=new Date(start-duration);
    const today=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
    $('analytics-comparison-note').textContent=`Compared with ${dateLabel(beforeStart.toISOString().slice(0,10))} – ${dateLabel(beforeEnd.toISOString().slice(0,10))}${data.end===today?' · Today is incomplete':''}`;
    metricCards(data);drawTrend(data);$('analytics-business').replaceChildren();
    for(const [label,value] of Object.entries(data.business)){const card=element('div','wa-business-card');card.append(element('span','wa-label',label),element('strong','',value===null?'—':format(value)));$('analytics-business').append(card);}
    $('analytics-tables').replaceChildren();for(const [key,title,metric] of [['sources','Traffic sources & referrals','Sessions'],['pages','Top pages','Page views'],['countries','Visitor locations','Active users'],['devices','Devices','Active users']])breakdown(traffic.reports?.[key],title,metric,key==='devices');
  }
  function customDates(){const custom=form.elements.period.value==='custom';form.querySelectorAll('.wa-custom').forEach(label=>{label.hidden=!custom;label.querySelector('input').required=custom;});}
  async function load(){
    const query=new URLSearchParams(new FormData(form));
    form.querySelectorAll('select,input').forEach(control=>{control.disabled=true;});$('analytics-cards').setAttribute('aria-busy','true');$('analytics-status').dataset.state='loading';$('analytics-status').textContent='Loading report…';
    const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),90000);
    try{const response=await fetch('data/?'+query,{credentials:'same-origin',cache:'no-store',signal:controller.signal});if(!response.ok)throw Error(response.status===400?'Choose a valid date range.':'Could not refresh. Select a date range to retry.');render(await response.json());}
    catch(error){$('analytics-status').dataset.state='error';$('analytics-status').textContent=(error.name==='AbortError'?'Report timed out. Select a date range to retry.':error.message)+(current?' Previous report remains below.':'');if(!current){$('analytics-cards').replaceChildren();emptyTrend('Report unavailable','Select a date range to retry.');}}
    finally{clearTimeout(timeout);form.querySelectorAll('select,input').forEach(control=>{control.disabled=false;});$('analytics-cards').setAttribute('aria-busy','false');}
  }
  for(let i=0;i<4;i++){const skeleton=element('div','wa-skeleton');skeleton.setAttribute('aria-hidden','true');$('analytics-cards').append(skeleton);}
  form.elements.period.addEventListener('change',()=>{customDates();if(form.elements.period.value!=='custom')load();});
  for(const name of ['start','end'])form.elements[name].addEventListener('change',()=>{if(form.elements.start.value&&form.elements.end.value&&form.checkValidity())load();});
  customDates();form.addEventListener('submit',event=>{event.preventDefault();load();});load();
})();
