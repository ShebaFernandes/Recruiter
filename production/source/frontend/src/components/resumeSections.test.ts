import {expect,it} from 'vitest'
import {splitResumeSections,joinResumeSections} from './resumeSections'
it('structures explicit sections without dropping unknown content or inventing facts',()=>{
 const text='Alex Example\nalex@example.invalid\nSummary\nBuilt backend services.\nSkills\nPython\nEducation\nExample College 2020\nUnusual original information\nKept verbatim.'
 const sections=splitResumeSections(text)
 expect(sections.map(item=>item.heading)).toEqual(['','Summary','Skills','Education'])
 expect(joinResumeSections(sections)).toBe(text)
 expect(sections[3].content).toContain('Unusual original information')
})
