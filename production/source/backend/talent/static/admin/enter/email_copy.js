(() => {
 'use strict';
 document.addEventListener('DOMContentLoaded', () => {
  const list=document.getElementById('changelist');if(!list)return;
  const status=document.createElement('span');status.className='enter-email-status';status.setAttribute('role','status');
  async function copy(value,button){try{await navigator.clipboard.writeText(value);button.textContent='Copied';status.textContent='Email copied';}catch{status.textContent='Copy unavailable. Select the email address and copy it.';}}
  function wire(){
   list.querySelectorAll('td.field-work_email').forEach(cell=>{
    if(cell.querySelector('a')||!cell.textContent.includes('@'))return;
    const link=document.createElement('a');link.href='mailto:'+cell.textContent.trim();link.textContent=cell.textContent.trim();cell.replaceChildren(link);
   });
   list.querySelectorAll('a[href^="mailto:"]').forEach(link=>{
    if(link.closest('.enter-email-copy'))return;
    const email=link.getAttribute('href').slice(7),wrap=document.createElement('span');wrap.className='enter-email-copy';link.before(wrap);wrap.append(link);
    const button=document.createElement('button');button.type='button';button.textContent=email+' · Copy';button.setAttribute('aria-label','Copy email '+email);button.addEventListener('click',event=>{event.preventDefault();event.stopPropagation();copy(email,button);});wrap.append(button);
   });
  }
  status.classList.add('visually-hidden');list.prepend(status);
  wire();const table=document.getElementById('result_list');if(table)new MutationObserver(wire).observe(table,{childList:true,subtree:true});
 });
})();
