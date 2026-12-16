import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { RichText } from './RichText'

describe('RichText', () => {
  it('lays out an outcome line, bullets in bold and the next step', () => {
    const { container } = render(
      <RichText text={'**Lost days is now retiring.** Approved.\n\n- Kept until **8 Jan 2027**.\n- Users are told.\n\nThis request is complete.'} />,
    )
    expect(container.querySelectorAll('p')).toHaveLength(2)
    expect(screen.getAllByRole('listitem')).toHaveLength(2)
    expect(screen.getByText('Lost days is now retiring.').tagName).toBe('STRONG')
    expect(screen.getByText('8 Jan 2027').tagName).toBe('STRONG')
  })

  it('shows anything else as typed, never as HTML', () => {
    const { container } = render(<RichText text={'<b>not bold</b> and **x'} />)
    expect(container.querySelector('b')).toBeNull()
    expect(screen.getByText('<b>not bold</b> and **x')).toBeInTheDocument()
  })
})
