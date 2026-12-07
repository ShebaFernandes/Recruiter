import {History} from 'lucide-react'
import type {Project,Search} from '../types'
import './recruiter-recents.css'
export default function SidebarRecentSearches({searches,projects,status,projectsStatus=status,openSearch,openProject,showAll}:{searches:Search[];projects:Project[];openProject:(id:number)=>void;status:'loading'|'ready'|'error';projectsStatus?:'loading'|'ready'|'error';openSearch:(search:Search)=>void;showAll:()=>void}){
 const unique=searches.filter((search,index,rows)=>rows.findIndex(row=>row.query===search.query&&row.project===search.project)===index)
 return <div className="sidebar-recent-searches">
  <details className="sidebar-recents-expanded" open><summary data-open-recent-searches>Recent Searches</summary><section aria-label="Recent Searches">
   {status==='loading'?<p role="status">Loading searches…</p>:status==='error'?<p>Search history unavailable.</p>:unique.length?<ul>{unique.slice(0,6).map(search=><li key={search.id}><button type="button" title={search.query} onClick={()=>openSearch(search)}>{search.query}</button></li>)}</ul>:<p>Your searches will appear here automatically.</p>}
   {status==='ready'&&searches.length>6&&<button type="button" data-open-recent-searches onClick={showAll}>View all searches</button>}
  </section></details>
  <details className="sidebar-recents-expanded sidebar-projects" open><summary>Recent Projects</summary><section aria-label="Recent Projects">
   {projectsStatus==='loading'?<p role="status">Loading projects…</p>:projectsStatus==='error'?<p>Recent projects unavailable.</p>:projects.length?<ul>{projects.slice(0,3).map(project=><li key={project.id}><button type="button" title={project.name} onClick={()=>openProject(project.id)}>{project.name}{Number.isInteger(project.candidate_count)&&project.candidate_count>=0&&<small>{project.candidate_count} {project.candidate_count===1?'candidate':'candidates'} in project</small>}</button></li>)}</ul>:<p>Projects you can access will appear here.</p>}
  </section></details>
  <button type="button" className="sidebar-recents-shortcut" aria-label="Recent Searches" title="Recent Searches" onClick={showAll}><History/><span>Recent</span></button>
 </div>
}
