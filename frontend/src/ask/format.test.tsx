import { render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { formatted } from './Answer'
import { topicsFrom } from './topics'

describe('answer formatting', () => {
  it('turns list lines into bullets and **bold** into bold, dropping stray markers', () => {
    const { container } = render(<p>{formatted('Rules:\n- **Hotels:** five nights\n* Taxis **only')}</p>)
    expect(container.textContent).toBe('Rules:\n• Hotels: five nights\n• Taxis only')
    expect(container.querySelector('strong')?.textContent).toBe('Hotels:')
  })

  it('leaves a dash mid-line alone, and at a piece start only when it starts a line', () => {
    expect(formatted('a - b').join('')).toBe('a - b')
    expect(formatted('- x', false).join('')).toBe('- x')
  })
})

describe('topics from headings', () => {
  it('offers short headings once, in title case, skipping names, titles and the document title', () => {
    const topics = topicsFrom(
      [
        { sections: ['K. KARTHIKEYA SHARMA', 'AI Application Engineer,'] },
        { sections: ['EDUCATION'] },
        { sections: ['TECHNICAL SKILLS'] },
        { section: 'Booking' },
        { sections: ['BLOOD BANK AGENTIC INTELLIGENT SYSTEM |', 'EDUCATION'] },
        { sections: ['Leave policy'] },
        { sections: ['A heading that is much too long to be a topic'] },
      ],
      ['leave-policy'],
    )
    expect(topics.map((t) => t.label)).toEqual(['Education', 'Technical Skills', 'Booking'])
    // Only request words besides the heading, so the evidence check can match it (KI-100).
    expect(topics[0].question).toBe('Tell me about Education')
  })
})
