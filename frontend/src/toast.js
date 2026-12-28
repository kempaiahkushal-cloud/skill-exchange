// Tiny pub/sub so any component can show a toast: toast('Saved', 'success')
const subs = new Set()
export const subscribeToasts = (fn) => { subs.add(fn); return () => subs.delete(fn) }
export const toast = (text, type = 'info') => subs.forEach((fn) => fn({ id: Math.random(), text, type }))
