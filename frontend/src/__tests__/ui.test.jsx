import { render, screen, fireEvent, act } from '@testing-library/react'
import { describe, it, expect, vi } from 'vitest'
import { useState } from 'react'
import { Stars, TagInput, Typewriter, timeAgo, inDays, Breakdown, ScoreRing } from '../components/ui.jsx'

describe('time helpers', () => {
  const now = new Date('2026-11-04T12:00:00Z').getTime()
  it('timeAgo', () => {
    expect(timeAgo('2026-11-04T11:59:50Z', now)).toBe('just now')
    expect(timeAgo('2026-11-04T11:30:00Z', now)).toBe('30m ago')
    expect(timeAgo('2026-11-02T12:00:00Z', now)).toBe('2d ago')
  })
  it('inDays', () => {
    expect(inDays('2026-11-04T12:30:00Z', now)).toBe('in <1h')
    expect(inDays('2026-11-04T17:00:00Z', now)).toBe('in 5h')
    expect(inDays('2026-11-07T12:00:00Z', now)).toBe('in 3d')
    expect(inDays('2026-11-04T11:00:00Z', now)).toBe('now')
  })
})

describe('Stars', () => {
  it('is read-only without onChange', () => {
    render(<Stars value={3.6} />)
    expect(screen.getByRole('img', { name: /3.6 out of 5/ })).toBeTruthy()
    expect(screen.queryAllByRole('button')).toHaveLength(0)
  })
  it('reports the clicked rating when interactive', () => {
    const onChange = vi.fn()
    render(<Stars value={0} onChange={onChange} />)
    fireEvent.click(screen.getByLabelText('4 star'))
    expect(onChange).toHaveBeenCalledWith(4)
  })
})

describe('TagInput', () => {
  function Wrap() { const [v, setV] = useState(['Python']); return <TagInput value={v} onChange={setV} suggestions={['React', 'Rust']} placeholder="add" /> }
  it('adds on Enter, ignores duplicates, removes with ×', () => {
    render(<Wrap />)
    const input = screen.getByRole('textbox')
    fireEvent.change(input, { target: { value: 'React' } }); fireEvent.keyDown(input, { key: 'Enter' })
    expect(screen.getByText('React')).toBeTruthy()
    fireEvent.change(input, { target: { value: 'python' } }); fireEvent.keyDown(input, { key: 'Enter' })
    expect(screen.getAllByText(/python/i)).toHaveLength(1)
    fireEvent.click(screen.getByLabelText('Remove React'))
    expect(screen.queryByText('React')).toBeNull()
  })
  it('suggests matching skills', () => {
    render(<Wrap />)
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'R' } })
    expect(screen.getByText('Rust')).toBeTruthy()
  })
})

describe('Typewriter', () => {
  it('reveals the full text over time', () => {
    vi.useFakeTimers()
    render(<p data-testid="t"><Typewriter text="Hello world" speed={10} /></p>)
    expect(screen.getByTestId('t').textContent).not.toContain('Hello world')
    act(() => { vi.advanceTimersByTime(500) })
    expect(screen.getByTestId('t').textContent).toContain('Hello world')
    vi.useRealTimers()
  })
})

describe('match visuals', () => {
  it('Breakdown renders every signal with its weight', () => {
    const w = { skill: .34, text: .18, reciprocal: .14, rating: .14, experience: .06, availability: .08, university: .06 }
    render(<Breakdown breakdown={{ skill: 1, text: .5, reciprocal: 0, rating: .75, experience: 0, availability: 1, university: 0 }} weights={w} />)
    expect(screen.getByText('Skill fit')).toBeTruthy(); expect(screen.getByText('34%')).toBeTruthy(); expect(screen.getAllByText(/%$/)).toHaveLength(7)
  })
  it('ScoreRing shows the rounded score', () => {
    render(<ScoreRing score={64.6} />)
    expect(screen.getByText('65')).toBeTruthy()
  })
})
