(() => {
 'use strict';
 const init=()=>{
  const table=document.getElementById('result_list');
  if(!table||!table.tBodies.length||!table.tBodies[0].rows.length)return;
  const viewport=table.closest('.results'),headers=[...table.tHead.rows[0].cells],rows=[...table.tBodies[0].rows];
  const columns=headers.map(th=>[...th.classList].find(c=>c.startsWith('column-'))?.slice(7)||'');
  const matrix=rows.map(row=>[...row.cells]);
  const canEdit=rows.some(row=>row.querySelector('textarea,select,input:not([type=hidden])'));
  const editable=new Set(['resume_name','name_link','profile_links','company_display','designation_display','application_locations','experience_display','current_ctc_display','expected_ctc_display','current_ctc_lpa','expected_ctc_lpa','notice_display','skills_display','education_display','work_preferences_display','recruiter_comments','internal_note','change_reason','screening_status','review_status']);
  const storageKey='enter-sheet-widths:'+location.pathname;
  let widths={};try{widths=JSON.parse(localStorage.getItem(storageKey)||'{}');}catch{/* Defaults work without local storage. */}
  let anchor={r:0,c:0},active={r:0,c:0},selected=new Set(),editor=null,saving=false;
  const letter=index=>{let value='';for(let n=index+1;n;n=Math.floor((n-1)/26))value=String.fromCharCode(65+(n-1)%26)+value;return value;};
  const pagination=document.getElementById('enter-sheet-page');
  const pageSize=Math.max(1,Number(pagination?.dataset.pageSize)||50);
  const page=Math.max(1,Number(pagination?.dataset.pageNumber)||1);
  const rowNumber=r=>(page-1)*pageSize+r+1;
  const ref=cell=>letter(cell.c)+rowNumber(cell.r);
  const native=cell=>cell.querySelector('textarea,select,input:not([type=hidden])');
  function wirePhone(cell){
   cell.querySelectorAll('a[href^="tel:"]').forEach(link=>{
    if(link.closest('.enter-phone-copy'))return;
    const wrap=document.createElement('span');wrap.className='enter-phone-copy';link.before(wrap);wrap.append(link);
    const button=document.createElement('button');button.type='button';const phone=link.getAttribute('href').slice(4);button.textContent=phone+' · Copy';button.setAttribute('aria-label','Copy phone '+phone);
    button.addEventListener('click',async()=>{try{await navigator.clipboard.writeText(phone);button.textContent='Copied';}catch{status.textContent='Select the Profiles cell and press Ctrl/Cmd+C to copy.';}});wrap.append(button);
   });
  }
  function text(cell){
   const highestCollege=cell.querySelector('.sheet-institution-summary');
   if(highestCollege)return highestCollege.textContent.trim();
   const full=cell.querySelector('.sheet-original-details');
   if(full)return [...full.content.querySelectorAll('[data-sheet-original-item]')].map(e=>e.textContent).join('\n');
   const links=cell.querySelector('.enter-profile-links');
   if(links)return [...links.querySelectorAll('a')].map(link=>(link.getAttribute('aria-label')||link.title).replace(/^[^:]+:\s*/, '')).join(' | ');
   return (cell.querySelector('.sheet-display')?.innerText||'').trim();
  }
  function displayText(cell){
   const institution=cell.querySelector('.sheet-institution-summary');
   if(institution)return institution.textContent.trim();
   const summary=cell.querySelector('.sheet-skill-summary');
   if(summary)return [...summary.querySelectorAll('.sheet-skill')].map(e=>e.textContent.trim()).join(', ');
   if(cell.querySelector('.sheet-compact-values'))return cell.querySelector('.sheet-summary-muted')?.textContent.trim()||'';
   return text(cell);
  }
  const toolbar=document.createElement('div');toolbar.className='sheet-toolbar';
  const coordinate=document.createElement('span');coordinate.className='sheet-coordinate';coordinate.textContent='A1';
  const valueBar=document.createElement('input');valueBar.className='sheet-value';valueBar.readOnly=true;valueBar.setAttribute('aria-label','Selected cell value');
  const edit=document.createElement('button');edit.type='button';edit.textContent='Edit cell';edit.title='Edit selected cell (F2)';
  const copy=document.createElement('button');copy.type='button';copy.textContent='Copy';
  toolbar.append(valueBar);viewport.before(toolbar);
  const filterButton=document.getElementById('enter-candidate-filter-btn');
  if(filterButton){const oldToolbar=filterButton.closest('.enter-filter-toolbar');toolbar.insertBefore(filterButton,edit.parentNode===toolbar?edit:null);if(oldToolbar)oldToolbar.remove();}
  const status=document.createElement('div');status.className='sheet-status';status.setAttribute('role','status');
  status.textContent='Click to select · Shift-click to select a range · Double-click or F2 to edit';viewport.after(status);
  table.classList.add('enter-spreadsheet');table.setAttribute('role','grid');table.setAttribute('aria-label','Candidate spreadsheet');
  const group=document.createElement('colgroup'),gutter=document.createElement('col');gutter.style.width='40px';group.append(gutter);
  const colNodes=headers.map((th,index)=>{
   const col=document.createElement('col');
   const initial=columns[index]==='skills_display'?340:columns[index]==='education_display'?260:columns[index]==='profile_links'?148:columns[index].includes('ctc')?132:columns[index].includes('status')?144:180;
   const minimum=columns[index]==='skills_display'?300:columns[index]==='education_display'?220:100;
   col.style.width=Math.max(minimum,Math.min(700,Number(widths[columns[index]])||initial))+'px';group.append(col);return col;
  });table.prepend(group);
  const size=()=>{table.style.width=(40+colNodes.reduce((sum,col)=>sum+parseFloat(col.style.width),0))+'px';requestAnimationFrame(refreshContent);};size();
  const corner=document.createElement('th');corner.className='sheet-corner';corner.setAttribute('scope','col');
  const all=document.createElement('button');all.type='button';all.textContent='◢';all.setAttribute('aria-label','Select all cells');corner.append(all);table.tHead.rows[0].prepend(corner);
  headers.forEach((th,c)=>{
   th.dataset.sheetColumn=String(c);const label=document.createElement('button');label.type='button';label.className='sheet-letter';label.textContent=letter(c);label.setAttribute('aria-label','Select column '+letter(c));th.prepend(label);
   label.addEventListener('click',event=>{event.preventDefault();event.stopPropagation();anchor={r:0,c};choose(rows.length-1,c,true,false);});
   const handle=document.createElement('span');handle.className='sheet-column-resize';handle.setAttribute('role','separator');handle.setAttribute('aria-orientation','vertical');handle.setAttribute('aria-label','Resize column '+letter(c));handle.tabIndex=0;handle.setAttribute('aria-valuemin','100');handle.setAttribute('aria-valuemax','700');handle.setAttribute('aria-valuenow',String(parseFloat(colNodes[c].style.width)));th.append(handle);
   function resize(width){colNodes[c].style.width=Math.max(100,Math.min(700,width))+'px';handle.setAttribute('aria-valuenow',String(parseFloat(colNodes[c].style.width)));size();}
   function remember(){widths[columns[c]]=parseFloat(colNodes[c].style.width);try{localStorage.setItem(storageKey,JSON.stringify(widths));}catch{/* Widths remain for this visit. */}}
   handle.addEventListener('pointerdown',event=>{event.preventDefault();event.stopPropagation();const start=event.clientX,width=parseFloat(colNodes[c].style.width);handle.setPointerCapture(event.pointerId);document.body.classList.add('sheet-resizing');const move=e=>resize(width+e.clientX-start);const finish=()=>{handle.removeEventListener('pointermove',move);handle.removeEventListener('pointerup',finish);handle.removeEventListener('pointercancel',finish);document.body.classList.remove('sheet-resizing');remember();};handle.addEventListener('pointermove',move);handle.addEventListener('pointerup',finish);handle.addEventListener('pointercancel',finish);});
   handle.addEventListener('keydown',event=>{if(event.key==='ArrowLeft'||event.key==='ArrowRight'){event.preventDefault();resize(parseFloat(colNodes[c].style.width)+(event.key==='ArrowRight'?16:-16));remember();}});
  });
  rows.forEach((row,r)=>{
   const id=row.querySelector('input[name$="-id"]')?.value||[...row.querySelectorAll('a')].map(a=>{try{return new URL(a.href).pathname.slice(location.pathname.length).match(/^(\d+)\//)?.[1];}catch{return null;}}).find(Boolean);
   row.dataset.sheetId=id||'';
   const number=document.createElement('th');number.className='sheet-row-number';number.scope='row';number.textContent=String(rowNumber(r));number.addEventListener('click',()=>{anchor={r,c:0};choose(r,headers.length-1,true,false);});row.prepend(number);
   matrix[r].forEach((cell,c)=>{
    const control=native(cell),content=document.createElement('div');content.className='sheet-display';
    if(control){content.textContent=control.tagName==='SELECT'?control.selectedOptions[0]?.textContent||'':control.value;control.classList.add('sheet-source');cell.append(content);}else{while(cell.firstChild)content.append(cell.firstChild);cell.append(content);}
    if(control?.tagName==='SELECT'&&['screening_status','review_status'].includes(columns[c])){
     control.classList.remove('sheet-source');control.classList.add('sheet-status-select');
     control.setAttribute('aria-label','Screening status row '+(r+1));
     control.addEventListener('change',async()=>{const previous=control.dataset.savedValue??control.defaultValue??'';control.disabled=true;status.textContent='Saving status…';
      try{const column=columns[c],endpoint=location.pathname+row.dataset.sheetId+'/sheet-cell/';const read=await fetch(endpoint+'?column='+encodeURIComponent(column),{credentials:'same-origin'});const data=await read.json();if(!read.ok)throw Error(data.detail||'Could not load status.');
       const response=await fetch(endpoint,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRFToken':document.querySelector('[name=csrfmiddlewaretoken]')?.value||''},body:JSON.stringify({column,value:control.value,version:data.version})});const result=await response.json();if(!response.ok)throw Error(result.detail||'Could not save status.');control.dataset.savedValue=control.value;content.innerHTML=result.html;valueBar.value=control.selectedOptions[0]?.textContent||'';status.textContent='Screening status saved';
      }catch(error){control.value=previous;status.textContent=error.message;}finally{control.disabled=false;}
     });control.dataset.savedValue=control.value;
    }
    wirePhone(cell);cell.dataset.sheetRow=String(r);cell.dataset.sheetColumn=String(c);cell.setAttribute('role','gridcell');cell.tabIndex=-1;
    cell.addEventListener('pointerdown',event=>{if(saving||editor||event.button!==0)return;choose(r,c,event.shiftKey,false);if(!event.target.closest('a,button,input,textarea,select')){event.preventDefault();cell.focus({preventScroll:true});}});
    cell.addEventListener('pointerenter',event=>{if(event.buttons===1&&!editor&&!document.body.classList.contains('sheet-resizing'))choose(r,c,true,false);});
    cell.addEventListener('click',event=>{if(!event.shiftKey&&!event.target.closest('a,button,input,textarea,select')&&['recruiter_comments','internal_note','change_reason'].includes(columns[c]))openEditor();});
    cell.addEventListener('dblclick',event=>{if(event.target.closest('a,button,input,textarea,select'))return;event.preventDefault();openEditor();});
    cell.addEventListener('keydown',event=>{if(event.target!==cell||editor||saving)return;const key=event.key;
     if((event.ctrlKey||event.metaKey)&&key.toLowerCase()==='a'){event.preventDefault();anchor={r:0,c:0};choose(rows.length-1,headers.length-1,true,false);return;}
     if(['recruiter_comments','internal_note','change_reason'].includes(columns[c])&&key.length===1&&!event.ctrlKey&&!event.metaKey&&!event.altKey){event.preventDefault();openEditor(key);return;}
     if(key==='F2'||key==='Enter'){event.preventDefault();openEditor();return;}
     const deltas={ArrowUp:[-1,0],ArrowDown:[1,0],ArrowLeft:[0,-1],ArrowRight:[0,1],Tab:[0,event.shiftKey?-1:1]};
     if(deltas[key]){if(key==='Tab'&&((event.shiftKey&&r===0&&c===0)||(!event.shiftKey&&r===rows.length-1&&c===headers.length-1)))return;event.preventDefault();let [dr,dc]=deltas[key];let nr=r+dr,nc=c+dc;if(key==='Tab'){if(nc>=headers.length){nr++;nc=0;}if(nc<0){nr--;nc=headers.length-1;}}choose(nr,nc,key!=='Tab'&&event.shiftKey);}
    });
   });
  });
  // One non-modal top-layer panel; no row expansion, requests, or saved-data changes.
  let detail=null,opener=null;
  function closeDetail(restore=false){
   if(!detail)return;detail.remove();detail=null;
   opener?.setAttribute('aria-expanded','false');if(restore)opener?.focus({preventScroll:true});opener=null;
  }
  function showDetail(button,content,title){
   if(opener===button){closeDetail(true);return;}closeDetail();opener=button;
   detail=document.createElement('section');detail.className='sheet-detail-popover';
   detail.id='sheet-detail-popover';detail.setAttribute('role','dialog');detail.setAttribute('aria-modal','false');detail.setAttribute('aria-label',title);
   const header=document.createElement('header'),heading=document.createElement('strong'),close=document.createElement('button');
   heading.textContent=title;close.type='button';close.textContent='×';close.setAttribute('aria-label','Close details');close.addEventListener('click',()=>closeDetail(true));header.append(heading,close);detail.append(header,content);
   document.body.append(detail);button.setAttribute('aria-expanded','true');button.setAttribute('aria-controls',detail.id);
   const bounds=button.getBoundingClientRect(),width=Math.min(380,innerWidth-24);detail.style.width=width+'px';
   detail.style.left=Math.max(12,Math.min(bounds.left,innerWidth-width-12))+'px';
   detail.style.top=Math.max(12,Math.min(bounds.bottom+6,innerHeight-detail.offsetHeight-12))+'px';close.focus({preventScroll:true});
  }
  document.addEventListener('pointerdown',event=>{if(detail&&!detail.contains(event.target)&&!opener?.contains(event.target))closeDetail();});
  document.addEventListener('keydown',event=>{if(detail&&event.key==='Escape'){event.preventDefault();event.stopPropagation();closeDetail(true);}},true);
  window.addEventListener('resize',()=>{closeDetail();requestAnimationFrame(refreshContent);});
  viewport.addEventListener('scroll',()=>closeDetail(),{passive:true});
  function refreshContent(){
   const measurements=matrix.flatMap((cells,r)=>cells.map((cell,c)=>{
    const content=cell.querySelector('.sheet-display');if(!content||content.querySelector('.sheet-compact-values'))return;
    const clipped=content.scrollHeight>content.clientHeight+2||content.scrollWidth>content.clientWidth+2;
    return {cell,content,clipped,r,c};
   })).filter(Boolean);
   measurements.forEach(({cell,content,clipped,r,c})=>{
    let button=cell.querySelector('.sheet-expand');if(!clipped){button?.remove();return;}
    if(!button){button=document.createElement('button');button.type='button';button.className='sheet-expand';button.textContent='View full value';button.setAttribute('aria-expanded','false');
     button.addEventListener('click',event=>{event.preventDefault();event.stopPropagation();const body=document.createElement('p');body.className='sheet-full-text';body.textContent=text(cell);showDetail(button,body,'Full cell value');});cell.append(button);}
    button.setAttribute('aria-label','View full value in '+ref({r,c}));
   });
  }
  function choose(r,c,extend=false,focus=true){
   r=Math.max(0,Math.min(rows.length-1,r));c=Math.max(0,Math.min(headers.length-1,c));
   if(!extend)anchor={r,c};active={r,c};
   const next=new Set();for(let i=Math.min(anchor.r,r);i<=Math.max(anchor.r,r);i++)for(let j=Math.min(anchor.c,c);j<=Math.max(anchor.c,c);j++)next.add(matrix[i][j]);
   selected.forEach(cell=>{if(!next.has(cell)){cell.classList.remove('sheet-selected');cell.setAttribute('aria-selected','false');}});
   next.forEach(cell=>{cell.classList.add('sheet-selected');cell.setAttribute('aria-selected','true');});selected=next;
   table.querySelector('.sheet-active')?.classList.remove('sheet-active');const cell=matrix[r][c];cell.classList.add('sheet-active');matrix.flat().forEach(item=>item.tabIndex=item===cell?0:-1);
   coordinate.textContent=selected.size===1?ref(active):ref({r:Math.min(anchor.r,r),c:Math.min(anchor.c,c)})+':'+ref({r:Math.max(anchor.r,r),c:Math.max(anchor.c,c)});valueBar.value=displayText(cell).replace(/\n/g,', ');edit.disabled=selected.size!==1||!canEdit||!editable.has(columns[c])||!rows[r].dataset.sheetId;
   status.textContent=selected.size===1?(!edit.disabled?'Double-click or F2 to edit · Enter to confirm · Esc to cancel':'View-only cell · Select and copy'):selected.size+' cells selected · Ctrl/Cmd+C to copy';
   if(focus){cell.focus({preventScroll:true});const bounds=cell.getBoundingClientRect(),view=viewport.getBoundingClientRect();if(bounds.right>view.right)viewport.scrollLeft+=bounds.right-view.right+4;const frozen=40;if(bounds.left<view.left+frozen)viewport.scrollLeft-=view.left+frozen-bounds.left;if(bounds.bottom>view.bottom)viewport.scrollTop+=bounds.bottom-view.bottom+4;const headerHeight=table.tHead.getBoundingClientRect().height;if(bounds.top<view.top+headerHeight)viewport.scrollTop-=view.top+headerHeight-bounds.top;}
  }
  function copiedText(){let lines=[];for(let r=Math.min(anchor.r,active.r);r<=Math.max(anchor.r,active.r);r++){let values=[];for(let c=Math.min(anchor.c,active.c);c<=Math.max(anchor.c,active.c);c++){let value=text(matrix[r][c]);if(/[\t\r\n"]/.test(value))value='"'+value.replaceAll('"','""')+'"';values.push(value);}lines.push(values.join('\t'));}return lines.join('\n');}
  document.addEventListener('copy',event=>{if(!editor&&table.contains(document.activeElement)&&event.clipboardData){event.clipboardData.setData('text/plain',copiedText());event.preventDefault();status.textContent=selected.size+' cells copied';}});
  copy.addEventListener('click',async()=>{try{await navigator.clipboard.writeText(copiedText());status.textContent=selected.size+' cells copied';}catch{status.textContent='Select the cells and press Ctrl/Cmd+C to copy.';matrix[active.r][active.c].focus();}});
  all.addEventListener('click',()=>{anchor={r:0,c:0};choose(rows.length-1,headers.length-1,true,false);});edit.addEventListener('click',()=>openEditor());
  async function openEditor(initialText){
   if(editor||saving||edit.disabled)return;
   const {r,c}=active,column=columns[c],cell=matrix[r][c],id=rows[r].dataset.sheetId;
   choose(r,c,false,true);
   const inline=['recruiter_comments','internal_note','change_reason','screening_status','review_status'].includes(column);
   const endpoint=location.pathname+id+'/sheet-cell/';status.textContent='Opening '+ref(active)+'…';
   saving=true;let data;
   try{const response=await fetch(endpoint+'?column='+encodeURIComponent(column),{credentials:'same-origin'});if(!response.ok){let error;try{error=await response.json();}catch{error={detail:'You do not have permission to edit this cell.'};}throw Error(error.detail);}data=await response.json();}catch(error){status.textContent=error.message;saving=false;return;}
   saving=false;editor=document.createElement('form');editor.className='sheet-editor';editor.setAttribute('role','dialog');editor.setAttribute('aria-label','Edit '+ref(active));
   const title=document.createElement('strong');title.textContent='Edit '+ref(active)+' · '+headers[c].querySelector('.text').textContent.trim();editor.append(title);
   for(const spec of data.fields){const label=document.createElement('label');label.textContent=spec.label;let input=document.createElement(spec.type==='textarea'?'textarea':spec.type==='select'?'select':'input');input.name=spec.name;
    if(spec.type==='select'){for(const [value,label] of spec.options){const option=document.createElement('option');option.value=value;option.textContent=label;input.append(option);}}
    else if(spec.type!=='textarea'){input.type=spec.type;if(spec.type==='number'){input.min='0';input.step=spec.step||'1';}}else input.rows=4;
    input.value=(data.fields.length===1?data.value:data.value[spec.name])??'';label.append(input);if(spec.help){const help=document.createElement('small');help.textContent=spec.help;label.append(help);}editor.append(label);
   }
   const errorBox=document.createElement('p');errorBox.className='sheet-edit-error';errorBox.setAttribute('role','alert');editor.append(errorBox);
   const actions=document.createElement('div');actions.className='sheet-edit-actions';const cancel=document.createElement('button');cancel.type='button';cancel.textContent='Cancel';const save=document.createElement('button');save.type='submit';save.textContent='Save cell';actions.append(cancel,save);editor.append(actions);
   function close(saved=false){if(saving)return;const closing=editor;editor=null;closing.remove();cell.classList.remove('sheet-editing');if(saved!==true)status.textContent='Edit cancelled';cell.focus({preventScroll:true});}
   cancel.addEventListener('click',close);editor.addEventListener('keydown',event=>{if(event.key==='Escape'){event.preventDefault();close();}else if(inline&&event.key==='Tab'){event.preventDefault();editor.requestSubmit();}else if(event.key==='Enter'&&(inline&&!event.altKey&&!event.shiftKey||event.ctrlKey||event.metaKey)){event.preventDefault();editor.requestSubmit();}});
   editor.addEventListener('submit',async event=>{event.preventDefault();if(saving||!editor.reportValidity())return;saving=true;save.disabled=true;cancel.disabled=true;save.textContent='Saving…';errorBox.textContent='';
    const value=data.fields.length===1?editor.elements.value.value:Object.fromEntries(data.fields.map(spec=>[spec.name,editor.elements[spec.name].value]));
    const token=document.querySelector('[name=csrfmiddlewaretoken]')?.value||'';
    try{const response=await fetch(endpoint,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRFToken':token},body:JSON.stringify({column,value,version:data.version})});let result;try{result=await response.json();}catch{throw Error('Could not save. Refresh the page and try again.');}if(!response.ok)throw Error(result.detail||'Could not save this cell.');
     const display=cell.querySelector('.sheet-display');display.innerHTML=result.html;wirePhone(cell);const control=native(cell);if(control){control.value=result.value??'';if('defaultValue'in control)control.defaultValue=control.value;}
     refreshContent();valueBar.value=displayText(cell).replace(/\n/g,', ');status.textContent=ref({r,c})+' saved';saving=false;close(true);
    }catch(error){errorBox.textContent=error.message;saving=false;save.disabled=false;cancel.disabled=false;save.textContent='Save cell';}
   });
   if(inline){
    editor.classList.add('sheet-inline-editor');editor.setAttribute('role','group');cell.classList.add('sheet-editing');cell.append(editor);
    const input=editor.querySelector('textarea,select');input.setAttribute('aria-label',headers[c].querySelector('.text').textContent.trim());
    if(input.tagName==='SELECT'){input.addEventListener('change',()=>editor?.requestSubmit());input.addEventListener('blur',()=>{if(editor&&!saving)close();});input.focus({preventScroll:true});status.textContent='Choose a status to save · Esc to cancel';if(input.showPicker){try{input.showPicker();}catch{}}return;}
    input.rows=1;input.parentElement.replaceChildren(input);
    input.placeholder=column==='change_reason'?'Add reason for change…':'Add comment…';
    if(typeof initialText==='string')input.value=initialText;
    const grow=()=>{input.style.height='0px';input.style.height=Math.max(32,input.scrollHeight)+'px';};input.addEventListener('input',grow);
    input.addEventListener('keydown',event=>{if(event.key==='Enter'&&(event.altKey||event.shiftKey)){event.preventDefault();const start=input.selectionStart;input.setRangeText('\n',start,input.selectionEnd,'end');grow();}});
    input.addEventListener('blur',()=>{if(editor&&!saving)editor.requestSubmit();});
    status.textContent='Editing '+ref({r,c})+' · Enter or Tab to save · Alt+Enter for a new line · Esc to cancel';input.focus({preventScroll:true});grow();return;
   }
   document.body.append(editor);const bounds=cell.getBoundingClientRect();editor.style.left=Math.max(8,Math.min(bounds.left,innerWidth-editor.offsetWidth-8))+'px';editor.style.top=Math.max(8,Math.min(bounds.bottom+4,innerHeight-editor.offsetHeight-8))+'px';status.textContent='Editing '+ref({r,c})+' · '+(data.fields.some(field=>field.type==='textarea')?'Ctrl/Cmd+Enter':'Enter')+' to save · Esc to cancel';editor.querySelector('input,textarea,select').focus();
  }
  choose(0,0,false,false);requestAnimationFrame(refreshContent);
 };
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
})();
