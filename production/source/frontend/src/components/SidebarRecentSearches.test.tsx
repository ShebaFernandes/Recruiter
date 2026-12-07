import '@testing-library/jest-dom/vitest'
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react'
import {afterEach,expect,it,vi} from 'vitest'
import SidebarRecentSearches from './SidebarRecentSearches'
import type {Project,Search} from '../types'
afterEach(cleanup)
it('shows permitted projects below searches and reuses existing actions',()=>{
 const search={id:1,query:'Backend'} as Search,project={id:3,name:'Platform',candidate_count:2} as Project
 const openSearch=vi.fn(),openProject=vi.fn(),showAll=vi.fn()
 render(<SidebarRecentSearches searches={[search,{...search,id:2}]} projects={[project]} status="ready" openSearch={openSearch} openProject={openProject} showAll={showAll}/> )
 const searches=screen.getByRole('region',{name:'Recent Searches'}),projects=screen.getByRole('region',{name:'Recent Projects'})
 expect(searches.compareDocumentPosition(projects)&Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
 expect(within(searches).getAllByRole('button')).toHaveLength(1)
 fireEvent.click(within(searches).getByRole('button'));expect(openSearch).toHaveBeenCalledWith(search)
 fireEvent.click(within(projects).getByRole('button'));expect(openProject).toHaveBeenCalledWith(3)
 fireEvent.click(screen.getByRole('button',{name:'Recent Searches'}));expect(showAll).toHaveBeenCalledOnce()
 expect(screen.getByText('2 candidates in project')).toBeVisible()
})
it('hides stale records when lists cannot be loaded',()=>{
 render(<SidebarRecentSearches searches={[{id:1,query:'Private query'} as Search]} projects={[{id:3,name:'Private project'} as Project]} status="error" openSearch={vi.fn()} openProject={vi.fn()} showAll={vi.fn()}/> )
 expect(screen.queryByText('Private query')).toBeNull();expect(screen.queryByText('Private project')).toBeNull()
 expect(screen.getByText('Recent projects unavailable.')).toBeVisible()
})
