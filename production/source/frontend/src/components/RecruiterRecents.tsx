import type {Project,Search} from '../types'
import './recruiter-recents.css'

type Props={searches:Search[];projects:Project[];status:'loading'|'ready'|'error';openSearch:(search:Search)=>void;openProject:(id:number)=>void;showAllSearches?:()=>void;showSearches?:boolean}

/** Existing permission-scoped lists, in the recency order supplied by the server. */
export default function RecruiterRecents({searches,projects,status,openSearch,openProject,showAllSearches,showSearches=true}:Props){
 const recentSearches=searches.filter((search,index,rows)=>rows.findIndex(row=>row.query===search.query&&row.project===search.project)===index)
 return <section className={`recruiter-home-recents ${showSearches?'':'projects-only'}`} aria-label="Recent recruiter work">
  {showSearches&&<section aria-labelledby="recent-searches-title"><h2 id="recent-searches-title">Recent Searches</h2>
   {status==='loading'?<p role="status">Loading recent searches…</p>:status==='error'?<p>Recent searches are unavailable. Please refresh to retry.</p>:searches.length?<ul>{recentSearches.slice(0,3).map(search=><li key={search.id}><button type="button" onClick={()=>openSearch(search)}>{search.query}</button></li>)}</ul>:<p>Run a search and it will appear here automatically.</p>}
   {status==='ready'&&searches.length>3&&showAllSearches&&<button className="recents-view-all" type="button" data-open-recent-searches onClick={showAllSearches}>View all searches</button>}
  </section>}
  <section aria-labelledby="recent-projects-title"><h2 id="recent-projects-title">Recent Projects</h2>
   {status==='loading'?<p role="status">Loading recent projects…</p>:status==='error'?<p>Recent projects are unavailable. Please refresh to retry.</p>:projects.length?<ul>{projects.slice(0,3).map(project=><li key={project.id}><button type="button" onClick={()=>openProject(project.id)}><span>{project.name}</span>{Number.isInteger(project.candidate_count)&&project.candidate_count>=0&&<small>{project.candidate_count} {project.candidate_count===1?'candidate':'candidates'} in project</small>}</button></li>)}</ul>:<p>Projects you can access will appear here.</p>}
  </section>
 </section>
}
