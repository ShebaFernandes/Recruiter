(()=>{'use strict';
document.addEventListener('DOMContentLoaded',()=>{
 const drawer=document.querySelector('[data-candidate-drawer]'),button=document.getElementById('enter-candidate-filter-btn');
 if(!drawer||!button)return;
 const positionDrawer=()=>{
  const header=document.querySelector('.breadcrumbs')||document.getElementById('header');
  const table=document.querySelector('#changelist .results');
  const toolbar=document.querySelector('.enter-filter-toolbar');
  const top=window.matchMedia('(min-width:1100px)').matches
   ? (table?table.getBoundingClientRect().top:toolbar?toolbar.getBoundingClientRect().bottom+8:12)
   : (header?header.getBoundingClientRect().bottom+12:12);
  drawer.style.setProperty('--enter-filter-top',Math.min(Math.max(top,12),Math.max(12,window.innerHeight-240))+'px');
 };
 positionDrawer();window.addEventListener('resize',positionDrawer);window.addEventListener('scroll',positionDrawer,{passive:true});

 drawer.querySelector('[name=min_years]').placeholder='Min. years';
 drawer.querySelector('[name=max_years]').placeholder='Max. years';
 const form=drawer.querySelector('form'),overlay=document.createElement('div');overlay.id='enter-filter-overlay';document.body.append(overlay);
 let inert=[];
 function close(){document.body.classList.remove('enter-filter-open','enter-candidate-drawer-open');button.setAttribute('aria-expanded','false');inert.forEach(([el,value])=>el.inert=value);inert=[];button.focus();}
 const desktop=window.matchMedia('(min-width: 1100px)');
 function syncMode(){inert.forEach(([el,value])=>el.inert=value);inert=[];drawer.setAttribute('aria-modal',String(!desktop.matches));if(!desktop.matches&&document.body.classList.contains('enter-candidate-drawer-open')){let current=drawer;while(current.parentElement&&current.parentElement!==document.documentElement){for(const sibling of current.parentElement.children){if(sibling!==current&&sibling!==overlay){inert.push([sibling,sibling.inert]);sibling.inert=true;}}current=current.parentElement;}}}
 desktop.addEventListener('change',syncMode);
 function open(){document.body.classList.add('enter-filter-open','enter-candidate-drawer-open');button.setAttribute('aria-expanded','true');syncMode();positionDrawer();requestAnimationFrame(positionDrawer);drawer.querySelector('.enter-filter-close').focus();}
 button.addEventListener('click',()=>document.body.classList.contains('enter-candidate-drawer-open')?close():open());overlay.addEventListener('click',close);drawer.querySelector('.enter-filter-close').addEventListener('click',close);
 drawer.addEventListener('keydown',event=>{if(event.key==='Escape'){event.preventDefault();close();}if(event.key==='Tab'&&!desktop.matches){const nodes=[...drawer.querySelectorAll('a[href],button,input:not([type=hidden]),select,summary')].filter(el=>!el.disabled&&el.getClientRects().length);const first=nodes[0],last=nodes.at(-1);if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus();}else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus();}}});
 const source=form.elements.skill_terms;let skills=[];
 const editor=document.createElement('div');editor.className='enter-skill-editor';const input=document.createElement('input');input.type='text';input.id=source.id+'-editor';input.placeholder='Add skill…';input.setAttribute('aria-describedby','enter-skill-help');input.setAttribute('aria-label','Add skill');input.maxLength=200;
 source.after(editor);source.type='hidden';drawer.querySelector('label[for="'+source.id+'"]').htmlFor=input.id;
 function render(){editor.replaceChildren();skills.forEach((skill,index)=>{const chip=document.createElement('span');chip.className='enter-skill-chip';const label=document.createElement('span');label.textContent=skill;const remove=document.createElement('button');remove.type='button';remove.textContent='×';remove.setAttribute('aria-label','Remove skill '+skill);remove.addEventListener('mousedown',event=>event.preventDefault());remove.addEventListener('click',()=>{skills.splice(index,1);render();input.focus();});chip.append(label,remove);editor.append(chip);});editor.append(input);source.value=skills.join(', ');}
 skills=source.value.split(',').map(x=>x.trim()).filter(Boolean);render();
 function commit(){const added=input.value.split(',').map(x=>x.trim()).filter(Boolean);const merged=[...skills];added.forEach(x=>{if(!merged.some(v=>v.toLowerCase()===x.toLowerCase()))merged.push(x);});input.setCustomValidity(merged.join(', ').length>200?'Keep skills within 200 characters.':'');if(!input.checkValidity()){input.reportValidity();return false;}skills=merged;input.value='';render();return true;}
 input.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===','){event.preventDefault();commit();}else if(event.key==='Backspace'&&!input.value&&skills.length){skills.pop();render();}});input.addEventListener('input',()=>input.setCustomValidity(''));input.addEventListener('blur',()=>{if(input.value.trim())commit();});
 function range(low,high,label){const a=form.elements[low],b=form.elements[high];b.setCustomValidity(a.value!==''&&b.value!==''&&Number(a.value)>Number(b.value)?'Maximum '+label+' must be at least the minimum.':'');}
 form.addEventListener('input',()=>{range('min_years','max_years','experience');range('min_ctc','max_ctc','CTC');});
 form.addEventListener('submit',event=>{if(!commit()){event.preventDefault();return;}range('min_years','max_years','experience');range('min_ctc','max_ctc','CTC');if(!form.reportValidity())event.preventDefault();});
 if(drawer.querySelector('.errorlist'))open();
});})();
