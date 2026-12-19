import { useEffect, useState } from 'react'

type Theme = 'light' | 'dark'

const KEY = 'powercut.theme'

function readStored(): Theme | null {
  try {
    const stored = window.localStorage.getItem(KEY)
    if (stored === 'light' || stored === 'dark') return stored
  } catch {
    /* storage unavailable (private mode, sandboxed iframe) */
  }
  return null
}

function initial(): Theme {
  const stored = readStored()
  if (stored) return stored
  try {
    if (window.matchMedia?.('(prefers-color-scheme: dark)').matches) return 'dark'
  } catch {
    /* matchMedia unavailable */
  }
  return 'light'
}

/** Stored preference wins; otherwise follow the system colour scheme. */
export function useTheme() {
  const [theme, setTheme] = useState<Theme>(initial)

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark')
    try {
      window.localStorage.setItem(KEY, theme)
    } catch {
      /* storage unavailable — the theme still applies for this session */
    }
  }, [theme])

  return { theme, toggle: () => setTheme((t) => (t === 'dark' ? 'light' : 'dark')) }
}
