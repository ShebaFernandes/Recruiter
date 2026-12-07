import {useResource,useRefreshOnFocus} from './resources'
import type {Row} from './client'
import type {TaskPage} from './taskSupport'
/** Identity proof comes from server-filtered task scopes, never from equating user/profile IDs. */
export function useTaskIdentity(){
 const mine=useResource<TaskPage>('/recruiter/tasks/?scope=my&status=all'),created=useResource<TaskPage>('/recruiter/tasks/?scope=created&status=all'),viewer=useResource<Row>('/auth/me/')
 useRefreshOnFocus(mine.reload);useRefreshOnFocus(created.reload)
 const id=mine.data?.results[0]?.assignee_id||created.data?.results[0]?.owner_id
 return {ready:mine.data?.workflow?.ready===true||created.data?.workflow?.ready===true,id:typeof id==='number'?id:undefined,viewer:viewer.data,reload:()=>{mine.reload();created.reload()}}
}
