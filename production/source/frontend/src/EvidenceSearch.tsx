import {X} from 'lucide-react'
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import type { Candidate } from './types'
import type { FrameworkCriteria } from './components/FrameworkSearch'
import { intelligenceRequest } from './api'
import EngineeringIntelligence from './EngineeringIntelligence'
import './evidenceSearch.css'

type SignalCondition = {signal:string;detail:string;value:string;operator:'exact'|'contains'}
type SkillCondition = {name:string;min_years:string|null;recent_months:number|null;stack_role:string}
type NumericCondition = { unit: string; period: string; minimum: string | null; maximum: string | null; signal: string; context: string }
type Rule = { field: string; value: string }
type RequirementGroup = { options: Rule[]; label: string }
type PreferenceGroup = { preferred: Rule | null; alternatives: Rule[]; label: string }
type Question = { id:string; text:string; kind:string; choices:{value:string;label:string}[] }
type Interpretation = { intent_id:number; revision:number; criteria:Criteria; questions:Question[]; ready:boolean; notice:string; notes?:string[] }
export type Criteria = { mandate_evidence?:{wording:string;kind:string}[]; mandate_ambiguities?:{id:string;wording:string;options:string[]}[]; min_current_tenure_months:number|null; max_current_tenure_months:number|null; career_track:string; min_direct_reports:number|null; signal_conditions:SignalCondition[]; last_contacted_before:string|null;has_interview_feedback:boolean|null;candidate_interest:string;cv_updated_within_months:number|null;screened_within_months:number|null;validated_within_months:number|null; skill_evidence:SkillCondition[]; required_any: RequirementGroup[]; preferences: PreferenceGroup[]; excluded: Rule[]; problem_query: string;
  desired_role:string; preferred_location:string; company_type: string; industry: string; role: string; required_skills: string[]; max_salary_lpa: string | null;
  max_current_salary_lpa: string | null; notice_period_days: number | null;
  company: string; previous_company: string; education: string; employment_type: string;
  work_preference: string; project: string; ownership: string; production_depth: string;
  personal_only: boolean; minimum_status: string; numeric_filters: NumericCondition[]; domain: string; min_experience: string | null; max_experience: string | null;
  location: string; signals: string[]; min_events_per_day: string | null;
  recent_months: number | null; preferred: string; alternative: string } & Partial<FrameworkCriteria>
export type EngineeringSaved = {criteria: Criteria; keyword_mode: 'all' | 'any'; stage_filter: string}
type Signal = { key: string; label: string; domain: string }
type Finding = { id: number; finding: string; origin: string; status: string;
  demonstrated_on?: string | null; last_established_at?: string;
  evidence: { id: number; quote: string; source_id?: number; title?: string; kind?: string }[] }
type PreferenceOutcome = { label:string; result:string; explanation:string }
type RankingFactor = { name: string; label: string; state: string; explanation: string;
  verification: string | null; assertion_ids: number[]; weight: number }
type Result = { profile?: Candidate; candidate: { id: number; name: string; headline: string; experience: string | null; location: string; current_company?: string; notice_period_days?: number | null; expected_salary_lpa?: string | null; skills?: string[] };
  semantic_matches?: Finding[]; reasons: string[]; missing: string[]; assertions: Finding[];
  ranking: { role_relevance?: {state:string;explanation:string}; technical_transferability?: {state:string;explanation:string}; relevant_findings: number; evidence_strength: number; version: string; known_factors: number; total_factors: number; explanation: string; factors: Record<string,RankingFactor>; preferences?: {groups:PreferenceOutcome[];explanation:string} } }
type Results = { mismatches?:{id:number;name:string;reasons:string[]}[]; results: Result[]; requires_verification: Result[] }
const extraDefaults = { min_current_tenure_months:null, max_current_tenure_months:null, career_track:"", min_direct_reports:null, signal_conditions:[] as SignalCondition[], last_contacted_before:null,has_interview_feedback:null,candidate_interest:'',cv_updated_within_months:null,screened_within_months:null,validated_within_months:null, skill_evidence:[] as SkillCondition[], required_any: [] as RequirementGroup[], preferences: [] as PreferenceGroup[], excluded: [] as Rule[],
  desired_role:'', preferred_location:'', company_type: '', industry: '', problem_query: '', role: '', required_skills: [] as string[], max_salary_lpa: null, max_current_salary_lpa: null,
  notice_period_days: null, company: '', previous_company: '', education: '', employment_type: '',
  work_preference: '', project: '', ownership: '', production_depth: '', personal_only: false,
  minimum_status: '', numeric_filters: [] as NumericCondition[],
}
function experienceOptions(value:string|null){return [...new Set([...Array.from({length:41},(_,n)=>n),...(value==null?[]:[Number(value)])])].sort((a,b)=>a-b)}
const readable = (s: string) => s.replaceAll('_', ' ')
async function executeCriteria(criteria: Criteria, interpretation: Interpretation | null, sourceRole?:number, includePipeline=false): Promise<Results> {
  return intelligenceRequest<Results>('/intelligence/search/execute/', {method:'POST',body:JSON.stringify({
    source_role:sourceRole, include_pipeline:includePipeline,
    intent_id:interpretation?.intent_id,intent_revision:interpretation?.revision,
    criteria:{...criteria,required_skills:criteria.required_skills.filter(Boolean)},
  })})
}
function keywordCriteria(criteria: Criteria, mode: string): Criteria {
  return mode === 'any' && criteria.required_skills.length > 0 ? {...criteria, required_skills:[], required_any:[...criteria.required_any,{label:'Resume keywords',options:criteria.required_skills.map(value=>({field:'skill',value}))}]} : criteria
}
export default function EvidenceSearch({ query, structuredCriteria, sourceRole, contextRole, onResults, onOpenProfile, filterChipRef, renderCandidate, renderToolbar, savedSearch, onSnapshot, onExecuted, stageOverrides = {} }: {
  stageOverrides?:Record<number,string>; filterChipRef?:(element:HTMLDivElement|null)=>void; renderCandidate?:(candidate:Candidate)=>ReactNode; renderToolbar?:(count:number,refine:()=>void,stageControl:ReactNode)=>ReactNode;
  savedSearch?: EngineeringSaved; onSnapshot?: (value: EngineeringSaved | null) => void; onExecuted?: (query:string,snapshot:EngineeringSaved,executionId:string)=>void;
  structuredCriteria?: FrameworkCriteria; sourceRole?:number; contextRole?:number; query:string; onResults?:(visible:boolean)=>void; onOpenProfile?:(id:number)=>void;
}) {
  const [criteria, setCriteria] = useState<Criteria | null>(null)
  const [catalog, setCatalog] = useState<Signal[]>([])
  const [interpretation,setInterpretation] = useState<Interpretation | null>(null)
  const [error, setError] = useState('')
  const [results, setResults] = useState<Results | null>(null)
  const [busy, setBusy] = useState(true)
  const [rankingStale,setRankingStale] = useState(false)
  const [visibleCount,setVisibleCount] = useState(20)
  const [filtersDirty,setFiltersDirty] = useState(false)
  const [stageFilter,setStageFilter] = useState(savedSearch?.stage_filter || '')
  const [referenceFiltersOpen, setReferenceFiltersOpen] = useState(false)
  const [advancedFiltersOpen, setAdvancedFiltersOpen] = useState(false)
  const [keywordMode, setKeywordMode] = useState<'all' | 'any'>(savedSearch?.keyword_mode || 'all')
  const [candidateId, setCandidateId] = useState<number | null>(null)
  const lastExecuted=useRef<EngineeringSaved|null>(null)
  const recordExecution=useCallback((snapshot:EngineeringSaved)=>{
    lastExecuted.current=snapshot
    onExecuted?.(query,snapshot,crypto.randomUUID())
  },[query,onExecuted])
  useEffect(() => {
    let active = true
    Promise.all([
      intelligenceRequest<Interpretation>('/intelligence/search/interpret/', {method:'POST',body:JSON.stringify({query, ...(savedSearch ? {criteria: savedSearch.criteria} : structuredCriteria ? {criteria: structuredCriteria} : sourceRole ? {source_role:sourceRole} : {})})}),
      intelligenceRequest<Signal[]>('/intelligence/catalog/'),
    ]).then(async ([response,signals]) => {
      if (!active) return
      const intent={...response,ready:response.ready ?? true,questions:response.questions || []}
      const next={...extraDefaults,...intent.criteria}
      setInterpretation(intent);setCriteria(next);setCatalog(signals)
      onResults?.(true)
      if (intent.ready) {
        const matches = await executeCriteria(keywordCriteria(next, savedSearch?.keyword_mode || 'all'), intent, contextRole||sourceRole, false)
        if(active)setResults(matches)
        recordExecution({criteria:next,keyword_mode:savedSearch?.keyword_mode||'all',stage_filter:savedSearch?.stage_filter||''})
      }
    }).catch(e => {if(active)setError(e.message)})
      .finally(() => {if(active)setBusy(false)})
    return () => {active=false}
  }, [query,onResults,structuredCriteria,sourceRole,savedSearch,recordExecution,contextRole])
  useEffect(() => {
    onSnapshot?.(criteria && interpretation?.ready && !busy && !error ? {criteria, keyword_mode:keywordMode, stage_filter:stageFilter} : null)
  }, [criteria,interpretation?.ready,busy,error,keywordMode,stageFilter,onSnapshot])
  async function run() {
    if(!criteria) return
    setBusy(true);setError('');setCandidateId(null)
    try {
      const effective = keywordCriteria(criteria, keywordMode)
      setResults(await executeCriteria(effective,interpretation,contextRole||sourceRole));recordExecution({criteria,keyword_mode:keywordMode,stage_filter:stageFilter});setRankingStale(false)
      setFiltersDirty(false);setVisibleCount(20);setReferenceFiltersOpen(false);setAdvancedFiltersOpen(false);onResults?.(true)
    } catch(e) {setError(e instanceof Error ? e.message : 'Search failed')}
    finally {setBusy(false)}
  }
  function update(key: keyof Criteria, value: string | number | boolean | string[] | NumericCondition[] | SkillCondition[] | SignalCondition[] | RequirementGroup[] | PreferenceGroup[] | Rule[] | null) {
    setCriteria(c => c ? { ...c, [key]: value } : c); setFiltersDirty(true)
  }
  const filteredResults=results ? {
    results:results.results.filter(row => !stageFilter || (stageOverrides[row.candidate.id] ?? row.profile?.stage)===stageFilter || (stageFilter==='viewed' && row.profile?.viewed) || (stageFilter==='unviewed' && !row.profile?.viewed)),
    requires_verification:results.requires_verification.filter(row => !stageFilter || (stageOverrides[row.candidate.id] ?? row.profile?.stage)===stageFilter || (stageFilter==='viewed' && row.profile?.viewed) || (stageFilter==='unviewed' && !row.profile?.viewed)),
  } : null
  return <section className={`evidence-search ${renderCandidate ? 'original-candidate-results results-view recruiter-results-ui' + (referenceFiltersOpen ? ' reference-filters-open' : '') : ''}`} aria-label="Engineering evidence search">
    <h2>{interpretation && !interpretation.ready ? 'One detail before searching' : 'Candidates'}</h2><p>{query}</p>
    {error && <p role="alert">{error}</p>}
    {busy && <p role="status">{results ? 'Updating candidates…' : 'Searching candidates…'}</p>}
    {interpretation && !interpretation.ready && <section aria-label="Search clarification questions">
      <h3>Clarify these requirements before searching</h3>
      {interpretation.questions.map(question => <Clarification key={question.id} question={question} busy={busy}
        answer={async (choice,rule) => {
          setBusy(true);setError('')
          try {
            const result=await intelligenceRequest<Interpretation>(`/intelligence/search/${interpretation.intent_id}/clarify/`, {
              method:'POST',body:JSON.stringify({revision:interpretation.revision,question_id:question.id,choice,condition:rule}),
            })
            const next={...extraDefaults,...result.criteria}
            setInterpretation(result);setCriteria(next)
            if(result.ready) {
              onResults?.(true)
              setResults(await executeCriteria(next,result));recordExecution({criteria:next,keyword_mode:keywordMode,stage_filter:stageFilter})
            }
          } catch(e) {setError(e instanceof Error ? e.message : 'Could not apply clarification')}
          finally {setBusy(false)}
        }} />)}
    </section>}
    {criteria && (!interpretation || interpretation.ready) && <details className="search-refinements" hidden={Boolean(renderToolbar && !advancedFiltersOpen)} open={renderToolbar ? advancedFiltersOpen : undefined}><summary>More filters</summary>{renderToolbar && <button type="button" onClick={() => setAdvancedFiltersOpen(false)}>Close more filters</button>}<form onSubmit={e => { e.preventDefault(); void run() }}>
      <p>Adjust your search, then apply. Missing information stays separate from confirmed matches.</p>
      {(sourceRole||contextRole)&&Boolean(criteria.mandate_evidence?.length)&&<details className="search-filter-group"><summary>Hiring requirements</summary><p>Changes here apply only to this search. The approved hiring brief stays unchanged.</p>{criteria.mandate_evidence?.map((requirement,index)=><label key={index}>{readable(requirement.kind)}<textarea value={requirement.wording} onChange={e=>{setCriteria({...criteria,mandate_evidence:criteria.mandate_evidence?.map((item,i)=>i===index?{...item,wording:e.target.value}:item)});setFiltersDirty(true)}}/></label>)}</details>}
      <ConditionSummary criteria={criteria} catalog={catalog} />
      <RequirementEditor criteria={criteria} setCriteria={next => {setCriteria(next);setFiltersDirty(true)}} />
      <details className="search-filter-group" open><summary>Experience, career & availability</summary><section aria-label="Traditional Filters">
      <div className="evidence-fields">
        {([['min_experience','Minimum years'],['max_experience','Maximum years']] as const).map(([key,title]) => <label key={key}>{title}<input type="number" min="0" step="0.1" value={criteria[key] ?? ''} onChange={e => update(key,e.target.value === '' ? null : e.target.value)} /></label>)}
        <label>Exact location<input value={criteria.location} onChange={e => update('location',e.target.value)} /></label>
      </div>
      <details open={!renderCandidate}><summary>Role, career and availability</summary>
        <div className="evidence-fields">
          {([['desired_role','Desired role (shared by candidate)'],['preferred_location','Preferred location (shared by candidate)'],['industry','Industry'],['role','Current title'],['company','Current company'],['previous_company','Previous company'],
             ['education','Education contains']] as const).map(([key,title]) =>
            <label key={key}>{title}<input value={criteria[key]} onChange={e => update(key,e.target.value)} /></label>)}
          <label>Career track<select value={criteria.career_track} onChange={e=>update('career_track',e.target.value)}><option value="">Any / unknown allowed</option><option value="ic">Individual contributor</option><option value="manager">People manager</option></select></label>
          {([['min_current_tenure_months','Minimum current-job tenure (months)'],['max_current_tenure_months','Maximum current-job tenure (months)'],['min_direct_reports','Minimum direct reports']] as const).map(([key,title])=><label key={key}>{title}<input type="number" min="0" step="1" value={criteria[key] ?? ''} onChange={e=>update(key,e.target.value === '' ? null : Number(e.target.value))} /></label>)}
          <label>Required skills (comma separated)<input value={criteria.required_skills.join(', ')}
            onChange={e => update('required_skills',e.target.value.split(',').map(v => v.trim()))} /></label>
          {([['max_salary_lpa','Maximum expected compensation (LPA)'],['max_current_salary_lpa','Maximum current compensation (LPA)'],
             ['notice_period_days','Maximum notice period (days)']] as const).map(([key,title]) =>
            <label key={key}>{title}<input type="number" min="0" step={key === 'notice_period_days' ? '1' : '0.01'}
              value={criteria[key] ?? ''} onChange={e => update(key,e.target.value === '' ? null : key === 'notice_period_days' ? Number(e.target.value) : e.target.value)} /></label>)}
          {([['company_type','Company type',['','product','services','both']],['work_preference','Work mode',['','Remote','Hybrid','On-site','Flexible']],
             ['employment_type','Employment type',['','Full-time','Part-time','Contract','Internship']]] as const).map(([key,title,choices]) =>
            <label key={key}>{title}<select value={criteria[key]} onChange={e => update(key,e.target.value)}>
              {choices.map(choice => <option key={choice} value={choice}>{choice ? readable(choice) : 'Any'}</option>)}</select></label>)}
        </div>
      </details>
      <details><summary>ENTER history and data freshness</summary><p>Uses your recorded interactions. Missing contact or screening dates require verification.</p><label>Last contact before<input type="date" value={criteria.last_contacted_before || ''} onChange={e=>update('last_contacted_before',e.target.value || null)} /></label><label>Recorded interview feedback<select value={criteria.has_interview_feedback===null?'':String(criteria.has_interview_feedback)} onChange={e=>update('has_interview_feedback',e.target.value===''?null:e.target.value==='true')}><option value="">Any</option><option value="true">Present</option><option value="false">No ENTER feedback recorded</option></select></label><label>Candidate interest<select value={criteria.candidate_interest} onChange={e=>update('candidate_interest',e.target.value)}><option value="">Any</option><option value="interested">Interested</option><option value="not_interested">Not interested</option></select></label>{([['cv_updated_within_months','CV updated within months'],['screened_within_months','Screened within months'],['validated_within_months','Evidence validated within months']] as const).map(([key,title])=><label key={key}>{title}<input type="number" min={1} max={120} value={criteria[key] ?? ''} onChange={e=>update(key,e.target.value?Number(e.target.value):null)} /></label>)}</details>
      <details><summary>Skill duration and last use</summary>{criteria.skill_evidence.map((condition,index) => {
        const change = (patch:Partial<SkillCondition>) => update('skill_evidence',criteria.skill_evidence.map((row,i) => i===index?{...row,...patch}:row))
        return <fieldset key={index}><legend>Skill requirement {index+1}</legend><label>Technology<input value={condition.name} onChange={e=>change({name:e.target.value})} required /></label><label>Minimum years using technology<input type="number" min={0} step="0.1" value={condition.min_years ?? ''} onChange={e=>change({min_years:e.target.value || null})} /></label><label>Skill used within months<input type="number" min={1} max={120} value={condition.recent_months ?? ''} onChange={e=>change({recent_months:e.target.value?Number(e.target.value):null})} /></label><label>Technology role<select value={condition.stack_role} onChange={e=>change({stack_role:e.target.value})}><option value="">Any</option><option value="primary">Primary</option><option value="secondary">Secondary</option></select></label><button type="button" onClick={()=>update('skill_evidence',criteria.skill_evidence.filter((_,i)=>i!==index))}>Remove skill requirement</button></fieldset>
      })}<button type="button" disabled={criteria.skill_evidence.length>=30} onClick={()=>update('skill_evidence',[...criteria.skill_evidence,{name:'',min_years:null,recent_months:null,stack_role:''}])}>Add skill requirement</button></details>
      </section></details>
      <details className="search-filter-group" open={!renderCandidate}><summary>Universal engineering evidence</summary><section aria-label="Universal Engineering Filters">
      <label>Engineering problem to match by meaning<input value={criteria.problem_query}
        onChange={e => update('problem_query',e.target.value)} maxLength={4000}
        placeholder="For example: kept checkout working when a payment partner failed" /></label>
      <p>Uses local semantic matching of engineering evidence. Clear this field to search using structured filters only. Similarity is not proof of competence.</p>
      <div className="evidence-fields">
        {([['min_events_per_day','Minimum events/day'],['recent_months','Recent work within months']] as const).map(([key,title]) => <label key={key}>{title}<input type="number" min={key === 'recent_months' ? 1 : 0} step="1" value={criteria[key] ?? ''} onChange={e => update(key,e.target.value === '' ? null : key === 'recent_months' ? Number(e.target.value) : e.target.value)} /></label>)}
        {([['preferred','Preferred technology'],['alternative','Acceptable alternatives (comma separated)'],['project','Engineering project'],['ownership','Ownership evidence contains'],['production_depth','Production evidence contains']] as const).map(([key,title]) => <label key={key}>{title}<input value={criteria[key]} onChange={e => update(key,e.target.value)} /></label>)}
        <label>Minimum evidence status<select value={criteria.minimum_status} onChange={e => update('minimum_status',e.target.value)}>{['','supported','recruiter_assessed','verified'].map(value => <option key={value} value={value}>{value ? readable(value) : 'Any'}</option>)}</select></label>
        <label><input type="checkbox" checked={criteria.personal_only} onChange={e => update('personal_only',e.target.checked)} /> Require explicit individual contribution</label>
      </div>
      <details><summary>Conditions from original evidence</summary>{criteria.signal_conditions.map((condition,index)=>{
        const change=(patch:Partial<SignalCondition>)=>update('signal_conditions',criteria.signal_conditions.map((row,i)=>i===index?{...row,...patch}:row))
        return <fieldset key={index}><legend>Evidence condition {index+1}</legend><label>Capability<select value={condition.signal} required onChange={e=>change({signal:e.target.value})}><option value="">Choose capability</option>{catalog.map(signal=><option key={signal.key} value={signal.key}>{signal.label} ({readable(signal.domain)})</option>)}</select></label><label>Source detail<select value={condition.detail} onChange={e=>change({detail:e.target.value})}>{['joined_stage','ownership','production_depth','leadership_scope','domain_context','career_progression','tenure_context','architecture_decision','technologies','employment_company'].map(field=><option key={field} value={field}>{readable(field)}</option>)}</select></label><label>Comparison<select value={condition.operator} onChange={e=>change({operator:e.target.value as 'exact'|'contains'})}><option value="exact">Exact value</option><option value="contains">Contains text</option></select></label><label>Required source value<input value={condition.value} required maxLength={2000} onChange={e=>change({value:e.target.value})} /></label><button type="button" onClick={()=>update('signal_conditions',criteria.signal_conditions.filter((_,i)=>i!==index))}>Remove evidence condition</button></fieldset>
      })}<button type="button" disabled={criteria.signal_conditions.length>=30} onClick={()=>update('signal_conditions',[...criteria.signal_conditions,{signal:'',detail:'joined_stage',value:'',operator:'exact'}])}>Add evidence condition</button></details>
      <details><summary>Measured evidence ({criteria.numeric_filters.length})</summary>
        <p>Choose matching units and periods. Use context or a capability to distinguish latency, cost, scale or improvement metrics.</p>
        {criteria.numeric_filters.map((condition,index) => {
          const change = (key: keyof NumericCondition,value: string | null) => update('numeric_filters',criteria.numeric_filters.map((row,i) => i === index ? { ...row,[key]:value } : row))
          return <fieldset key={index}><legend>Measurement {index+1}</legend><div className="evidence-fields">
            <label>Unit<select value={condition.unit} onChange={e => change('unit',e.target.value)}>
              {['events','requests','transactions','users','records','tokens','images','gpus','nodes','services','milliseconds','GB','TB','percent','samples','parameters','minutes','hours','USD'].map(unit => <option key={unit}>{unit}</option>)}</select></label>
            <label>Period<select value={condition.period} onChange={e => change('period',e.target.value)}>
              {['','second','day','month','hour','week','year'].map(period => <option key={period} value={period}>{period || 'No time period'}</option>)}</select></label>
            {(['minimum','maximum'] as const).map(key => <label key={key}>{readable(key)}<input type="number" min="0" step="any"
              value={condition[key] ?? ''} onChange={e => change(key,e.target.value || null)} /></label>)}
            <label>Context contains<input value={condition.context} onChange={e => change('context',e.target.value)} /></label>
            <label>Capability<select value={condition.signal} onChange={e => change('signal',e.target.value)}><option value="">Any relevant capability</option>
              {catalog.map(signal => <option key={signal.key} value={signal.key}>{signal.label} ({readable(signal.domain)})</option>)}</select></label>
          </div><button type="button" onClick={() => update('numeric_filters',criteria.numeric_filters.filter((_,i) => i !== index))}>Remove measurement {index+1}</button></fieldset>
        })}
        <button type="button" disabled={criteria.numeric_filters.length >= 12} onClick={() => update('numeric_filters',[
          ...criteria.numeric_filters,{unit:'requests',period:'second',minimum:null,maximum:null,signal:'',context:''}
        ])}>Add numeric condition</button>
      </details>
      <div className="evidence-signals">{catalog.filter(s => s.domain === 'universal').map(s =>
          <label key={s.key}><input type="checkbox" checked={criteria.signals.includes(s.key)} onChange={e => {
            setCriteria({ ...criteria, signals: e.target.checked ? [...criteria.signals,s.key] : criteria.signals.filter(k => k !== s.key) }); setFiltersDirty(true)
          }} />{s.label} <small>({readable(s.domain)})</small></label>)}</div>
      </section></details>
      <details className="search-filter-group" open={!renderCandidate}><summary>Domain-specific evidence</summary><section aria-label="Domain-Specific Engineering Filters"><div className="evidence-fields">
        <label>Engineering domain<select value={criteria.domain} onChange={e => update('domain', e.target.value)}>
          <option value="">Any domain</option>{['backend','frontend','mobile','ai_ml','data_science','devops_sre'].map(d =>
            <option key={d} value={d}>{readable(d)}</option>)}</select></label>
      </div>
      <div className="evidence-signals">{catalog.filter(s => s.domain !== 'universal' && (!criteria.domain || s.domain === criteria.domain || criteria.signals.includes(s.key))).map(s =>
          <label key={s.key}><input type="checkbox" checked={criteria.signals.includes(s.key)} onChange={e => {
            setCriteria({ ...criteria, signals: e.target.checked ? [...criteria.signals,s.key] : criteria.signals.filter(k => k !== s.key) }); setFiltersDirty(true)
          }} />{s.label} <small>({readable(s.domain)})</small></label>)}</div>
      </section></details>
      <p>Experience and numeric thresholds are strict. Missing evidence appears separately for verification.</p>
      <button className="primary" disabled={busy}>{busy ? 'Updating…' : 'Apply filters'}</button>
    </form></details>}
    {renderCandidate && criteria && referenceFiltersOpen && <aside className="reference-filter-panel" aria-label="Filter results" onKeyDown={event=>{if(event.key==='Escape'){event.stopPropagation();setReferenceFiltersOpen(false);document.querySelector<HTMLButtonElement>('.results-toolbar [aria-label="Refine"]')?.focus({preventScroll:true})}}}>
      <div className="reference-filter-header"><h2>Filter results</h2><button type="button" aria-label="Close filters" title="Close filters" onClick={() => {setReferenceFiltersOpen(false);document.querySelector<HTMLButtonElement>('.results-toolbar [aria-label="Refine"]')?.focus({preventScroll:true})}}><X size={18} aria-hidden="true"/></button></div><form onSubmit={e => { e.preventDefault(); void run() }}>
      <fieldset><legend>Find in resume</legend><input aria-label="Find in resume" placeholder="Enter keywords separated by commas" value={criteria.required_skills.join(', ')} onChange={e => update('required_skills', e.target.value.split(',').map(s => s.trim()).filter(Boolean))} /><div className="reference-radio"><label><input type="radio" name="keyword-mode" checked={keywordMode==='any'} onChange={() => {setKeywordMode('any')}} />Match any</label><label><input type="radio" name="keyword-mode" checked={keywordMode==='all'} onChange={() => setKeywordMode('all')} />Match all</label></div><small>Matches recorded skills.</small></fieldset>
      <fieldset><legend>Work experience</legend><div className="reference-pair">{(['min_experience','max_experience'] as const).map((key,i) => <select aria-label={i ? 'Maximum years' : 'Minimum years'} key={key} value={criteria[key] == null ? '' : Number(criteria[key])} onChange={e => update(key,e.target.value || null)}><option value="">{i ? 'Max' : 'Min'}</option>{experienceOptions(criteria[key]).map(n => <option key={n} value={n}>{n} years</option>)}</select>)}</div></fieldset>
      <fieldset><legend>Current salary</legend><div className="reference-pair"><input type="number" min="0" aria-label="Maximum current salary" placeholder="Max LPA" value={criteria.max_current_salary_lpa ?? ''} onChange={e => update('max_current_salary_lpa',e.target.value || null)} /></div></fieldset>
      <fieldset><legend>Current locations</legend><input placeholder="e.g. Bengaluru, Remote, South India" aria-label="Current location" value={criteria.location} onChange={e => update('location',e.target.value)} /></fieldset>
      <fieldset><legend>Notice period</legend><select aria-label="Maximum notice period" value={criteria.notice_period_days ?? ''} onChange={e => update('notice_period_days',e.target.value ? Number(e.target.value) : null)}><option value="">All</option>{[0,15,30,60,90].map(n => <option key={n} value={n}>{n===0 ? 'Immediate' : `Within ${n} days`}</option>)}</select></fieldset>
      <fieldset><legend>Industries worked in</legend><input aria-label="Industry" placeholder="Select industries" value={criteria.industry} onChange={e => update('industry',e.target.value)} /></fieldset>
      <button type="button" onClick={() => { setReferenceFiltersOpen(false); setAdvancedFiltersOpen(true) }}>More filters</button>
      <footer><b>{results ? results.results.length + results.requires_verification.length : 0} results</b><button type="button" onClick={() => setReferenceFiltersOpen(false)}>Cancel</button><button className="primary" disabled={busy}>Apply</button></footer>
      </form></aside>}
    {criteria && renderCandidate && <div ref={filterChipRef} className="search-active-chips" aria-label="Selected search refinements">{criteria.required_skills.map(skill=><button type="button" key={skill} aria-label={`Remove skill ${skill}`} onClick={()=>update('required_skills',criteria.required_skills.filter(s=>s!==skill))}>{skill} ×</button>)}{(['min_experience','max_experience','location','notice_period_days','max_current_salary_lpa','industry'] as const).filter(key=>criteria[key]!==null&&criteria[key]!=='').map(key=><button type="button" key={key} aria-label={`Remove ${readable(key)}`} onClick={()=>update(key,['location','industry'].includes(key)?'':null)}>{readable(key)}: {String(criteria[key])} ×</button>)}{filtersDirty&&<button type="button" className="primary" disabled={busy} onClick={()=>void run()}>Apply refinements</button>}</div>}
    {filtersDirty && <p role="status">Filters changed. Apply them to update the candidate list.</p>}
    {error && criteria && interpretation?.ready && <button type="button" onClick={() => void run()}>Retry search</button>}
    {rankingStale && <p role="status">Evidence changed. Run evidence search again to refresh the candidate ordering.</p>}
    {results && filteredResults && <>
      {renderToolbar?.(filteredResults.results.length+filteredResults.requires_verification.length,()=>{
        setAdvancedFiltersOpen(false);setReferenceFiltersOpen(value => !value)
      },<select aria-label="Quick result filter" disabled={busy} value={stageFilter} onChange={e=>{const stage=e.target.value;setStageFilter(stage);if(lastExecuted.current)recordExecution({...lastExecuted.current,stage_filter:stage})}}><option value="">All</option><option value="viewed">Viewed</option><option value="unviewed">Not viewed</option>{[['sourced','Sourced'],['shortlisted','Shortlisted'],['contacted','Contacted'],['non_relevant','Not Relevant']].map(([stage,label])=><option key={stage} value={stage}>{label}</option>)}</select>)}

      {([['Confirmed matches',filteredResults.results],['Evidence to verify',filteredResults.requires_verification]] as const).map(([heading,rows]) =>
        rows.length > 0 && <section className={renderCandidate ? "candidate-result-grid" : undefined} key={heading}>{heading !== 'Evidence to verify' && <h2 className={sourceRole?"role-search-result-heading":undefined}>{heading}</h2>}
          {rows.slice(0,visibleCount).map(row => <article className={renderCandidate ? "candidate-with-evidence" : "evidence-result"} key={row.candidate.id}>
            {(sourceRole||contextRole)&&heading==='Confirmed matches'&&<span className="role-suitability-status">Confirmed match</span>}
            {row.profile && renderCandidate ? renderCandidate(row.profile) : <>
            <h3>{row.candidate.name}</h3>{row.candidate.current_company && <p>{row.candidate.current_company}</p>}<p>{row.candidate.headline} · {row.candidate.experience === null ? 'Experience not established' : `${row.candidate.experience} years`} · {row.candidate.location}</p>
            {row.candidate.skills && row.candidate.skills.length>0 && <div className="skill-list">{row.candidate.skills.slice(0,8).map(skill => <span key={skill}>{skill}</span>)}</div>}
            <p>{row.reasons[0] || (row.assertions.length ? 'Engineering findings are available for review.' : 'Engineering evidence has not been established yet. Review the existing profile.')}</p>
            </>}
            {(!renderCandidate||sourceRole||contextRole)&&<details className="candidate-evidence-summary"><summary>Why this candidate?</summary>
            <details className="ranking-breakdown"><summary>Match details</summary>
              <p>{row.ranking.explanation}</p>
              {row.ranking.role_relevance && <p>Role relevance: {readable(row.ranking.role_relevance.state)} — {row.ranking.role_relevance.explanation}</p>}
              {row.ranking.technical_transferability && <p>Technical transferability: {readable(row.ranking.technical_transferability.state)} — {row.ranking.technical_transferability.explanation}</p>}
              <p>{row.ranking.known_factors} of {row.ranking.total_factors} ranking factors have evidence.</p>
              <div className="evidence-fields">{Object.entries(row.ranking.factors).map(([key,factor]) =>
                <article className="ranking-factor" key={key}><h4>{factor.name}</h4><strong>{factor.label}</strong>
                  {factor.verification && <p>{readable(factor.verification)}</p>}<p>{factor.explanation}</p>
                  {factor.assertion_ids.length > 0 && <details><summary>Supporting findings</summary>
                    {factor.assertion_ids.map(id => { const a = [...row.assertions,...(row.semantic_matches || [])].find(a => a.id === id)
                      return a ? <div key={id}><p>{a.finding}</p>{a.evidence.map(e => <blockquote key={e.id}>{e.quote}</blockquote>)}</div> : null })}
                  </details>}
                </article>)}</div>
            </details>
            {row.ranking.preferences && row.ranking.preferences.groups.length>0 && <section aria-label="Preference fit"><h4>Preferences and acceptable alternatives</h4>
              <p>{row.ranking.preferences.explanation}</p><ul>{row.ranking.preferences.groups.map((group,index) =>
                <li key={index}>{group.label}: {group.explanation}</li>)}</ul>
            </section>}
            {row.semantic_matches && row.semantic_matches.length > 0 && <section aria-label="Related problem evidence"><h4>Related problems solved</h4>
              {row.semantic_matches.map(a => <details key={a.id}><summary>{a.finding} — {readable(a.status)}</summary>
                <p>{readable(a.origin)} · {readable(a.status)} · Related meaning; assess the actual evidence.</p><p>Demonstrated: {a.demonstrated_on || 'Unknown'} · Last established: {a.last_established_at || 'Unknown'}</p>
              {a.evidence.map(e => <blockquote key={e.id}>{e.quote}<small>Source {e.source_id ?? 'unknown'} · {e.title || e.kind || 'Original evidence'}</small></blockquote>)}</details>)}
            </section>}
            <ul>{row.assertions.filter((a, i, all) => all.findIndex(b => b.finding === a.finding) === i).slice(0, 3).map(a => <li key={a.id}><p>{a.finding}</p><small>{readable(a.origin)} · {readable(a.status)} · Work demonstrated: {a.demonstrated_on || 'Unknown'} · Last established: {a.last_established_at || 'Unknown'}</small>{a.evidence.map(e=><blockquote key={e.id}>{e.quote}<small>Source {e.source_id ?? 'unknown'} · {e.title || e.kind || 'Original evidence'}</small></blockquote>)}</li>)}</ul>
            <p>Open the profile to inspect all source records and assess findings.</p>
            {row.reasons.map(reason => <p key={reason}>{reason}</p>)}
            {row.missing.length > 0 && <><h4>Needs verification</h4><p>Review these gaps with the candidate and record their explanation in the profile. Missing evidence does not establish lack of ability.</p><ul>{row.missing.map(m => <li key={m}>{m}</li>)}</ul></>}
            <button type="button" onClick={() => onOpenProfile ? onOpenProfile(row.candidate.id) : setCandidateId(row.candidate.id)}>View evidence</button>
            </details>}
            {!renderCandidate && onOpenProfile && <button type="button" onClick={() => onOpenProfile(row.candidate.id)}>View candidate profile</button>}
          </article>)}{rows.length>visibleCount && <button type="button" onClick={() => setVisibleCount(value => value+20)}>Show more candidates ({rows.length-visibleCount} remaining)</button>}</section>)}
      {results.results.length+results.requires_verification.length===0 && <div className="search-no-results"><h3>A fresh angle could find the right person</h3><p>No candidates match these conditions. Try fewer constraints or open Refine to adjust your search. Candidates with missing evidence remain separate from confirmed matches.</p></div>}
      {candidateId !== null && <section className="evidence-detail"><button onClick={() => setCandidateId(null)}>Close candidate evidence</button>
        <EngineeringIntelligence key={candidateId} initialCandidateId={candidateId} onEvidenceChanged={() => setRankingStale(true)} /></section>}
    </>}
  </section>
}


const ruleFields = ['skill','signal','domain','location','work_preference','role','employment_type','company','education','min_experience','max_experience','experience','max_salary_lpa','min_salary_lpa','notice_period_days','ownership','production_depth','evidence']
function RuleEditor({rule,change}:{rule:Rule;change:(rule:Rule)=>void}) {
  return <div className="evidence-fields"><label>Condition field<select aria-label="Condition field" value={rule.field} onChange={e => change({...rule,field:e.target.value})}>
    {ruleFields.map(field => <option key={field} value={field}>{({min_experience:'Minimum total experience',max_experience:'Maximum total experience',experience:'Total experience range (5-8)'} as Record<string,string>)[field] || field.replaceAll('_',' ')}</option>)}</select></label>
    <label>Condition value<input aria-label="Condition value" required value={String(rule.value)} onChange={e => change({...rule,value:e.target.value})} /></label></div>
}
function Clarification({question,busy,answer}:{question:Question;busy:boolean;answer:(choice:string,rule?:Rule)=>Promise<void>}) {
  const [choice,setChoice]=useState('')
  const [rule,setRule]=useState<Rule>({field:question.kind==='experience_conflict' ? 'experience' : 'skill',value:''})
  const mapping=choice==='mandatory'||choice==='preference'||choice==='correct_range'
  return <article className="evidence-result"><h4>{question.text}</h4>
    <label>How should ENTER apply it?<select aria-label="Clarification choice" value={choice} onChange={e => setChoice(e.target.value)}>
      <option value="">Choose an interpretation</option>{question.choices.map(c => <option key={c.value} value={c.value}>{c.label}</option>)}</select></label>
    {mapping && <RuleEditor rule={rule} change={setRule} />}
    <button type="button" disabled={busy || !choice || (mapping && !rule.value.trim())} onClick={() => void answer(choice,mapping ? rule : undefined)}>Apply clarification</button>
  </article>
}
function RequirementEditor({criteria:c,setCriteria}:{criteria:Criteria;setCriteria:(c:Criteria)=>void}) {
  return <details open><summary>Mandatory alternatives, preferences and exclusions</summary>
    <p>Existing hiring and engineering filters below are mandatory. Each alternative group requires at least one option. Preferences influence ordering without excluding candidates.</p>
    {c.required_any.map((group,index) => <fieldset key={index}><legend>Mandatory: {group.label}</legend>
      {group.options.map((rule,i) => <RuleEditor key={i} rule={rule} change={next => setCriteria({...c,required_any:c.required_any.map((g,j) => j===index ? {...g,options:g.options.map((r,k) => k===i ? next:r)}:g)})} />)}
      <button type="button" onClick={() => setCriteria({...c,required_any:c.required_any.map((g,j) => j===index ? {...g,options:[...g.options,{field:'skill',value:''}]}:g)})}>Add acceptable option</button>
      <button type="button" onClick={() => setCriteria({...c,preferences:[...c.preferences,{preferred:group.options[0],alternatives:group.options.slice(1),label:group.label}],required_any:c.required_any.filter((_,j) => j!==index)})}>Make this group optional</button>
      <button type="button" onClick={() => setCriteria({...c,required_any:c.required_any.filter((_,j) => j!==index)})}>Remove mandatory group</button>
    </fieldset>)}
    {c.preferences.map((group,index) => <fieldset key={index}><legend>Preference: {group.label}</legend>
      {group.preferred && <RuleEditor rule={group.preferred} change={next => setCriteria({...c,preferences:c.preferences.map((g,j) => j===index ? {...g,preferred:next}:g)})} />}
      {group.alternatives.map((rule,i) => <RuleEditor key={i} rule={rule} change={next => setCriteria({...c,preferences:c.preferences.map((g,j) => j===index ? {...g,alternatives:g.alternatives.map((r,k) => k===i ? next:r)}:g)})} />)}
      <button type="button" onClick={() => setCriteria({...c,required_any:[...c.required_any,{options:[...(group.preferred ? [group.preferred]:[]),...group.alternatives],label:group.label}],preferences:c.preferences.filter((_,j) => j!==index)})}>Make this group mandatory</button>
      <button type="button" onClick={() => setCriteria({...c,preferences:c.preferences.filter((_,j) => j!==index)})}>Remove preference</button>
    </fieldset>)}
    {c.excluded.map((rule,index) => <fieldset key={index}><legend>Exclude recorded matches</legend>
      <RuleEditor rule={rule} change={next => setCriteria({...c,excluded:c.excluded.map((r,j) => j===index ? next:r)})} />
      <button type="button" onClick={() => setCriteria({...c,excluded:c.excluded.filter((_,j) => j!==index)})}>Remove exclusion</button></fieldset>)}
    <button type="button" onClick={() => setCriteria({...c,required_any:[...c.required_any,{options:[{field:'skill',value:''}],label:'Recruiter requirement'}]})}>Add mandatory condition</button>
    <button type="button" onClick={() => setCriteria({...c,preferences:[...c.preferences,{preferred:{field:'skill',value:''},alternatives:[],label:'Recruiter preference'}]})}>Add ranking preference</button>
  </details>
}

function ConditionSummary({ criteria, catalog }: { criteria: Criteria; catalog: Signal[] }) {
  const labels: Record<string, string> = { required_skills: 'Required skills', domain: 'Engineering domain', signals: 'Required capabilities', min_experience: 'Minimum experience (years)', max_experience: 'Maximum experience (years)', min_events_per_day: 'Minimum events/day', recent_months: 'Recent work within months', preferred: 'Preferred technology', alternative: 'Acceptable alternatives', personal_only: 'Explicit individual contribution required' }
  const values = Object.entries(criteria).filter(([key, value]) => !['required_any', 'preferences', 'excluded'].includes(key) && value !== null && value !== '' && value !== false && (!Array.isArray(value) || value.length > 0))
  const rule = (r: Rule) => `${readable(r.field)}: ${r.value}`
  return <section className="interpreted-condition-summary" aria-label="Interpreted conditions summary"><h3>Search conditions at a glance</h3><p>Review and edit below before applying. Required conditions stay strict; preferences affect ordering.</p><ul>
    {values.map(([key, value]) => <li key={key}><strong>{labels[key] || readable(key)}: </strong>{Array.isArray(value) ? value.map(item => typeof item === 'string' ? catalog.find(s => s.key === item)?.label || readable(item) : Object.entries(item).filter(([,v]) => v !== null && v !== '').map(([k,v]) => `${readable(k)}: ${v}`).join(', ')).join('; ') : value === true ? 'Yes' : readable(String(value))}</li>)}
    {criteria.required_any.map((g,i) => <li key={`required-${i}`}><strong>Required — at least one: </strong>{g.options.map(rule).join(' OR ')}</li>)}
    {criteria.preferences.map((g,i) => <li key={`preferred-${i}`}><strong>Preference: </strong>{g.preferred && rule(g.preferred)}{g.alternatives.length > 0 && `; alternatives: ${g.alternatives.map(rule).join(' OR ')}`}</li>)}
    {criteria.excluded.map((r,i) => <li key={`excluded-${i}`}><strong>Exclude recorded matches: </strong>{rule(r)}</li>)}
  </ul></section>
}
