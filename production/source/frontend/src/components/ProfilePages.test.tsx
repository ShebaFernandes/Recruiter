import '@testing-library/jest-dom/vitest'
import {cleanup,fireEvent,render,screen} from '@testing-library/react'
import {afterEach,expect,it} from 'vitest'
import {ProfilePages,ProfileText} from './ProfilePages'
afterEach(cleanup)
it('shows one page at a time and keeps long text fully reachable',()=>{
 const text='A'.repeat(280)+'B'.repeat(280)+'C'.repeat(20)
 render(<ProfileText text={text}/>);expect(screen.getByText('A'.repeat(280))).toBeVisible();fireEvent.click(screen.getByRole('button',{name:'Next text'}));expect(screen.getByText('B'.repeat(280))).toBeVisible();fireEvent.click(screen.getByRole('button',{name:'Next text'}));expect(screen.getByText('C'.repeat(20))).toBeVisible();expect(screen.getByRole('button',{name:'Next text'})).toBeDisabled();fireEvent.click(screen.getByRole('button',{name:'Previous text'}));expect(screen.getByText('B'.repeat(280))).toBeVisible()
})
it('respects unsaved-change protection when changing pages',()=>{
 render(<ProfilePages label="Overview" pages={[{title:'Profile',content:<p>Original page</p>},{title:'Career',content:<p>Career page</p>}]}/> )
 const guard=(event:Event)=>event.preventDefault();window.addEventListener('enter-recruiter-before-navigate',guard)
 fireEvent.click(screen.getByRole('button',{name:'Career'}));expect(screen.getByText('Original page')).toBeVisible();window.removeEventListener('enter-recruiter-before-navigate',guard);fireEvent.click(screen.getByRole('button',{name:'Career'}));expect(screen.getByText('Career page')).toBeVisible();expect(screen.queryByText('Original page')).toBeNull()
})
