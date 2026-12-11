(() => {
 'use strict';
 const init=()=>{
  const table=document.getElementById('result_list');
  if(!table)return;
  const query=new URLSearchParams(location.search);
  const text=(key,label,placeholder='Contains…')=>({key,label,placeholder,type:'text'});
  const number=(key,label)=>({key,label,type:'number'});
  const date=(key,label)=>({key,label,type:'date'});
  const status=[['','Any'],['new','New'],['under_review','Under Review'],['shortlisted','Shortlisted'],['rejected','Rejected']];
  const fields={
   resume_name:[text('sheet_name','Name')],name_link:[text('sheet_name','Name')],
   profile_links:[text('sheet_contact','Email, phone or profile link')],
   company_display:[text('sheet_company','Current company')],
   designation_display:[text('sheet_designation','Current designation')],
   application_locations:[{key:'location_term',label:'Location',type:'location'}],
   experience_display:[number('min_years','Min. years'),number('max_years','Max. years')],
   notice_display:[{key:'notice',label:'Notice period',type:'select',options:[['','Any'],['0','Immediate'],['15','15 days'],['30','30 days'],['60','60 days'],['90','90 days']]}],
   skills_display:[text('skill_terms','Skills','Java, React…')],education_display:[text('college','College / university')],
   profile_status:[{key:'profile_status__exact',label:'Profile status',type:'select',options:[['','Any'],['draft','Draft'],['submitted','Submitted']]}],
   screening_status:[{key:'sheet_status',label:'Screening status',type:'select',options:status}],
   review_status:[{key:'sheet_status',label:'Screening status',type:'select',options:status}],
   recruiter_comments:[text('sheet_comments','Comments')],internal_note:[text('sheet_comments','Comments')],
   change_reason:[text('sheet_reason','Reason for change')],
   applied_position:[text('sheet_job','Job applied for')],latest_opportunity:[text('sheet_job','Job applied for')],applied_jobs:[text('sheet_job','Job applied for')],
   submitted_at:[date('sheet_date_from','From date'),date('sheet_date_to','To date')],
   created_at:[date('sheet_date_from','From date'),date('sheet_date_to','To date')],
  };
  for(const key of ['current_ctc_display','current_ctc_lpa','expected_ctc_display','expected_ctc_lpa']){
   fields[key]=[number('min_ctc','Minimum (LPA)'),number('max_ctc','Maximum (LPA)')];
  }
  const icon='<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M4 4h16l-6 8v7l-4-2v-5z"/></svg>';
  let popup=null,activeButton=null;
  const close=(focus=true)=>{if(popup)popup.remove();popup=null;if(activeButton){activeButton.setAttribute('aria-expanded','false');if(focus)activeButton.focus();}activeButton=null;};
  function open(button,column,definitions){
   if(activeButton===button){close();return;}
   close(false);activeButton=button;button.setAttribute('aria-expanded','true');
   popup=document.createElement('form');popup.method='get';popup.className='enter-column-filter';popup.setAttribute('role','dialog');popup.setAttribute('aria-label',button.getAttribute('aria-label'));
   const title=document.createElement('strong');title.textContent=button.dataset.title;popup.append(title);
   const keys=definitions.map(field=>field.key);
   const ctc=column.includes('ctc'),kind=column.startsWith('expected')?'expected':'current';
   const params=new URLSearchParams(query);params.delete('p');params.delete('e');
   keys.forEach(key=>params.delete(key));
   if(ctc)params.delete('ctc_kind');
   for(const [key,value] of params){const hidden=document.createElement('input');hidden.type='hidden';hidden.name=key;hidden.value=value;popup.append(hidden);}
   if(ctc){const hidden=document.createElement('input');hidden.type='hidden';hidden.name='ctc_kind';hidden.value=kind;popup.append(hidden);}
   for(const def of definitions){
    const label=document.createElement('label');label.textContent=def.label;
    let input;
    const value=ctc&&query.get('ctc_kind')&&query.get('ctc_kind')!==kind?'':query.get(def.key)||'';
    if(def.type==='select'||def.type==='location'){
     input=document.createElement('select');
     const options=def.type==='location'?[['','Any'],['Bengaluru','Bengaluru'],['Delhi/NCR','Delhi/NCR'],['Mumbai','Mumbai'],['__other__','Other']]:def.options;
     for(const [value,label] of options){const option=document.createElement('option');option.value=value;option.textContent=label;input.append(option);}
     input.value=value;input.name=def.key;label.append(input);popup.append(label);
     if(def.type==='location'){
      const otherLabel=document.createElement('label');otherLabel.textContent='Other location';
      const other=document.createElement('input');other.type='text';other.placeholder='Type a city';other.maxLength=150;other.value=value;
      otherLabel.append(other);popup.append(otherLabel);
      input.value=options.some(option=>option[0]===value)?value:'__other__';
      function sync(){const custom=input.value==='__other__';otherLabel.hidden=!custom;other.disabled=!custom;if(custom){input.removeAttribute('name');other.name=def.key;}else{input.name=def.key;other.removeAttribute('name');}}
      sync();input.addEventListener('change',()=>{sync();if(input.value==='__other__')other.focus();});
     }
    }else{
     input=document.createElement('input');input.type=def.type;input.name=def.key;input.value=value;input.placeholder=def.placeholder||'';
     if(def.type==='number'){input.min='0';input.step=def.key.includes('years')?'0.1':'0.01';}
     if(def.type==='text')input.maxLength=def.key==='sheet_designation'?240:def.key==='sheet_name'||def.key==='sheet_company'?180:200;
     label.append(input);popup.append(label);
    }
   }
   const footer=document.createElement('div');footer.className='enter-column-actions';
   const clear=document.createElement('a');const cleared=new URLSearchParams(query);keys.forEach(key=>cleared.delete(key));cleared.delete('p');cleared.delete('e');if(ctc)cleared.delete('ctc_kind');clear.href='?'+cleared.toString();clear.textContent='Clear';
   const apply=document.createElement('button');apply.type='submit';apply.textContent='Apply';footer.append(clear,apply);popup.append(footer);
   popup.addEventListener('submit',event=>{
    const min=popup.elements.min_years||popup.elements.min_ctc,max=popup.elements.max_years||popup.elements.max_ctc;
    if(min&&max){max.setCustomValidity(min.value!==''&&max.value!==''&&Number(min.value)>Number(max.value)?'Maximum must be at least the minimum.':'');if(!popup.reportValidity())event.preventDefault();}
    const start=popup.elements.sheet_date_from,end=popup.elements.sheet_date_to;
    if(start&&end){end.setCustomValidity(start.value&&end.value&&start.value>end.value?'To date must not be before from date.':'');if(!popup.reportValidity())event.preventDefault();}
   });
   popup.addEventListener('input',()=>popup.querySelectorAll('input').forEach(input=>input.setCustomValidity('')));
   popup.addEventListener('keydown',event=>{if(event.key==='Escape'){event.preventDefault();close();}});
   document.body.append(popup);
   const rect=button.getBoundingClientRect(),width=popup.offsetWidth;
   popup.style.left=Math.max(8,Math.min(rect.right-width,innerWidth-width-8))+'px';
   popup.style.top=Math.max(8,Math.min(rect.bottom+7,innerHeight-popup.offsetHeight-8))+'px';
   popup.querySelector('input:not([type=hidden]),select').focus();
  }
  for(const [column,definitions] of Object.entries(fields)){
   const heading=table.querySelector('th.column-'+column);if(!heading)continue;
   const title=heading.querySelector('.text');if(!title)continue;
   const label=title.textContent.trim(),button=document.createElement('button');button.type='button';button.className='enter-column-filter-button';button.innerHTML=icon;button.dataset.title=label;button.setAttribute('aria-label','Filter '+label);button.setAttribute('aria-haspopup','dialog');button.setAttribute('aria-expanded','false');
   const ctc=column.includes('ctc'),kind=column.startsWith('expected')?'expected':'current';
   const applied=definitions.some(def=>query.get(def.key))&&(!ctc||!query.get('ctc_kind')||query.get('ctc_kind')===kind);
   if(applied){button.classList.add('is-active');button.title='Edit active filter';}else button.title='Filter '+label;
   button.addEventListener('click',event=>{event.preventDefault();event.stopPropagation();open(button,column,definitions);});title.append(button);
  }
  document.addEventListener('pointerdown',event=>{if(popup&&!popup.contains(event.target)&&!activeButton.contains(event.target))close(false);});
  table.closest('.results').addEventListener('wheel',()=>close(false),{passive:true});window.addEventListener('resize',()=>close(false));
 };
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
})();
