import '@testing-library/jest-dom/vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Landing from '../Landing'
import CompanyLogoPreview from './CompanyLogoPreview'
import { previewCompanies } from './companies'

afterEach(cleanup)

describe('public company-logo marquee', () => {
  it('appears on the default landing page without preview opt-in', () => {
    window.history.replaceState({}, '', '/')
    render(<Landing choose={vi.fn()} />)
    expect(screen.getByRole('region', { name: 'Company logos' })).toBeVisible()
    expect(screen.getByRole('img', { name: 'Shiprocket' })).toBeVisible()
    expect(screen.getByRole('img', { name: 'WazirX' })).toBeVisible()
  })

  it('contains only verified usable artwork from the replacement list', () => {
    expect(previewCompanies.map(c => c.name)).toEqual([
      'Shiprocket', 'WazirX', 'CRED', 'Nanonets', 'CoinDCX', 'Navi', 'MPL',
      'Dream11', 'TrueFoundry', 'Kindred Group', 'Practo', 'Arintra', 'Orange Health',
      'Zepto', 'CoinSwitch', 'PagarBook', 'HackerEarth', 'JustAnswer', 'Mindtickle',
      'CommerceIQ', 'SatSure', 'SpiceJet', 'Signeasy', 'Locus', 'SpotOn', 'Parspec', 'SentiSum',
    ])
    expect(previewCompanies.every(c => c.source.startsWith('https://') && c.description && c.category)).toBe(true)
  })

  it('shows accessible logos without company-description popups', () => {
    render(<CompanyLogoPreview />)
    const logo = screen.getByRole('img', { name: 'Shiprocket' })
    fireEvent.click(logo)
    fireEvent.pointerEnter(logo)
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument()
    expect(screen.queryByText('E-commerce logistics')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Pause company logos' }))
    expect(screen.getByRole('button', { name: 'Resume company logos' })).toHaveAttribute('aria-pressed', 'true')
  })

  it('omits MobiKwik and retains the physical scroll speed', () => {
    const { container } = render(<CompanyLogoPreview />)
    expect(screen.queryByRole('img', { name: 'MobiKwik' })).not.toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'CRED' }).querySelector('img')).toHaveAttribute('data-treatment', 'silhouette')
    expect(container.querySelector('section')?.style.getPropertyValue('--company-loop-scale')).toBe('2.7')
  })
})
