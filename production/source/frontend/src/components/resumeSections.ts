export type ResumeSection={heading:string;content:string}
// Split only explicit headings, retaining original order and every non-heading line.
const headings=/^(?:professional summary|summary|profile|career objective|objective|skills|technical skills|professional skills|core competencies|work experience|professional experience|experience|employment history|employment|projects|personal projects|key projects|education|academic qualifications|certifications|certificates|achievements|awards|publications|languages|interests|volunteering|volunteer experience|professional links|links|references|additional information)\s*:?$/i
export function splitResumeSections(text:string):ResumeSection[]{
 const result:ResumeSection[]=[{heading:'',content:''}]
 for(const line of text.replaceAll('\r\n','\n').split('\n')){
  if(headings.test(line.trim()))result.push({heading:line.trim(),content:''})
  else result[result.length-1].content+=(result[result.length-1].content?'\n':'')+line
 }
 return result
}
export function joinResumeSections(sections:ResumeSection[]){return sections.map(section=>[section.heading,section.content].filter(Boolean).join('\n')).join('\n')}
