import '@testing-library/jest-dom/vitest'
import {cleanup,fireEvent,render,screen} from '@testing-library/react'
import {afterEach,expect,it} from 'vitest'
import ApplicationSelect from './ApplicationSelect'
afterEach(cleanup)
it('supports keyboard selection, required form values, Escape and outside dismissal',()=>{
 const {container}=render(<form><ApplicationSelect name="city" label="City" value="" options={[{value:'Bengaluru',label:'Bengaluru'},{value:'Delhi/NCR',label:'Delhi/NCR'},{value:'Mumbai',label:'Mumbai'}]}/></form>)
 const form=container.querySelector('form')!,trigger=screen.getByRole('combobox',{name:'City'})
 expect(form.checkValidity()).toBe(false)
 fireEvent.keyDown(trigger,{key:'ArrowDown'})
 fireEvent.keyDown(trigger,{key:'End'})
 fireEvent.keyDown(trigger,{key:'Enter'})
 expect(trigger).toHaveTextContent('Mumbai')
 expect(new FormData(form).get('city')).toBe('Mumbai')
 expect(form.checkValidity()).toBe(true)
 fireEvent.click(trigger)
 fireEvent.keyDown(trigger,{key:'Escape'})
 expect(screen.queryByRole('listbox')).toBeNull()
 fireEvent.click(trigger)
 fireEvent.pointerDown(document.body)
 expect(screen.queryByRole('listbox')).toBeNull()
})
