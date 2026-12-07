import type {ReactNode} from 'react'
import {CompanyDialog} from './CompanyDialog'
export function TaskDrawer({title,close,children,trackChanges=true}:{title:string;close:()=>void;children:ReactNode;trackChanges?:boolean}){return <div className="task-drawer-host"><CompanyDialog trackChanges={trackChanges} title={title} close={close}>{children}</CompanyDialog></div>}
