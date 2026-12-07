import { useLayoutEffect, useRef, type HTMLAttributes } from 'react'

type Position = { x: number; y: number; width: number; height: number; opacity: number }
const keys = ['x', 'y', 'width', 'height', 'opacity'] as const

/** Retain position and velocity when navigation interrupts a spring. */
export default function GrowthMotion({ target, canvas, reduced, speed = 1, cornerRadius = 24, ...props }: HTMLAttributes<HTMLDivElement> & {
  target: Position; canvas: { width: number; height: number }; reduced: boolean; speed?: number; cornerRadius?: number
}) {
  const element = useRef<HTMLDivElement>(null)
  const position = useRef<Position | null>(null)
  const velocity = useRef<Position>({ x: 0, y: 0, width: 0, height: 0, opacity: 0 })
  const previousCanvas = useRef(canvas)
  const { x, y, width, height, opacity } = target
  const canvasWidth = canvas.width
  const canvasHeight = canvas.height
  useLayoutEffect(() => {
    const node = element.current
    if (!node) return
    const goal = { x, y, width, height, opacity }
    const paint = () => {
      const p = position.current!
      // Keep artwork and typography on a fixed canvas; animate only its visible crop.
      // This avoids layout work and image recropping on every animation frame.
      node.style.width = `${canvasWidth}px`
      node.style.height = `${canvasHeight}px`
      node.style.transform = `translate3d(${p.x + p.width / 2 - canvasWidth / 2}px,${p.y + p.height / 2 - canvasHeight / 2}px,0)`
      node.style.clipPath = `inset(${Math.max(0, (canvasHeight - p.height) / 2)}px ${Math.max(0, (canvasWidth - p.width) / 2)}px round ${cornerRadius}px)`
      node.style.opacity = `${Math.max(0, Math.min(1, p.opacity))}`
    }
    const resized = previousCanvas.current.width !== canvasWidth || previousCanvas.current.height !== canvasHeight
    previousCanvas.current = { width: canvasWidth, height: canvasHeight }
    if (!position.current || reduced || resized) {
      position.current = { ...goal }
      velocity.current = { x: 0, y: 0, width: 0, height: 0, opacity: 0 }
      paint()
      return
    }
    let frame = 0
    let last = performance.now()
    const tick = (now: number) => {
      let remaining = Math.min((now - last) / 1000, .05)
      last = now
      while (remaining > 0) {
        const dt = Math.min(remaining, 1 / 120)
        for (const key of keys) {
          const p = position.current!
          velocity.current[key] += ((goal[key] - p[key]) * 500 * speed * speed - velocity.current[key] * 45 * speed) * dt
          p[key] += velocity.current[key] * dt
        }
        remaining -= dt
      }
      if (keys.every(key => Math.abs(goal[key] - position.current![key]) < .005 && Math.abs(velocity.current[key]) < .01)) {
        position.current = { ...goal }
        paint()
      } else {
        paint()
        frame = requestAnimationFrame(tick)
      }
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [x, y, width, height, opacity, canvasWidth, canvasHeight, reduced, speed, cornerRadius])
  return <div ref={element} {...props} />
}
