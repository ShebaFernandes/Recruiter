import {useState} from 'react'

const cities = ['Bengaluru', 'Delhi/NCR', 'Mumbai', 'Hyderabad', 'Chennai', 'Pune', 'Kolkata']
/** One current city; preferred work locations remain separate profile data. */
export default function CurrentLocation({name, initial = ''}: {name: string; initial?: string}) {
  const [choice, setChoice] = useState(cities.includes(initial) ? initial : initial ? 'Other' : '')
  return <label className="current-location-field">Current location *
    <select aria-label="Current location" required name={choice === 'Other' ? undefined : name} value={choice} onChange={event => setChoice(event.target.value)}>
      <option value="" disabled>Choose one city</option>
      {cities.map(city => <option key={city}>{city}</option>)}<option>Other</option>
    </select>
    {choice === 'Other' && <input aria-label="Other current location" name={name} defaultValue={cities.includes(initial) ? '' : initial} required maxLength={120} pattern={'[^,;\\r\\n]+'} title="Enter one current city" placeholder="Enter your current city" autoComplete="address-level2" />}
  </label>
}
