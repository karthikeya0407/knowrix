import { useEffect, useRef } from 'react'

/** The page's backdrop: a faint dot grid like notepaper, and a warm "reading lamp" that follows
 * the mouse and brings the grid out beneath it. Purely decorative and behind everything; with
 * reduced motion or a touch screen the lamp rests in one place. */
export function Backdrop() {
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const element = ref.current
    if (!element || typeof window.matchMedia !== 'function') return
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    const mouse = window.matchMedia('(pointer: fine)').matches
    if (still || !mouse) return

    let x = window.innerWidth * 0.72
    let y = window.innerHeight * 0.22
    let targetX = x
    let targetY = y
    let frame = 0

    // Ease towards the pointer so the light trails it softly instead of jumping.
    const tick = () => {
      x += (targetX - x) * 0.14
      y += (targetY - y) * 0.14
      element.style.setProperty('--lamp-x', `${x.toFixed(1)}px`)
      element.style.setProperty('--lamp-y', `${y.toFixed(1)}px`)
      frame = Math.abs(targetX - x) + Math.abs(targetY - y) > 0.5 ? requestAnimationFrame(tick) : 0
    }
    const move = (event: PointerEvent) => {
      if (event.pointerType !== 'mouse') return
      targetX = event.clientX
      targetY = event.clientY
      element.dataset.lit = 'true'
      if (!frame) frame = requestAnimationFrame(tick)
    }
    const leave = () => {
      delete element.dataset.lit
    }

    window.addEventListener('pointermove', move, { passive: true })
    document.documentElement.addEventListener('pointerleave', leave)
    window.addEventListener('blur', leave)
    return () => {
      window.removeEventListener('pointermove', move)
      document.documentElement.removeEventListener('pointerleave', leave)
      window.removeEventListener('blur', leave)
      cancelAnimationFrame(frame)
    }
  }, [])

  return <div ref={ref} aria-hidden="true" className="backdrop" />
}
