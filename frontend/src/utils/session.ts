const SESSION_STORAGE_KEY = 'cloudcart_visitor_session_id'

/**
 * Returns a persistent anonymous session ID stored in localStorage.
 * Used to track browsing history and category preferences for unauthenticated visitors.
 */
export function getOrCreateSessionId(): string {
  if (typeof window === 'undefined') return 'ssr-session'
  try {
    let existing = window.localStorage.getItem(SESSION_STORAGE_KEY)
    if (!existing || existing.length < 8) {
      const randomPart =
        typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
          ? crypto.randomUUID()
          : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`
      existing = `cc_${randomPart}`
      window.localStorage.setItem(SESSION_STORAGE_KEY, existing)
    }
    return existing
  } catch {
    return `cc_mem_${Date.now().toString(36)}`
  }
}
