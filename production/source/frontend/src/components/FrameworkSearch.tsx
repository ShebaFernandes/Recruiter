import {createPortal} from 'react-dom'
import { useEffect, useRef, useState } from 'react'
import { SlidersHorizontal, X, ChevronRight } from 'lucide-react'
import { intelligenceRequest } from '../api'
import './framework-search.css'

type Filter = { id: string; label: string; investigate: string }
type Group = { id: string; label: string; filters: Filter[] }
type Role = { required_domains: string[]; domain_choices: string[]; optional_domains: string[]; requires_domain_context: boolean; leadership: 'none' | 'required' | 'conditional' }
export type Framework = { version: string; universal: Group; domains: Group[]; leadership: Group; roles: Record<string, Role> }
export type FrameworkCriteria = { framework_version: string; engineering_role: string; domains: string[]; leadership: boolean; framework_filters: string[] }

export default function FrameworkSearch({ onSearch, activeCriteria, triggerLabel = 'Engineering framework filters', selectionTarget }: { selectionTarget?:HTMLElement|null; triggerLabel?: string; onSearch: (criteria: FrameworkCriteria) => void; activeCriteria?: Partial<FrameworkCriteria> }) {
  const [open, setOpen] = useState(false)
  const [framework, setFramework] = useState<Framework | null>(null)
  const [error, setError] = useState('')
  const [role, setRole] = useState(activeCriteria?.engineering_role || '')
  const [domains, setDomains] = useState<string[]>(activeCriteria?.domains || [])
  const [leadership, setLeadership] = useState(activeCriteria ? activeCriteria.leadership ? 'yes' : 'no' : '')
  const [filters, setFilters] = useState<string[]>(activeCriteria?.framework_filters || [])
  const [find, setFind] = useState('')
  const [dirty, setDirty] = useState(false)
  const [showAllRoles, setShowAllRoles] = useState(false)
  const panel = useRef<HTMLDivElement>(null), trigger = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if ((!open && !activeCriteria?.engineering_role) || framework) return
    let active = true
    intelligenceRequest<Framework>('/intelligence/framework/v1/').then(data => {
      if (active) { setFramework(data); setError('') }
    }).catch((reason: Error) => { if (active) setError(reason.message) })
    return () => { active = false }
  }, [open, framework, activeCriteria?.engineering_role])
  useEffect(() => {
    if (!open) return
    const previous = document.body.style.overflow, returnFocus = trigger.current
    document.body.style.overflow = 'hidden'
    panel.current?.focus()
    return () => { document.body.style.overflow = previous; returnFocus?.focus() }
  }, [open])
  const mapping = framework?.roles[role]
  const withLeadership = mapping?.leadership === 'required' || leadership === 'yes'
  const groups = framework ? [framework.universal, ...framework.domains.filter(group => domains.includes(group.id)), ...(withLeadership ? [framework.leadership] : [])] : []
  const allFilters = framework ? [framework.universal, ...framework.domains, framework.leadership].flatMap(g => g.filters) : []
  const ready = Boolean(mapping && (!mapping.requires_domain_context || domains.length) && (!mapping.domain_choices.length || mapping.domain_choices.some(domain => domains.includes(domain))) && (mapping.leadership !== 'conditional' || leadership))
  function changeDomains(next: string[]) {
    setDomains(next); setDirty(true)
    const allowed = framework ? [framework.universal, ...framework.domains.filter(g => next.includes(g.id)), ...(withLeadership ? [framework.leadership] : [])].flatMap(g => g.filters.map(f => f.id)) : []
    setFilters(old => old.filter(id => allowed.includes(id)))
  }
  const chip = (id: string) => <button className="framework-chip" type="button" key={id} aria-label={`Remove ${allFilters.find(f => f.id === id)?.label}`} onClick={() => {setFilters(old => old.filter(f => f !== id));setDirty(true)}}>{allFilters.find(f => f.id === id)?.label}<X size={12}/></button>
  const relevant = mapping ? [...mapping.required_domains, ...mapping.domain_choices, ...mapping.optional_domains, ...domains] : []
  const domainOption = (domain: Group) => <label key={domain.id} className="framework-choice"><input type="checkbox" checked={domains.includes(domain.id)} disabled={mapping?.required_domains.includes(domain.id)} onChange={event => changeDomains(event.target.checked ? [...domains, domain.id] : domains.filter(value => value !== domain.id))} /><span>{domain.label}{mapping?.required_domains.includes(domain.id) && <small>Required for role</small>}</span></label>
  const selection = role && framework && <div className="framework-selection" aria-label="Selected engineering filters"><span className="framework-role">{role}</span>{domains.filter(id => !mapping?.required_domains.includes(id)).map(id => <span className="framework-domain" key={id}>{framework?.domains.find(g => g.id === id)?.label}{!mapping?.required_domains.includes(id) && <button type="button" aria-label={`Remove domain ${framework?.domains.find(g => g.id === id)?.label}`} onClick={() => changeDomains(domains.filter(d => d !== id))}><X size={12}/></button>}</span>)}{filters.slice(0,6).map(chip)}{filters.length>6&&<details className="framework-more-selected"><summary>+{filters.length-6} more selected</summary><div>{filters.slice(6).map(chip)}</div></details>}{dirty && <span className="framework-pending">Not applied · <button type="button" disabled={!ready} onClick={() => {if(ready&&framework){onSearch({framework_version:framework.version,engineering_role:role,domains,leadership:Boolean(withLeadership),framework_filters:filters});setDirty(false)}}}>Apply changes</button></span>}</div>
  return <section className="framework-search" aria-label="Engineering framework filters">
    <div className="framework-launch"><div><span className="framework-eyebrow">MAKE IT SPECIFIC</span><p>Start with a search. Refine with engineering evidence.</p></div><button ref={trigger} type="button" className="framework-trigger" aria-label="Engineering framework filters" aria-expanded={open} aria-haspopup="dialog" onClick={() => setOpen(true)}><SlidersHorizontal size={16}/>{triggerLabel}{filters.length > 0 && <span>{filters.length}</span>}</button></div>
    {selectionTarget ? createPortal(selection,selectionTarget) : selection}
    <div hidden={!open} className="framework-overlay"><button className="framework-backdrop" type="button" tabIndex={-1} aria-label="Dismiss engineering filters" onClick={() => setOpen(false)}/><div ref={panel} className="framework-drawer" role="dialog" aria-modal="true" aria-labelledby="framework-title" tabIndex={-1} onKeyDown={event => {
      if(event.key==='Escape'){event.stopPropagation();setOpen(false)}
      if(event.key==='Tab'){const controls=panel.current?.querySelectorAll<HTMLElement>('button:not(:disabled),input:not(:disabled),select:not(:disabled),summary');const visible=Array.from(controls||[]).filter(e=>e.getClientRects().length);const first=visible[0],last=visible.at(-1);if(event.shiftKey&&(document.activeElement===first||document.activeElement===panel.current)){event.preventDefault();last?.focus()}else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first?.focus()}}
    }}>
      <header className="framework-drawer-head"><div><span className="framework-eyebrow">ENGINEERING EVIDENCE</span><h2 id="framework-title">Shape your search</h2><p>Choose a role. Explore only the evidence that matters.</p></div><button type="button" aria-label="Close engineering filters" onClick={() => setOpen(false)}><X size={20}/></button></header>
      {error && <p role="alert">{error}<button type="button" onClick={()=>{setError('');setOpen(false)}}>Close and retry</button></p>}
      {!framework && !error && open && <p role="status">Loading engineering framework…</p>}
      {framework && <form onSubmit={event => { event.preventDefault(); if (ready) {onSearch({ framework_version: framework.version, engineering_role: role, domains, leadership: Boolean(withLeadership), framework_filters: filters });setDirty(false);setOpen(false)} }}>
        <div className="framework-drawer-body"><label className="framework-role-picker">Engineering role<select aria-label="Engineering role" value={role} onChange={event => {
          const value = event.target.value; setRole(value); setDomains(framework.roles[value]?.required_domains || []); setLeadership(''); setFilters([]);setFind('');setDirty(true)
        }}><option value="">Choose a role</option>{Object.keys(framework.roles).filter(label => showAllRoles || label === role || ['Backend Engineer', 'Frontend Engineer', 'Full-Stack Engineer', 'Mobile Engineer', 'AI Engineer', 'ML Engineer', 'Data Scientist', 'Data Engineer', 'DevOps Engineer', 'SRE', 'Platform Engineer', 'QA Engineer', 'Security Engineer', 'Solutions Engineer', 'Engineering Manager', 'Founding Engineer', 'CTO'].includes(label)).map(label => <option key={label}>{label}</option>)}</select></label><button type="button" className="framework-role-toggle" onClick={() => setShowAllRoles(value => !value)}>{showAllRoles ? 'Show core roles' : 'Show all roles'}</button>
        {!mapping && <div className="framework-start"><SlidersHorizontal size={24}/><h3>Let the role guide the filters</h3><p>Universal evidence, specialist domains and leadership criteria become available here. Nothing is required until you choose it.</p></div>}
        {mapping && <>
          <details className="framework-group" open><summary>Technical domains <span>{domains.length} selected</span></summary><div className="framework-options">{framework.domains.filter(g => relevant.includes(g.id)).map(domainOption)}</div><details className="framework-other-domains"><summary>{relevant.length ? 'Explore other domains' : 'Choose technical domains'}</summary><div className="framework-options">{framework.domains.filter(g => !relevant.includes(g.id)).map(domainOption)}</div></details></details>
          {mapping.requires_domain_context && <p className="framework-hint">Select the technical domains relevant to this role.</p>}
          {mapping.domain_choices.length > 0 && <p className="framework-hint">Choose at least one relevant domain: {mapping.domain_choices.map(id => framework.domains.find(domain => domain.id === id)?.label).join(', ')}.</p>}
          {mapping.leadership === 'required' && <p className="framework-hint">Leadership filters apply to this role.</p>}
          {mapping.leadership === 'conditional' && <label>Does organisational leadership apply?<select aria-label="Does organisational leadership apply?" value={leadership} onChange={event => {setLeadership(event.target.value);setFilters(old=>old.filter(id=>!framework.leadership.filters.some(f=>f.id===id)));setDirty(true)}}><option value="">Choose</option><option value="yes">Yes</option><option value="no">No</option></select></label>}
          <label className="framework-find">Find an evidence filter<input type="search" value={find} onChange={e=>setFind(e.target.value)} placeholder="Find within your role’s filters…"/></label>
          {groups.map(group => <details className="framework-group" key={`${group.id}-${Boolean(find)}`} open><summary>{group.label}<span>{group.filters.filter(f=>filters.includes(f.id)).length ? `${group.filters.filter(f=>filters.includes(f.id)).length} selected` : `${group.filters.length} options`}</span><ChevronRight size={14}/></summary><div className="framework-options">{group.filters.filter(f=>`${f.label} ${f.investigate}`.toLowerCase().includes(find.toLowerCase())).map(filter => <label className="framework-choice" key={filter.id} title={filter.investigate}><input type="checkbox" aria-label={filter.label} checked={filters.includes(filter.id)} onChange={event => {setFilters(old => event.target.checked ? [...old, filter.id] : old.filter(value => value !== filter.id));setDirty(true)}}/><span>{filter.label}<small>{filter.investigate}</small></span></label>)}</div></details>)}
          {find&&!groups.some(g=>g.filters.some(f=>`${f.label} ${f.investigate}`.toLowerCase().includes(find.toLowerCase())))&&<p role="status">No evidence filters match “{find}”. Try a different term or explore another domain.</p>}
          <p className="framework-hint">Missing evidence means Not Established, not a lack of skill. Search includes only candidates you have permission to view.</p>
        </>}
        </div><footer className="framework-drawer-footer"><button type="button" onClick={()=>{setFilters([]);setFind('');setDirty(true)}}>Clear evidence selections</button><button className="primary" disabled={!ready}>Search engineering evidence</button></footer>
      </form>}
    </div></div>
  </section>
}
