type PublicRole={id:string;active?:boolean;published?:boolean;closed?:boolean;confidential?:boolean;expires_at?:string}
export function isPublicActiveRole(role:PublicRole,now=Date.now()){
 if(role.active===false||role.published===false||role.closed===true||role.confidential===true)return false
 if(role.expires_at){const expires=Date.parse(role.expires_at);if(!Number.isFinite(expires)||expires<=now)return false}
 return true
}
export function matchesCareerDirection(role:{title:string;description:string;career_directions?:string[]},direction:string){
 if(!direction)return true
 if(role.career_directions)return role.career_directions.includes(direction)
 const text=`${role.title} ${role.description}`
 if(direction==='zero')return /founding|from the ground up|early.stage|0[→-]1/i.test(text)
 if(direction==='lead')return /engineering manager|director|head of|vp |chief|team lead/i.test(role.title)||/lead a team|people management|manage a team|build and lead.*team/i.test(role.description)
 if(direction==='ai')return /deep learning|machine learning|AI.*research|model training|foundation model|LLM evaluation|fine.tun/i.test(text)
 return direction==='scale'&&/growth|scale a|at scale|scaling|high.scale|high.volume|consumer scale/i.test(text)
}
