import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import {afterEach,beforeEach,expect,it,vi} from 'vitest'
import {intelligenceRequest} from '../api'
import {SearchTools} from './SearchTools'
vi.mock('../api',()=>({intelligenceRequest:vi.fn()}))
afterEach(cleanup)
beforeEach(()=>{vi.mocked(intelligenceRequest).mockReset()})
it('loads role recommendation criteria and passes the saved filters to search',async()=>{
 const criteria={required_skills:['Python'],min_experience:'4',location:'Bengaluru'}
 vi.mocked(intelligenceRequest).mockImplementation(async path=>path==='/positions/'?[{id:7,title:'Backend Engineer',status:'open',must_have_skills:['Python']}]:{query:'Backend Engineer',criteria} as never)
 const choose=vi.fn();render(<SearchTools query="" onRecommend={choose} ingest={vi.fn()}/> )
 fireEvent.click(screen.getByRole('button',{name:'Candidate Recommendations'}))
 await screen.findByRole('option',{name:'Backend Engineer'});fireEvent.change(screen.getByLabelText('Recommend for role'),{target:{value:'7'}})
 fireEvent.click(screen.getByRole('button',{name:'Find recommended candidates'}))
 await waitFor(()=>expect(choose).toHaveBeenCalledWith('Backend Engineer',{criteria,keyword_mode:'all',stage_filter:''}))
})
it('keeps sourcing external and preserves the source reference for manual intake',()=>{
 const ingest=vi.fn();render(<SearchTools query="Python Bengaluru" onRecommend={vi.fn()} ingest={ingest}/> )
 fireEvent.click(screen.getByRole('button',{name:'External Sourcing'}))
 expect(screen.getByRole('link',{name:'Search LinkedIn profiles'})).toHaveAttribute('href','https://www.google.com/search?q=site%3Alinkedin.com%2Fin%2F%20Python%20Bengaluru')
 expect(screen.getByRole('button',{name:'Record sourced candidate'})).toBeDisabled()
 fireEvent.change(screen.getByLabelText('Source profile URL or reference'),{target:{value:'https://github.com/synthetic-profile'}})
 fireEvent.click(screen.getByRole('button',{name:'Record sourced candidate'}))
 expect(ingest).toHaveBeenCalledWith('manual','https://github.com/synthetic-profile')
})
it('shows recommendation load errors without starting a search',async()=>{
 vi.mocked(intelligenceRequest).mockImplementation(async()=>{throw new Error('Roles unavailable')})
 const choose=vi.fn();render(<SearchTools query="" onRecommend={choose} ingest={vi.fn()}/> )
 fireEvent.click(screen.getByRole('button',{name:'Candidate Recommendations'}))
 expect(await screen.findByRole('alert')).toHaveTextContent('Roles unavailable')
 expect(screen.getByRole('button',{name:'Find recommended candidates'})).toBeDisabled();expect(choose).not.toHaveBeenCalled()
})
