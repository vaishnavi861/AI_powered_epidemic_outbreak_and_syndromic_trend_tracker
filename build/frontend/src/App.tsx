// App shell — reference layout (28 Dec 2026): top bar with the
// Epidemic Tracker logo, eight nav items (Dashboard first), a
// search box and a "Data week" chip; the active nav item is a black
// pill. Screens: Dashboard, Map (Home), Report, Alerts, Outbreaks,
// Syndromes, Admin, Upload & Forecast. Sign-in is a shadcn Dialog;
// toasts come from sonner. Frontend only — no API change.
import { useEffect, useState } from 'react'
import { Moon, Search, Sun } from 'lucide-react'
import { toast } from 'sonner'
import { api, apiV2, clearLogin, fmtDate, getStoredUser, saveLogin, type AuthUser } from './api'
import { useTheme } from './lib/theme'
import { Button } from './components/ui/button'
import { Input } from './components/ui/input'
import { Label } from './components/ui/label'
import { Toaster } from './components/ui/sonner'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
  DialogTrigger,
} from './components/ui/dialog'
import { Alert, AlertDescription } from './components/ui/alert'
import Dashboard from './screens/Dashboard'
import Home from './screens/Home'
import Report from './screens/Report'
import Alerts from './screens/Alerts'
import Admin from './screens/Admin'
import Outbreaks from './screens/Outbreaks'
import Syndromes from './screens/Syndromes'
import UploadForecast from './screens/UploadForecast'
import StateTrend from './screens/StateTrend'
import TelanganaFocus from './screens/TelanganaFocus'

type Screen =
  | 'dashboard'
  | 'home'
  | 'report'
  | 'alerts'
  | 'admin'
  | 'outbreaks'
  | 'syndromes'
  | 'upload'
  | 'state-trend'
  | 'telangana-focus'

const NAV: { id: Screen; label: string }[] = [
  { id: 'dashboard', label: 'Dashboard' },
  { id: 'home', label: 'Map' },
  { id: 'report', label: 'Report' },
  { id: 'alerts', label: 'Alerts' },
  { id: 'outbreaks', label: 'Outbreaks' },
  { id: 'syndromes', label: 'Syndromes' },
  { id: 'admin', label: 'Admin' },
  { id: 'upload', label: 'Upload & Forecast' },
  { id: 'state-trend', label: 'State Trend' },
  { id: 'telangana-focus', label: 'Telangana Focus' },
]

export default function App() {
  const [screen, setScreen] = useState<Screen>('dashboard')
  const { theme, toggle } = useTheme()
  const [user, setUser] = useState<AuthUser | null>(() => getStoredUser())
  const [loginOpen, setLoginOpen] = useState(false)
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [loginMsg, setLoginMsg] = useState<string | null>(null)
  const [backendDown, setBackendDown] = useState(false)
  // "Data week" chip: the newest week in the risk feed (13 Jun 2022
  // today), never a hardcoded date once the backend answers.
  const [dataWeek, setDataWeek] = useState('13 Jun 2022')
  // Header search: typed text, sent to the Map on submit.
  const [query, setQuery] = useState('')
  const [mapSearch, setMapSearch] = useState<{ text: string; nonce: number } | null>(null)

  useEffect(() => {
    api
      .health()
      .then(() => setBackendDown(false))
      .catch(() => setBackendDown(true))
    apiV2
      .riskMap('Dengue')
      .then((r) => {
        if (r.week) setDataWeek(fmtDate(r.week))
      })
      .catch(() => {
        /* chip keeps its fallback week */
      })
  }, [])

  const doLogin = async () => {
    setLoginMsg(null)
    try {
      const res = await api.login(username, password)
      setUser(saveLogin(res))
      setLoginOpen(false)
      setPassword('')
      toast.success(`Signed in as ${res.username} (${res.role}).`)
    } catch (e) {
      setLoginMsg(e instanceof Error ? e.message : 'Sign-in failed.')
    }
  }

  const doLogout = () => {
    clearLogin()
    setUser(null)
    toast('Signed out.')
  }

  const submitSearch = (e: React.FormEvent) => {
    e.preventDefault()
    const text = query.trim()
    if (!text) return
    setMapSearch({ text, nonce: Date.now() })
    setScreen('home')
  }

  const go = (s: Screen) => setScreen(s)

  return (
    <div className="flex h-full flex-col bg-[var(--bg)] text-ink">
      <Toaster theme={theme} />
      {/* Header: logo + title, search, data-week chip, sign-in/theme.
          Nav below it wraps to two rows at 360px so nothing is cut. */}
      <header className="sticky top-0 z-40 border-b border-line bg-surface/95 py-2 backdrop-blur">
        <div className="page-container">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => go('dashboard')}
            className="flex min-w-0 items-center gap-2"
            aria-label="Epidemic Tracker — go to Dashboard"
          >
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-black text-white">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path
                  d="M12 2 4 5v6c0 5 3.4 9.4 8 11 4.6-1.6 8-6 8-11V5l-8-3Z"
                  stroke="#34d399"
                  strokeWidth="1.8"
                  strokeLinejoin="round"
                />
                <path
                  d="M7 12h2l1.5-3 2 5L14 12h3"
                  stroke="#34d399"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </span>
            <span className="truncate text-base font-bold text-ink">Epidemic Tracker</span>
          </button>
          <form onSubmit={submitSearch} className="relative min-w-40 flex-1 sm:max-w-xs" role="search">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search states, districts..."
              aria-label="Search states, districts"
              className="rounded-full pl-8"
            />
          </form>
          <span className="rounded-full bg-muted px-3 py-1 text-xs font-medium text-ink-soft">
            Data week: {dataWeek}
          </span>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={toggle}
              aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}
            >
              {theme === 'light' ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
              <span className="hidden sm:inline">{theme === 'light' ? 'Dark' : 'Light'}</span>
            </Button>
            {user ? (
              <>
                <span className="hidden text-xs text-muted-foreground md:inline">
                  {user.username} · {user.role}
                </span>
                <Button variant="outline" size="sm" onClick={doLogout}>
                  Sign out
                </Button>
              </>
            ) : (
              <Dialog open={loginOpen} onOpenChange={setLoginOpen}>
                <DialogTrigger asChild>
                  <Button variant="outline" size="sm">
                    Sign in
                  </Button>
                </DialogTrigger>
                <DialogContent className="sm:max-w-md">
                  <div className="hero-card -mx-6 -mt-6 flex items-center gap-3 overflow-hidden rounded-t-lg px-6 py-4">
                    <div className="min-w-0 flex-1">
                      <DialogTitle className="text-lg font-bold text-white">Sign in</DialogTitle>
                      <DialogDescription className="text-sm text-white/80">
                        Officers and admins sign in to report cases and act on alerts.
                      </DialogDescription>
                    </div>
                    <img
                      src="/virus-red.png"
                      alt=""
                      aria-hidden="true"
                      className="-mr-4 -mt-2 h-14 w-14 max-w-none shrink-0 object-contain"
                    />
                  </div>
                  <div className="space-y-3 pt-1">
                    <div className="space-y-1.5">
                      <Label htmlFor="login-username">Email</Label>
                      <Input
                        id="login-username"
                        type="email"
                        value={username}
                        onChange={(e) => setUsername(e.target.value)}
                        autoComplete="email"
                        placeholder="admin@example.in"
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="login-password">Password</Label>
                      <Input
                        id="login-password"
                        type="password"
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        autoComplete="current-password"
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') void doLogin()
                        }}
                      />
                    </div>
                    {loginMsg && (
                      <Alert variant="destructive">
                        <AlertDescription>{loginMsg}</AlertDescription>
                      </Alert>
                    )}
                    <Button onClick={() => void doLogin()} className="w-full">
                      Sign in
                    </Button>
                    {/* Visible Cancel: the Dialog's built-in X sits
                        over the black hero header above, dark icon on
                        black, so it is effectively invisible. */}
                    <Button variant="outline" onClick={() => setLoginOpen(false)} className="w-full">
                      Cancel
                    </Button>
                  </div>
                </DialogContent>
              </Dialog>
            )}
          </div>
        </div>
        {/* Eight items, black pill for the active one; wraps to two
            rows at 360px instead of scrolling sideways. */}
        <nav className="thin-scroll mt-2 flex gap-1 overflow-x-auto pb-0.5" aria-label="Main">
          {NAV.map((n) => (
            <button
              key={n.id}
              type="button"
              onClick={() => go(n.id)}
              aria-current={screen === n.id ? 'page' : undefined}
              className={
                screen === n.id
                  ? 'shrink-0 rounded-full bg-black px-3 py-1.5 text-sm font-medium text-white'
                  : 'shrink-0 rounded-full px-3 py-1.5 text-sm text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800'
              }
            >
              {n.label}
            </button>
          ))}
        </nav>
        </div>
      </header>

      {backendDown && (
        <div className="border-b border-amber-200 bg-warn-soft py-2 text-sm text-warn dark:border-amber-900" role="alert"><div className="page-container">
          Backend not reachable — the map shows district shapes only, and live numbers are
          unavailable. Start the backend (build/backend: uvicorn main:app --reload) to see data.
        </div></div>
      )}

      <main key={screen} className="screen-in min-h-0 flex-1 overflow-hidden">
        {screen === 'dashboard' && (
          <div className="h-full overflow-y-auto">
            <div className="page-container py-5 sm:py-6">
              <Dashboard
                onNavigate={(s) => go(s === 'map' ? 'home' : s)}
              />
            </div>
          </div>
        )}
        {screen === 'home' && (
          <Home user={user} goAlerts={() => setScreen('alerts')} searchRequest={mapSearch} />
        )}
        {screen === 'report' && (
          <div className="h-full overflow-y-auto">
            <Report />
          </div>
        )}
        {screen === 'alerts' && (
          <div className="h-full overflow-y-auto">
            <Alerts />
          </div>
        )}
        {screen === 'admin' && (
          <div className="h-full overflow-y-auto">
            <Admin />
          </div>
        )}
        {screen === 'outbreaks' && (
          <div className="h-full overflow-y-auto">
            <Outbreaks />
          </div>
        )}
        {screen === 'syndromes' && (
          <div className="h-full overflow-y-auto">
            <Syndromes />
          </div>
        )}
        {screen === 'state-trend' && (
          <div className="h-full overflow-y-auto">
            <StateTrend />
          </div>
        )}
        {screen === 'telangana-focus' && (
          <div className="h-full overflow-y-auto">
            <TelanganaFocus />
          </div>
        )}
        {screen === 'upload' && (
          <div className="h-full overflow-y-auto">
            <div className="mx-auto w-full max-w-3xl px-4 py-5 sm:px-6">
              <UploadForecast />
            </div>
          </div>
        )}
      </main>
    </div>
  )
}
