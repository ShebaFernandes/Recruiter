import {describe,it,expect} from 'vitest'
import {opportunityTracks,specialtiesForTrack,matchesOpportunityTrack,matchesOpportunitySpecialty} from './opportunityTracks'
const role=(title:string, category='Engineering',skills:string[]=[])=>({id:title.toLowerCase(),title,category,skills})
describe('Opportunity tracks from the approved chart',()=>{
 it('exposes all six tracks and every chart subheading',()=>{
  expect(opportunityTracks).toHaveLength(6)
  expect(opportunityTracks.map(t=>specialtiesForTrack(t).length)).toEqual([9,10,6,10,6,9])
  expect(specialtiesForTrack('unknown')).toEqual([])
 })
 it('includes the published DevOps architect in DevOps/SRE',()=>{
  expect(matchesOpportunitySpecialty(role('DevOps Architect'),'Engineering','DevOps/SRE')).toBe(true)
 })
 it('puts AI full-stack ICs in both relevant tracks and document AI, not leadership',()=>{
  const r=role('AI Full-Stack Architect','AI & ML',['Document AI','Python'])
  expect(matchesOpportunityTrack(r,'Engineering')).toBe(true)
  expect(matchesOpportunitySpecialty(r,'Engineering','Full Stack')).toBe(true)
  expect(matchesOpportunitySpecialty(r,'AI & ML','OCR/Document AI Engineer')).toBe(true)
  expect(matchesOpportunityTrack(r,'Leadership')).toBe(false)
 })
 it('keeps Head of AI in functional leadership rather than IC engineer filters',()=>{
  const r=role('Head of AI','Leadership',['Document AI'])
  expect(matchesOpportunitySpecialty(r,'Leadership','Functional Heads')).toBe(true)
  expect(matchesOpportunitySpecialty(r,'AI & ML','OCR/Document AI Engineer')).toBe(false)
 })
 it('does not mistake SDE for SDET, and preserves explicit backend mapping',()=>{
  expect(matchesOpportunitySpecialty(role('Software Development Engineer II'),'Engineering','QA/SDET')).toBe(false)
  expect(matchesOpportunitySpecialty({...role('Software Development Engineer II'),id:'backend-engineer-python-distributed-systems'},'Engineering','Backend')).toBe(true)
  expect(matchesOpportunitySpecialty(role('Senior SDET'),'Engineering','QA/SDET')).toBe(true)
 })
 it('separates data science from engineering data and recognises AI evals',()=>{
  expect(matchesOpportunitySpecialty(role('Lead Data Scientist'),'AI & ML','Data Scientist')).toBe(true)
  expect(matchesOpportunitySpecialty(role('Data Engineer'),'Engineering','Data')).toBe(true)
  expect(matchesOpportunitySpecialty(role('AI Evaluation Engineer','AI & ML'),'AI & ML','AI Evals Engineer')).toBe(true)
 })
 it('supports founding AI engineers in their relevant technical and founding filters',()=>{
  const r=role('Founding AI Evals Engineer','Founding')
  expect(matchesOpportunitySpecialty(r,'Founding & 0→1','Founding AI/ML Engineer')).toBe(true)
  expect(matchesOpportunitySpecialty(r,'AI & ML','AI Evals Engineer')).toBe(true)
 })
 it('distinguishes business functions and company secretaries from customer success',()=>{
  expect(matchesOpportunitySpecialty(role('Customer Success Manager','Business & GTM'),'Business & GTM','Customer Success')).toBe(true)
  expect(matchesOpportunitySpecialty(role('Customer Success Manager','Business & GTM'),'Business & GTM','CS')).toBe(false)
  expect(matchesOpportunitySpecialty(role('Company Secretary','Business & GTM'),'Business & GTM','CS')).toBe(true)
  expect(matchesOpportunitySpecialty(role('Chartered Accountant','Business & GTM'),'Business & GTM','CA')).toBe(true)
 })
 it('keeps product and engineering seniorities correctly scoped',()=>{
  expect(matchesOpportunitySpecialty(role('AI Product Manager','Product'),'Product & Design','AI Product Manager')).toBe(true)
  expect(matchesOpportunitySpecialty(role('Senior Engineering Manager','Leadership'),'Leadership','Senior EM')).toBe(true)
  expect(matchesOpportunitySpecialty(role('Lead Product Manager','Product'),'Product & Design','Product Lead')).toBe(true)
 })
})

describe('Reviewed published role assignments',()=>{
 it('places technical PM and functional leadership under the appropriate chart subheadings',()=>{
  expect(matchesOpportunitySpecialty({id:'product-manager-internal-tools-ai-platform',title:'Product Manager — Internal Tools & AI Platform'},'Product & Design','Technical PM')).toBe(true)
  expect(matchesOpportunitySpecialty({id:'ml-lead-signal-processing-edge-ml',title:'Machine Learning Lead'},'Leadership','Functional Heads')).toBe(true)
  expect(matchesOpportunitySpecialty({id:'enterprise-sales-leader',title:'Enterprise Sales Leader'},'Leadership','Business Leader')).toBe(true)
 })
 it('keeps executive AI leadership out of individual-contributor engineering filters',()=>{
  const head={id:'head-of-ai-document-legal-ai',title:'Head of AI',skills:['Document AI']}
  expect(matchesOpportunitySpecialty(head,'Leadership','Functional Heads')).toBe(true)
  expect(matchesOpportunityTrack(head,'Engineering')).toBe(false)
  expect(matchesOpportunityTrack(head,'AI & ML')).toBe(false)
 })
 it('does not populate empty subcategories using unrelated skills or descriptions',()=>{
  const r={id:'devops-architect',title:'DevOps Architect',skills:['Python','AWS','Observability'],description:'Partner with data and security teams'}
  expect(matchesOpportunitySpecialty(r,'Engineering','DevOps/SRE')).toBe(true)
  expect(matchesOpportunitySpecialty(r,'Engineering','Data')).toBe(false)
  expect(matchesOpportunitySpecialty(r,'Engineering','Security Engineer')).toBe(false)
 })
})
