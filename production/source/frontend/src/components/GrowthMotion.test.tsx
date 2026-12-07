import '@testing-library/jest-dom/vitest'
import { act, cleanup, render } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import GrowthMotion from './GrowthMotion'

afterEach(() => { cleanup(); vi.useRealTimers() })

it('keeps artwork dimensions fixed and retargets without a visual jump', () => {
  vi.useFakeTimers()
  const canvas = { width: 400, height: 480 }
  const full = { x: -200, y: -240, width: 400, height: 480, opacity: 1 }
  const preview = { x: 220, y: -170, width: 56, height: 340, opacity: 1 }
  const { getByTestId, rerender } = render(<GrowthMotion data-testid="slide" canvas={canvas} target={full} reduced={false} />)
  rerender(<GrowthMotion data-testid="slide" canvas={canvas} target={preview} reduced={false} />)
  act(() => vi.advanceTimersByTime(160))
  const slide = getByTestId('slide')
  expect(slide.style.width).toBe('400px')
  expect(slide.style.height).toBe('480px')
  const midway = slide.style.transform
  expect(midway).not.toBe('translate3d(-200px,-240px,0)')
  rerender(<GrowthMotion data-testid="slide" canvas={canvas} target={full} reduced={false} />)
  expect(slide.style.transform).toBe(midway)
  act(() => vi.advanceTimersByTime(2400))
  expect(slide.style.transform).toBe('translate3d(-200px,-240px,0)')
  expect(slide.style.clipPath).toBe('inset(0px 0px round 24px)')
})

it('snaps directly to the destination when reduced motion is enabled', () => {
  const { getByTestId } = render(<GrowthMotion data-testid="slide" canvas={{ width: 400, height: 480 }} target={{ x: 220, y: -170, width: 56, height: 340, opacity: 1 }} reduced />)
  expect(getByTestId('slide').style.transform).toBe('translate3d(48px,-240px,0)')
  expect(getByTestId('slide').style.clipPath).toBe('inset(70px 172px round 24px)')
})

it('fits a resized phone canvas immediately without travelling from desktop dimensions', () => {
  const { getByTestId, rerender } = render(<GrowthMotion data-testid="slide" canvas={{ width: 400, height: 480 }} target={{ x: -200, y: -240, width: 400, height: 480, opacity: 1 }} reduced={false} />)
  rerender(<GrowthMotion data-testid="slide" canvas={{ width: 288, height: 322 }} target={{ x: -144, y: -161, width: 288, height: 322, opacity: 1 }} reduced={false} />)
  expect(getByTestId('slide').style.width).toBe('288px')
  expect(getByTestId('slide').style.height).toBe('322px')
  expect(getByTestId('slide').style.transform).toBe('translate3d(-144px,-161px,0)')
})
