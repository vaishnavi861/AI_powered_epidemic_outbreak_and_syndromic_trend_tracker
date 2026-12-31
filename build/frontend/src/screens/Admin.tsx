// Admin — users, imports, data freshness + errors, district mapping
// review. Anything the backend does not expose yet is shown as
// "not available", never as invented rows.
import { useEffect, useMemo, useState } from 'react'
import { api, apiV2, fmtDate, type BedSettings, type DataStatus, type DistrictTotal } from '../api'
import HeroCard from '../components/HeroCard'
import { Alert, AlertDescription } from '../components/ui/alert'
import { Button } from '../components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/card'
import { Input } from '../components/ui/input'
import { Label } from '../components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '../components/ui/select'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '../components/ui/table'

interface GeoFeature {
  properties: { dtname: string; stname: string }
}

export default function Admin() {
  const [status, setStatus] = useState<DataStatus | null>(null)
  const [statusError, setStatusError] = useState<string | null>(null)
  const [state, setState] = useState('Maharashtra')
  const [districts, setDistricts] = useState<DistrictTotal[]>([])
  const [geoNames, setGeoNames] = useState<string[]>([])
  const [geoError, setGeoError] = useState<string | null>(null)
  const [importFile, setImportFile] = useState<File | null>(null)
  const [importIsTest, setImportIsTest] = useState(false)
  const [importMsg, setImportMsg] = useState<string | null>(null)
  const [importing, setImporting] = useState(false)

  // User management (GET /auth/v2/users + POST /auth/v2/register,
  // admin only — added Dec 2026; before this the screen honestly
  // said no endpoint existed).
  const [users, setUsers] = useState<{ id: number; email: string; name: string; role: string; district?: string | null; state_ut?: string | null; active: boolean }[] | null>(null)
  const [usersError, setUsersError] = useState<string | null>(null)
  const [newUser, setNewUser] = useState({ email: '', name: '', password: '', role: 'viewer', district: '', state_ut: '' })
  const [newUserMsg, setNewUserMsg] = useState<string | null>(null)
  const [creatingUser, setCreatingUser] = useState(false)

  const loadUsers = () => {
    api
      .listUsers()
      .then((r) => {
        setUsers(r.users)
        setUsersError(null)
      })
      .catch((e: Error) => {
        setUsers(null)
        setUsersError(e.message)
      })
  }

  useEffect(loadUsers, [])

  const createUser = async () => {
    setNewUserMsg(null)
    if (!newUser.email.trim() || !newUser.name.trim() || !newUser.password) {
      setNewUserMsg('Fill in email, name and password (min 10 characters, letters + digits).')
      return
    }
    setCreatingUser(true)
    try {
      const created = await api.registerUser({
        email: newUser.email.trim(),
        name: newUser.name.trim(),
        password: newUser.password,
        role: newUser.role,
        district: newUser.district.trim() || null,
        state_ut: newUser.state_ut.trim() || null,
      })
      setNewUserMsg(`Created ${created.email} (${created.role}).`)
      setNewUser({ email: '', name: '', password: '', role: 'viewer', district: '', state_ut: '' })
      loadUsers()
    } catch (e) {
      setNewUserMsg(e instanceof Error ? `Could not create user: ${e.message}` : 'Could not create user.')
    } finally {
      setCreatingUser(false)
    }
  }

  // Bed alert settings (migration 009) — admin only on the server.
  const [bedSettings, setBedSettings] = useState<BedSettings | null>(null)
  const [bedSettingsError, setBedSettingsError] = useState<string | null>(null)
  const [bedSettingsMsg, setBedSettingsMsg] = useState<string | null>(null)
  const [bedSaving, setBedSaving] = useState(false)

  useEffect(() => {
    apiV2
      .bedSettings()
      .then(setBedSettings)
      .catch((e: Error) => setBedSettingsError(e.message))
  }, [])

  // Explicit admin TEST Telegram (30 Dec 2026): the only bypass of
  // TELEGRAM_TEST_MODE, which stays on. Server is admin-login-only;
  // token/chat ids are never shown here.
  const [telegramMsg, setTelegramMsg] = useState<string | null>(null)
  const [telegramSending, setTelegramSending] = useState(false)
  const sendTestTelegram = async () => {
    setTelegramSending(true)
    setTelegramMsg(null)
    try {
      const r = await apiV2.sendTestTelegram()
      setTelegramMsg(r.message)
    } catch (e) {
      setTelegramMsg(
        e instanceof Error
          ? `TEST Telegram failed: ${e.message} Sign in as admin first.`
          : 'TEST Telegram failed. Sign in as admin first.',
      )
    } finally {
      setTelegramSending(false)
    }
  }

  const saveBedSettings = async () => {
    if (!bedSettings) return
    setBedSaving(true)
    setBedSettingsMsg(null)
    try {
      const saved = await apiV2.updateBedSettings({
        bed_free_pct_threshold: bedSettings.bed_free_pct_threshold,
        bed_drop_pct: bedSettings.bed_drop_pct,
        paused: bedSettings.paused,
      })
      setBedSettings(saved)
      setBedSettingsMsg('Bed alert settings saved on the server.')
    } catch (e) {
      setBedSettingsMsg(
        e instanceof Error ? `Could not save: ${e.message}` : 'Could not save.',
      )
    } finally {
      setBedSaving(false)
    }
  }

  useEffect(() => {
    api
      .dataStatus()
      .then(setStatus)
      .catch((e: Error) => setStatusError(e.message))
  }, [])

  useEffect(() => {
    api
      .districts(state, 'Dengue')
      .then(setDistricts)
      .catch(() => setDistricts([]))
    fetch('/data/india_districts.geojson')
      .then((r) => r.json())
      .then((g: { features: GeoFeature[] }) => {
        setGeoNames(
          g.features
            .filter((f) => f.properties.stname.toLowerCase() === state.toLowerCase())
            .map((f) => f.properties.dtname),
        )
      })
      .catch((e: Error) => setGeoError(e.message))
  }, [state])

  const mapping = useMemo(() => {
    const norm = (s: string) => s.trim().toLowerCase()
    const geoSet = new Set(geoNames.map(norm))
    const dataSet = new Set(districts.map((d) => norm(d.district)))
    const inDataNotGeo = districts.filter((d) => !geoSet.has(norm(d.district))).map((d) => d.district)
    const inGeoNotData = geoNames.filter((g) => !dataSet.has(norm(g)))
    const matched = districts.filter((d) => geoSet.has(norm(d.district))).length
    return { inDataNotGeo, inGeoNotData, matched }
  }, [districts, geoNames])

  const runImport = async () => {
    if (!importFile) return
    setImporting(true)
    setImportMsg(null)
    try {
      const res = await api.ingest(importFile, importIsTest)
      setImportMsg(
        `${importIsTest ? 'TEST upload' : 'LIVE upload'}: ${res.rows_added} rows added, ${res.rows_rejected.length} rejected. New latest date: ${res.new_latest_date ?? '—'}. Stored in ${res.stored_in}.${importIsTest ? ' TEST rows are labelled is_test=true and never appear in live views or alerts.' : ''}`,
      )
    } catch (e) {
      setImportMsg(e instanceof Error ? `Import failed: ${e.message}` : 'Import failed.')
    } finally {
      setImporting(false)
    }
  }

  return (
    <div className="mx-auto w-full max-w-3xl space-y-4 px-4 py-5 sm:px-6">
      <HeroCard
        eyebrow="Admin"
        pill={state}
        title="Admin"
        text="Users, weekly data imports, data freshness and the district mapping review."
      />

      <Card>
        <CardHeader>
          <CardTitle>Telegram alert test</CardTitle>
          <CardDescription>
            Alerts run in test mode. This button is the only exception: one TEST-labelled
            Telegram message to the registered chat id(s) on the server, admin login only.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <Button onClick={() => void sendTestTelegram()} disabled={telegramSending}>
            {telegramSending ? 'Sending…' : 'Send TEST Telegram to me'}
          </Button>
          {telegramMsg && (
            <Alert>
              <AlertDescription>{telegramMsg}</AlertDescription>
            </Alert>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Users</CardTitle>
          <CardDescription>Accounts and roles come from the server (GET /auth/v2/users, admin only).</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {usersError && (
            <Alert variant="destructive">
              <AlertDescription>
                User list not available (sign in as admin): {usersError}
              </AlertDescription>
            </Alert>
          )}
          {users && users.length === 0 && (
            <p className="text-sm text-muted-foreground">No users yet.</p>
          )}
          {users && users.length > 0 && (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Email</TableHead>
                  <TableHead>Name</TableHead>
                  <TableHead>Role</TableHead>
                  <TableHead>Scope</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {users.map((u) => (
                  <TableRow key={u.id}>
                    <TableCell className="font-medium">{u.email}</TableCell>
                    <TableCell>{u.name}</TableCell>
                    <TableCell>{u.role}</TableCell>
                    <TableCell>{[u.district, u.state_ut].filter(Boolean).join(', ') || '—'}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
          <div className="space-y-2 border-t border-line pt-3">
            <h3 className="text-sm font-semibold text-ink">Create a user (admin only)</h3>
            <div className="grid grid-cols-2 gap-2">
              <div className="space-y-1.5">
                <Label htmlFor="new-user-email">Email (login name)</Label>
                <Input
                  id="new-user-email"
                  type="email"
                  value={newUser.email}
                  onChange={(e) => setNewUser({ ...newUser, email: e.target.value })}
                  placeholder="officer@example.in"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="new-user-name">Full name</Label>
                <Input
                  id="new-user-name"
                  value={newUser.name}
                  onChange={(e) => setNewUser({ ...newUser, name: e.target.value })}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="new-user-password">Password</Label>
                <Input
                  id="new-user-password"
                  type="password"
                  value={newUser.password}
                  onChange={(e) => setNewUser({ ...newUser, password: e.target.value })}
                  placeholder="Min 10 chars, letters + digits"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="new-user-role">Role</Label>
                <Select value={newUser.role} onValueChange={(v) => setNewUser({ ...newUser, role: v })}>
                  <SelectTrigger id="new-user-role">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {['viewer', 'clinic_staff', 'district_officer', 'state_officer', 'admin'].map((r) => (
                      <SelectItem key={r} value={r}>
                        {r}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="new-user-district">District (district roles)</Label>
                <Input
                  id="new-user-district"
                  value={newUser.district}
                  onChange={(e) => setNewUser({ ...newUser, district: e.target.value })}
                  placeholder="e.g. Pune"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="new-user-state">State (state roles)</Label>
                <Input
                  id="new-user-state"
                  value={newUser.state_ut}
                  onChange={(e) => setNewUser({ ...newUser, state_ut: e.target.value })}
                  placeholder="e.g. Maharashtra"
                />
              </div>
            </div>
            <div>
              <Button onClick={createUser} disabled={creatingUser}>
                {creatingUser ? 'Creating…' : 'Create user'}
              </Button>
              {newUserMsg && <p className="mt-1 text-xs text-muted-foreground">{newUserMsg}</p>}
            </div>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Import weekly data</CardTitle>
          <CardDescription>CSV upload — same format as POST /ingest.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-2">
          <Input
            type="file"
            accept=".csv"
            onChange={(e) => setImportFile(e.target.files?.[0] ?? null)}
            aria-label="Choose a CSV file to import"
          />
          <label className="flex items-start gap-2 text-sm text-ink">
            <input
              type="checkbox"
              checked={importIsTest}
              onChange={(e) => setImportIsTest(e.target.checked)}
              className="mt-0.5"
            />
            <span>
              TEST upload — rows are stored with is_test=true and never appear in live views or
              alerts. Leave unticked only for a real weekly file from a real source.
            </span>
          </label>
          <Button onClick={runImport} disabled={!importFile || importing}>
            {importing ? 'Importing…' : 'Import CSV'}
          </Button>
          {importMsg && <p className="text-sm text-ink-soft">{importMsg}</p>}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Data freshness and errors</CardTitle>
          <CardDescription>Source: GET /data-status</CardDescription>
        </CardHeader>
        <CardContent>
          {statusError && (
            <Alert variant="destructive">
              <AlertDescription>Status not available: {statusError}</AlertDescription>
            </Alert>
          )}
          {!status && !statusError && (
            <p className="text-sm text-muted-foreground" role="status">
              Loading…
            </p>
          )}
          {status && (
            <dl className="space-y-1 text-sm">
              <div className="flex justify-between gap-2">
                <dt className="text-muted-foreground">Data ends</dt>
                <dd className="font-medium text-ink">{fmtDate(status.data_ends)}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted-foreground">Latest Maharashtra dengue week</dt>
                <dd className="font-medium text-ink">{fmtDate(status.last_maharashtra_dengue_week)}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted-foreground">Database mode</dt>
                <dd className="font-medium text-ink">{status.database_mode}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted-foreground">Live feed</dt>
                <dd className="font-medium text-ink">
                  {status.live_feed.status} — {status.live_feed.note}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted-foreground">Lab link</dt>
                <dd className="font-medium text-ink">
                  {status.lab_link.status} — {status.lab_link.lab_results_stored} lab results stored
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted-foreground">Email</dt>
                <dd className="font-medium text-ink">{status.email.status}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted-foreground">SMS</dt>
                <dd className="font-medium text-ink">
                  {status.sms.provider} — {status.sms.status}
                </dd>
              </div>
            </dl>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Bed alert settings</CardTitle>
          <CardDescription>
            Free beds below this share of total beds raises an Urgent bed alert (SMS + email);
            a drop of more than this share since the last report for the same hospital raises a
            Warning (email only). Pausing stops all alert sending. Saved on the server — admin
            only.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {bedSettingsError && (
            <Alert variant="destructive">
              <AlertDescription>
                Bed settings not available (sign in as admin): {bedSettingsError}
              </AlertDescription>
            </Alert>
          )}
          {bedSettings && (
            <>
              <div className="space-y-1.5">
                <Label htmlFor="bed-pct">Low-beds threshold — free beds below this % of total → Urgent</Label>
                <Input
                  id="bed-pct"
                  type="number"
                  min={1}
                  max={100}
                  step={1}
                  value={bedSettings.bed_free_pct_threshold}
                  onChange={(e) =>
                    setBedSettings({ ...bedSettings, bed_free_pct_threshold: Number(e.target.value) })
                  }
                  className="w-32"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="bed-drop">Drop threshold — free beds down by more than this % → Warning</Label>
                <Input
                  id="bed-drop"
                  type="number"
                  min={1}
                  max={100}
                  step={1}
                  value={bedSettings.bed_drop_pct}
                  onChange={(e) =>
                    setBedSettings({ ...bedSettings, bed_drop_pct: Number(e.target.value) })
                  }
                  className="w-32"
                />
              </div>
              <label className="flex items-start gap-2 text-sm text-ink">
                <input
                  type="checkbox"
                  checked={bedSettings.paused}
                  onChange={(e) => setBedSettings({ ...bedSettings, paused: e.target.checked })}
                  className="mt-0.5"
                />
                <span>Pause all alert sending (messages queue, nothing sends)</span>
              </label>
              <div>
                <Button onClick={saveBedSettings} disabled={bedSaving}>
                  {bedSaving ? 'Saving…' : 'Save bed settings'}
                </Button>
                {bedSettingsMsg && <p className="mt-1 text-xs text-muted-foreground">{bedSettingsMsg}</p>}
              </div>
            </>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>District mapping review</CardTitle>
          <CardDescription>
            District names in the case data vs names in the map shapes. Unmatched names need
            review — a district that does not match will show as 'No data' on the map.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <Select value={state} onValueChange={setState}>
            <SelectTrigger className="w-48" aria-label="State to review">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {['Maharashtra', 'Telangana', 'Karnataka', 'Tamil Nadu', 'West Bengal', 'Kerala', 'Bihar', 'Uttar Pradesh', 'Gujarat', 'Delhi'].map((s) => (
                <SelectItem key={s} value={s}>
                  {s}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {geoError && (
            <Alert variant="destructive">
              <AlertDescription>Could not load map shapes: {geoError}</AlertDescription>
            </Alert>
          )}
          <p className="text-sm text-ink">
            {mapping.matched} of {districts.length} data districts match a map shape.
          </p>
          {(mapping.inDataNotGeo.length > 0 || mapping.inGeoNotData.length > 0) && (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>District</TableHead>
                  <TableHead>Where it is missing</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {mapping.inDataNotGeo.map((d) => (
                  <TableRow key={`data-${d}`}>
                    <TableCell className="font-medium">{d}</TableCell>
                    <TableCell>In case data, not on the map</TableCell>
                  </TableRow>
                ))}
                {mapping.inGeoNotData.map((d) => (
                  <TableRow key={`geo-${d}`}>
                    <TableCell className="font-medium">{d}</TableCell>
                    <TableCell>On the map, no case data</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
          {mapping.inDataNotGeo.length === 0 && mapping.inGeoNotData.length === 0 && districts.length > 0 && (
            <p className="text-sm text-ok">All district names match.</p>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
