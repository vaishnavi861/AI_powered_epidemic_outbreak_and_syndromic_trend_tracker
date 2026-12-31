// Day 5 — the only way the dashboard gets numbers: the Day 4 FastAPI
// backend. No data file is read here, no number is hardcoded.
// The backend runs on http://127.0.0.1:8000; in `npm run dev` the Vite
// server proxies /api to it (see vite.config.ts), so the browser never
// talks to port 8000 directly (the backend has no CORS).

const API_BASE = import.meta.env.VITE_API_URL ?? '/api'

export interface HealthResponse {
  project: string
  status: string
  database_mode: string
  prophet_installed: boolean
  note: string
}

export interface ForecastWeek {
  date: string
  predicted_cases: number
  lower_cases: number
  upper_cases: number
  actual_cases?: number | null
}

export interface ForecastResponse {
  state: string
  district?: string | null
  disease: string
  model: string
  trained_on: string
  forecast_weeks: ForecastWeek[]
  backtest: Record<string, unknown>
  note: string
}

export interface TrendWeek {
  date: string
  cases: number
}

export interface TrendResponse {
  state: string
  district?: string | null
  disease: string
  weeks_returned: number
  weeks_available: number
  total_cases: number
  weeks: TrendWeek[]
}

export interface BedsResponse {
  state: string
  disease: string
  total_beds: number
  bed_source: string
  forecast_cases_next_4_weeks: number | null
  hospitalisation_rate_assumption: number
  beds_needed: number | null
  beds_free_after_need: number | null
  note: string
}

export interface AlertItem {
  id: number
  state: string
  district?: string | null
  disease: string
  alert_date: string
  forecast_cases: number
  threshold: number
  message: string
  reason?: string | null
  created_at: string
}

export interface XGBoostTopReason {
  feature: string
  reason: string
  value: number
  value_text: string
  contribution: number
  contribution_unit: string
  direction: string
}

export interface XGBoostCheckResponse {
  state: string
  disease: string
  observed_surge: {
    latest_date: string
    latest_cases: number
    prior_4_week_average: number
    threshold: number
    multiplier: number
    alert_raised: boolean
    rule: string
  }
  xgboost: {
    model: string
    predicted_cases_for_latest_week: number
    actual_cases_latest_week: number
    predicted_vs_actual: string
    explanation_method: string
    shap_base_value: number | null
    top_3_reasons: XGBoostTopReason[]
  }
  alert_raised: boolean
  reason: string
  note: string
}

export interface AlertCheckResponse {
  state: string
  disease: string
  rule: string
  recent_4_week_average: number
  threshold: number
  forecast_next_4_weeks: ForecastWeek[]
  alert_raised: boolean
  alert: AlertItem | null
  xgboost_check?: XGBoostCheckResponse | null
  delivery_status?: DeliveryStatus | null
  note: string
}

export interface ModelRun {
  model: string
  test_year: number
  mae: number
  rmse: number
  notes: string
}

export interface StateTotal {
  state: string
  rows: number // raw district-week reports in the file
  total_cases: number
  districts: number
  first_week: string
  last_week: string
  can_forecast: boolean // rows >= 100 (backend rule)
}

export interface DistrictTotal {
  district: string
  rows: number
  total_cases: number
}

export interface NipahCluster {
  district: string
  state: string
  week: string
  cases: number
  baseline_8w: number
  reason: string
}

export interface IngestRejectedRow {
  row: number
  reason: string
}

export interface IngestResult {
  rows_added: number
  rows_rejected: IngestRejectedRow[]
  new_latest_date: string | null
  states: string[]
  districts: string[]
  database_mode: string
  stored_in: string
  note: string
}

export interface DeliveryChannel {
  status: 'sent' | 'not_configured' | 'failed'
  note?: string
  provider?: string
  recipients?: unknown[]
}

export interface DeliveryStatus {
  alert_id: number | null
  state: string | null
  disease: string | null
  is_test: boolean
  channels: {
    dashboard: DeliveryChannel
    email: DeliveryChannel
    sms: DeliveryChannel
  }
}

export interface LabResult {
  id: number
  district: string
  disease: string
  week: string
  samples_tested: number
  positives: number
  confirmation_status: 'suspected' | 'presumptive' | 'lab-confirmed'
  lab_name: string
  reference: string
  state_ut?: string
  test_method?: string
  result_date?: string
  notes?: string
  received_at?: string
  verified?: boolean
}

export interface LabResultInput {
  district: string
  disease: string
  week: string
  samples_tested: number
  positives: number
  confirmation_status: string
  lab_name: string
  reference: string
  state_ut?: string
  test_method?: string
  result_date?: string
  notes?: string
}

export interface ThinForecastWeek {
  date: string
  predicted_cases: number
  lower_cases: number
  upper_cases: number
}

export interface ThinForecastResponse {
  state: string
  disease: string
  model: string
  raw_reports: number
  total_cases_in_data: number
  last_observed_week: string
  forecast_start: string
  forecast_weeks: number
  label: string
  interval: string
  forecast: ThinForecastWeek[]
}

export interface DataStatus {
  data_ends: string | null
  last_maharashtra_dengue_week: string | null
  database_mode: string
  live_feed: { status: string; note: string }
  lab_link: { status: string; lab_results_stored: number; note: string }
  sms: { provider: string; recipients_configured: boolean; status: string; note: string }
  email: { status: string; note: string }
}

export interface AuthUser {
  username: string
  role: string
  state?: string | null
  district?: string | null
  full_name?: string | null
}

export interface LoginResponse {
  access_token: string
  token_type: string
  username: string
  role: string
}

interface LoginV2Response {
  access_token: string
  token_type: string
  user: {
    email: string
    name?: string
    role: string
    district?: string | null
    state_ut?: string | null
  }
}

export interface AdminUserRow {
  id: number
  email: string
  name: string
  role: string
  district?: string | null
  state_ut?: string | null
  active: boolean
}

export interface RegisterUserInput {
  email: string
  name: string
  password: string
  role: string
  district?: string | null
  state_ut?: string | null
}

// --- Login token (localStorage; the backend JWT, 8h) -----------------
// Stored only in the browser. Write calls (ingest, alert check, lab
// submit) send it as a Bearer token; GET calls stay public.
const TOKEN_KEY = 'tracker_jwt'
const USER_KEY = 'tracker_user'

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

export function getStoredUser(): AuthUser | null {
  try {
    const raw = localStorage.getItem(USER_KEY)
    return raw ? (JSON.parse(raw) as AuthUser) : null
  } catch {
    return null
  }
}

export function saveLogin(login: LoginResponse): AuthUser {
  const user: AuthUser = { username: login.username, role: login.role }
  try {
    localStorage.setItem(TOKEN_KEY, login.access_token)
    localStorage.setItem(USER_KEY, JSON.stringify(user))
  } catch {
    // private mode: the token still works for this page load only
  }
  return user
}

export function clearLogin() {
  try {
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(USER_KEY)
  } catch {
    // nothing stored
  }
}

function authHeaders(): Record<string, string> {
  const token = getToken()
  return token ? { Authorization: `Bearer ${token}` } : {}
}

export class BackendError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function getJson<T>(path: string): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${API_BASE}${path}`, { headers: authHeaders() })
  } catch {
    throw new BackendError(
      0,
      'Backend not running — start it first: cd build/backend, then "uvicorn main:app --reload".',
    )
  }
  if (!res.ok) {
    let detail = `Backend said ${res.status}`
    try {
      const body = await res.json()
      if (typeof body?.detail === 'string') detail = body.detail
    } catch {
      // keep the plain status message
    }
    throw new BackendError(res.status, detail)
  }
  return (await res.json()) as T
}

async function putJson<T>(path: string, body?: unknown): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${API_BASE}${path}`, {
      method: 'PUT',
      headers: {
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
        ...authHeaders(),
      },
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
    })
  } catch {
    throw new BackendError(
      0,
      'Backend not running — start it first: cd build/backend, then "uvicorn main:app --reload".',
    )
  }
  if (!res.ok) {
    let detail = `Backend said ${res.status}`
    try {
      const body = await res.json()
      if (typeof body?.detail === 'string') detail = body.detail
    } catch {
      // keep the plain status message
    }
    throw new BackendError(res.status, detail)
  }
  return (await res.json()) as T
}

async function postJson<T>(path: string, body?: unknown): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${API_BASE}${path}`, {
      method: 'POST',
      headers: {
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
        ...authHeaders(),
      },
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
    })
  } catch {
    throw new BackendError(
      0,
      'Backend not running — start it first: cd build/backend, then "uvicorn main:app --reload".',
    )
  }
  if (!res.ok) {
    let detail = `Backend said ${res.status}`
    try {
      const body = await res.json()
      if (typeof body?.detail === 'string') detail = body.detail
    } catch {
      // keep the plain status message
    }
    throw new BackendError(res.status, detail)
  }
  return (await res.json()) as T
}

const q = (params: Record<string, string | number>) =>
  '?' +
  Object.entries(params)
    .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`)
    .join('&')

export const api = {
  health: () => getJson<HealthResponse>('/'),
  trend: (state: string, disease: string, weeks: number, district?: string) =>
    getJson<TrendResponse>(
      `/trend${q({ state, disease, weeks, ...(district ? { district } : {}) })}`,
    ),
  forecast: (state: string, disease: string, weeks = 4, district?: string) =>
    getJson<ForecastResponse>(
      `/forecast${q({ state, disease, weeks, ...(district ? { district } : {}) })}`,
    ),
  beds: (state: string, disease: string) =>
    getJson<BedsResponse>(`/beds${q({ state, disease })}`),
  alerts: (state?: string, disease?: string) =>
    getJson<AlertItem[]>(
      `/alerts${q({ ...(state ? { state } : {}), ...(disease ? { disease } : {}) })}`,
    ),
  checkAlerts: (state: string, disease: string) =>
    postJson<AlertCheckResponse>(`/alerts/check${q({ state, disease })}`),
  xgboostCheck: (state: string, disease: string) =>
    getJson<XGBoostCheckResponse>(`/alerts/xgboost-check${q({ state, disease })}`),
  models: () => getJson<ModelRun[]>('/models'),
  states: (disease: string) =>
    getJson<StateTotal[]>(`/states${q({ disease })}`),
  districts: (state: string, disease: string) =>
    getJson<DistrictTotal[]>(`/districts${q({ state, disease })}`),
  nipahClusters: () => getJson<NipahCluster[]>('/nipah/clusters'),
  /** Sign in. The real admin accounts live in Postgres
   *  (scripts/create_admin.py -> POST /auth/v2/login, email +
   *  password), so v2 is tried first. The legacy JSON-store
   *  /auth/login is kept only as a fallback for accounts created
   *  before the Postgres move; a wrong password on both surfaces
   *  as one clear "Incorrect email or password." */
  login: async (email: string, password: string): Promise<LoginResponse> => {
    try {
      const v2 = await postJson<LoginV2Response>('/auth/v2/login', { email, password })
      return {
        access_token: v2.access_token,
        token_type: v2.token_type,
        username: v2.user.email,
        role: v2.user.role,
      }
    } catch (e) {
      if (e instanceof BackendError && e.status !== 401 && e.status !== 403) throw e
      try {
        return await postJson<LoginResponse>('/auth/login', { username: email, password })
      } catch {
        throw new BackendError(401, 'Incorrect email or password.')
      }
    }
  },
  me: () => getJson<AuthUser>('/auth/me'),
  /** Admin user management (GET /auth/v2/users, POST
   *  /auth/v2/register — admin only). */
  listUsers: () => getJson<{ users: AdminUserRow[]; count: number }>('/auth/v2/users'),
  registerUser: (body: RegisterUserInput) =>
    postJson<AdminUserRow>('/auth/v2/register', body),
  labResults: (district?: string, disease?: string) =>
    getJson<{ count: number; results: LabResult[] }>(
      `/lab-results${q({ ...(district ? { district } : {}), ...(disease ? { disease } : {}) })}`,
    ),
  submitLabResult: (body: LabResultInput) =>
    postJson<LabResult>('/lab-results', body),
  thinForecast: (state: string, disease: string) =>
    getJson<ThinForecastResponse>(
      `/forecast/thin${q({ state, disease })}`,
    ),
  dataStatus: () => getJson<DataStatus>('/data-status'),
  ingest: async (file: File, isTest = false): Promise<IngestResult> => {
    const form = new FormData()
    form.append('file', file)
    let res: Response
    try {
      res = await fetch(`${API_BASE}/ingest${isTest ? '?is_test=true' : ''}`, {
        method: 'POST',
        headers: authHeaders(),
        body: form,
      })
    } catch {
      throw new BackendError(
        0,
        'Backend not running — start it first: cd build/backend, then "uvicorn main:app --reload".',
      )
    }
    if (!res.ok) {
      let detail = `Backend said ${res.status}`
      try {
        const body = await res.json()
        if (typeof body?.detail === 'string') detail = body.detail
      } catch {
        // keep the plain status message
      }
      throw new BackendError(res.status, detail)
    }
    return (await res.json()) as IngestResult
  },
}

// States the dashboard offers. The live list comes from GET /states
// (every state with real rows for the chosen disease, with its totals
// and whether it can be forecast). This fallback is used only if that
// call fails, so the picker still works — the numbers always come
// from the backend, never from this list.
export const FALLBACK_STATES = [
  'Maharashtra',
  'Telangana',
  'Karnataka',
  'Tamil Nadu',
  'West Bengal',
  'Kerala',
  'Delhi',
  'Uttar Pradesh',
  'Bihar',
  'Gujarat',
  'Andhra Pradesh',
]

export const DISEASES = [
  'Dengue',
  'Malaria',
  'Cholera',
  'Chikungunya',
  'Acute Diarrhoeal Disease',
  'Acute Encephalitis Syndrome',
  'Acute Gastroenteritis',
  'Fever of unknown origin',
]

// ------------------------------------------------------------------
// Stage 5 (v2) contracts — endpoints the backend team is building in
// parallel. Every call below is guarded: a 404 / network failure
// surfaces as "not available" in the UI, never as invented numbers.
// The UI falls back to the v1 endpoints above only where a v1
// equivalent exists (/alerts); there is no v1 equivalent for the
// risk map or hospital-reported beds, so those stay unavailable
// until the backend ships them.
// ------------------------------------------------------------------

export type RiskLevel = 'high' | 'watch' | 'low' | 'no-data'

export interface DistrictRisk {
  district: string
  state: string
  level: RiskLevel
  cases: number | null
  baseline: number | null
  reason: string
  data_date: string | null
}

export interface RiskMapResponse {
  disease: string
  week: string
  weeks_available: string[]
  generated_at: string
  source: string
  districts: DistrictRisk[]
}

export interface AlertV2 {
  id: number | string
  state: string
  district?: string | null
  disease: string
  level: RiskLevel
  alert_date: string
  cases: number
  threshold: number
  message: string
  reason?: string | null
  status?: 'active' | 'acknowledged' | 'investigating' | 'closed'
  delivery?: DeliveryStatus | null
  /** Bed alerts (disease "Beds"): the numbers behind the message. */
  beds?: {
    hospital: string
    free_beds: number
    total_beds: number
    free_pct: number | null
  } | null
}

/** Raw alert row as the backend's /alerts/v2 returns it (AlertOut in
 * alerts_api.py): district_name / state_ut / period_start /
 * plain_reason / counts_json, levels Urgent / Warning / Watch.
 * The stub backend used the AlertV2 shape directly; the live
 * backend uses its own names, so alertsV2() translates — the
 * screens keep working on the frontend's shape either way. */
interface AlertOutRaw {
  id: number | string
  district_name?: string | null
  district?: string | null
  state_ut?: string | null
  state?: string | null
  disease: string
  level: string
  period_start?: string | null
  alert_date?: string | null
  plain_reason?: string | null
  message?: string | null
  counts_json?: Record<string, unknown> | null
  status?: string | null
  delivery?: DeliveryStatus | null
  hospital_name?: string | null
}

function toAlertV2(a: AlertOutRaw): AlertV2 {
  const level =
    a.level === 'Urgent' ? 'high'
    : a.level === 'Warning' ? 'watch'
    : a.level === 'Watch' ? 'low'
    : (a.level as RiskLevel) ?? 'low'
  const counts = a.counts_json ?? {}
  const cases =
    typeof counts.clinic_cases === 'number' ? counts.clinic_cases
    : typeof counts.cases === 'number' ? counts.cases
    : 0
  const threshold =
    typeof counts.threshold === 'number' ? counts.threshold : 0
  const beds =
    a.disease === 'Beds' && typeof counts.free_beds === 'number'
      ? {
          hospital: String(counts.hospital_name ?? a.hospital_name ?? '?'),
          free_beds: counts.free_beds as number,
          total_beds: typeof counts.total_beds === 'number' ? counts.total_beds : 0,
          free_pct: typeof counts.free_pct === 'number' ? counts.free_pct : null,
        }
      : null
  // Server statuses (alerts_engine.py): new, acknowledged,
  // investigating, closed, false_alarm. New is "active" in the
  // UI; investigating is its own status (it used to collapse
  // into "active", so Investigate looked like it did nothing);
  // a false alarm is closed.
  const status =
    a.status === 'acknowledged' ? 'acknowledged'
    : a.status === 'investigating' ? 'investigating'
    : a.status === 'closed' || a.status === 'false_alarm' ? 'closed'
    : 'active'
  return {
    id: a.id,
    state: a.state_ut ?? a.state ?? '',
    district: a.district_name ?? a.district ?? null,
    disease: a.disease,
    level,
    alert_date: a.period_start ?? a.alert_date ?? '',
    cases,
    threshold,
    message: a.plain_reason ?? a.message ?? '',
    reason: a.plain_reason ?? a.message ?? null,
    status,
    delivery: a.delivery ?? null,
    beds,
  }
}

export interface ClinicReportInput {
  reporter_name: string
  facility: string
  district: string
  state: string
  disease: string
  week: string
  cases: number
  deaths: number
  notes?: string
  /** TEST by default: a report filed from this form is labelled
   *  TEST and never appears in live views unless unticked. */
  is_test?: boolean
}

export interface ClinicReportResult {
  id: number | string
  received_at: string
  status: string
  is_test?: boolean
  facility_id_resolved?: number
  facility?: string
  district?: string
  state?: string
}

export interface HospitalBed {
  hospital: string
  district: string
  state: string
  free_beds: number
  total_beds: number
  icu_free_beds?: number | null
  reported_at: string
  source: string
  /** TEST rows only ever appear with ?include_test=true, and are
   *  labelled here — they never appear in a live view. */
  is_test?: boolean
  duplicate_flag?: boolean
}

export interface Infrastructure {
  state: string
  total_beds: number
  breakdown: { facility_type: string; total_beds: number }[]
  source: string
  source_url: string
  as_on_date: string
  editions: {
    source: string
    source_url: string
    as_on_date: string
    total_beds: number
    breakdown: { facility_type: string; total_beds: number }[]
  }[]
  note: string
}

export interface BedsV2Response {
  state: string
  as_of: string
  source: string
  hospitals: HospitalBed[]
  /** REAL state-level infrastructure (HDI), or null when not loaded.
   *  State total only — never a district total, never an estimate. */
  infrastructure?: Infrastructure | null
  include_test?: boolean
  note?: string
}

export interface BedReportInput {
  hospital_name: string
  district: string
  state: string
  total_beds: number
  free_beds: number
  icu_free_beds?: number | null
  reported_at?: string
  reported_by: string
  is_test: boolean
}

export interface BedReportResult {
  report: {
    id: number
    hospital_name: string
    district_name: string
    state_ut: string
    total_beds: number
    free_beds: number
    reported_at: string
    is_test: boolean
    duplicate_flag: boolean
  }
  alert: {
    id: number
    level: string
    plain_reason: string
  } | null
  notifications: { sms: number; email: number; note: string }
}

export interface BedSettings {
  bed_free_pct_threshold: number
  bed_drop_pct: number
  paused: boolean
  note?: string
}

/** True when the error means "this endpoint does not exist yet". */
export function isNotAvailable(err: unknown): boolean {
  return err instanceof BackendError && (err.status === 404 || err.status === 405 || err.status === 0)
}

export const apiV2 = {
  riskMap: (disease: string, week?: string) =>
    getJson<RiskMapResponse>(
      `/api/v2/risk-map${q({ disease, ...(week ? { week } : {}) })}`,
    ),
  alertsV2: async (state?: string, disease?: string) => {
    const list = await getJson<AlertOutRaw[]>(
      `/alerts/v2${q({ ...(state ? { state } : {}), ...(disease ? { disease } : {}) })}`,
    )
    return list.map(toAlertV2)
  },
  /** File a clinic report from the human form
   *  (POST /clinic/reports/form). The old /clinic/reports
   *  endpoint needs facility_id / report_date / client_uuid,
   *  which the form never had — every submit failed 422. */
  submitClinicReport: (body: ClinicReportInput) =>
    postJson<ClinicReportResult>('/clinic/reports/form', body),
  bedsV2: (state: string, district?: string, includeTest = false) =>
    getJson<BedsV2Response>(
      `/api/v2/beds${q({ state, ...(district ? { district } : {}), ...(includeTest ? { include_test: 'true' } : {}) })}`,
    ),
  submitBedReport: (body: BedReportInput) =>
    postJson<BedReportResult>('/api/v2/bed-reports', body),
  bedSettings: () => getJson<BedSettings>('/api/v2/bed-settings'),
  updateBedSettings: (body: Partial<BedSettings>) =>
    putJson<BedSettings>('/api/v2/bed-settings', body),
  /** SSE stream of new alerts / events. Null when the URL cannot be built. */
  eventsUrl: () => `${API_BASE}/events`,
  /** Live alert actions (build/backend/alerts_api.py). Each returns
   *  the updated alert; the server status is the source of truth. */
  acknowledgeAlert: async (id: number | string) => {
    const raw = await postJson<AlertOutRaw>(`/alerts/v2/${id}/acknowledge`, {})
    return toAlertV2(raw)
  },
  investigateAlert: async (id: number | string) => {
    const raw = await postJson<AlertOutRaw>(`/alerts/v2/${id}/investigate`, {})
    return toAlertV2(raw)
  },
  closeAlert: async (id: number | string) => {
    const raw = await postJson<AlertOutRaw>(`/alerts/v2/${id}/close`, {})
    return toAlertV2(raw)
  },
  falseAlarmAlert: async (id: number | string) => {
    const raw = await postJson<AlertOutRaw>(`/alerts/v2/${id}/false-alarm`, {})
    return toAlertV2(raw)
  },
  /** Title-fulfilment endpoints (26 Dec 2026): syndromes, syndromic
   *  trends, outbreak timeline, forecast reasons. */
  syndromes: () => getJson<SyndromesResponse>('/api/v2/syndromes'),
  syndromicTrends: (syndrome: string, state?: string, weeks = 52) =>
    getJson<SyndromicTrendsResponse>(
      `/api/v2/syndromic-trends${q({ syndrome, ...(state ? { state } : {}), weeks })}`,
    ),
  outbreaks: (state?: string, disease?: string, status?: string) =>
    getJson<OutbreaksResponse>(
      `/api/v2/outbreaks${q({ ...(state ? { state } : {}), ...(disease ? { disease } : {}), ...(status ? { status } : {}) })}`,
    ),
  forecastReasons: (state: string, district: string, disease: string) =>
    getJson<ForecastReasonsResponse>(
      `/api/v2/forecast-reasons${q({ state, district, disease })}`,
    ),
  /** Fresh STATE-WISE dengue (NCVBDC 2021-2026 provisional).
   *  State annual only — never district, never weekly, never fed
   *  to the district forecast. Separate tab, district screens
   *  unchanged. */
  stateDengue: () => getJson<StateDengueResponse>('/api/v2/state-dengue'),
  /** Hospital infrastructure: no state = All-India total. */
  /** Admin-only explicit TEST Telegram (only bypass of test mode). */
  sendTestTelegram: () =>
    postJson<{ status: string; sent: number; recipients: number; message: string }>(
      '/api/v2/admin/test-telegram',
      {},
    ),
  infrastructure: (state?: string) =>
    getJson<{ state: string; infrastructure: Infrastructure | null; note?: string }>(
      `/api/v2/infrastructure${q(state ? { state } : {})}`,
    ),
}

export interface StateDengueYear {
  year: number
  cases: number | null
  deaths: number | null
  provisional: boolean
}

export interface StateDengueResponse {
  status: string
  disease: string
  level: string
  source: string
  source_url: string
  fetched_date: string
  provisional_note: string
  note: string
  years: number[]
  india_totals: (StateDengueYear & { states_reporting: number })[]
  top_states_2025: { state_ut: string; cases: number; deaths: number }[]
  top_states_2026_provisional: { state_ut: string; cases: number; deaths: number }[]
  states: { state_ut: string; years: StateDengueYear[] }[]
}

export interface SyndromeInfo {
  name: string
  presenting_symptom: string
  diseases: string[]
  note: string
  report_rows: number
  total_cases: number
}

export interface SyndromesResponse {
  as_of_date: string | null
  source: string
  syndromes: SyndromeInfo[]
  missing_syndromes: { name: string; presenting_symptom: string; reason: string }[]
  note: string
}

export interface SyndromicTrendsResponse {
  syndrome: string
  state: string
  as_of_date: string | null
  source: string
  epiclim: TrendWeek[]
  clinic: TrendWeek[]
  total_cases_epiclim: number
  trend: string
  spike: boolean
  spike_note: string | null
  note: string
  error?: string
}

export interface OutbreakItem {
  id: string
  kind: 'alert' | 'aes-cluster'
  district: string
  state: string
  disease: string
  start_week: string
  end_week: string
  peak_cases: number | null
  level: string
  status: string
  source: string
  is_test: boolean
  reason: string
}

export interface OutbreaksResponse {
  count: number
  as_of_date: string | null
  source: string
  outbreaks: OutbreakItem[]
  note: string
}

export interface ForecastReasonsResponse {
  state: string
  district: string
  disease: string
  as_of_date: string | null
  reasons: string[]
  source?: string
  note?: string
}

/** Syndrome labels a clinic can file before any diagnosis is made.
 *  These are symptom counts, not diagnoses — see docs/SYNDROMES.md. */
export const CLINIC_SYNDROMES = [
  'Fever (syndrome)',
  'Diarrhoea (syndrome)',
  'Brain fever / AES (syndrome)',
]

// Risk colours — one meaning per colour, same in light and dark.
// Grey is NO DATA, never "safe".
export const RISK_META: Record<
  RiskLevel,
  { label: string; colour: string; fill: string; text: string }
> = {
  high: { label: 'High — act now', colour: '#b42318', fill: '#b42318', text: 'High' },
  watch: { label: 'Watch — rising', colour: '#d97706', fill: '#d97706', text: 'Watch' },
  low: { label: 'Low — within baseline', colour: '#1e7d32', fill: '#1e7d32', text: 'Low' },
  'no-data': { label: 'No data — never safe', colour: '#94a3b8', fill: '#94a3b8', text: 'No data' },
}

/** "2026-12-14" -> "14 Dec 2026". Falls back to the raw string. */
export function fmtDate(d: string | null | undefined): string {
  if (!d) return '—'
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(d)
  if (!m) return d
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
  return `${Number(m[3])} ${months[Number(m[2]) - 1]} ${m[1]}`
}

/** Freshness label: data newer than 14 days is current, older is STALE. */
export function freshness(dateStr: string | null | undefined): { label: string; stale: boolean } {
  if (!dateStr) return { label: 'No date reported', stale: true }
  const t = Date.parse(dateStr)
  if (Number.isNaN(t)) return { label: `Date: ${dateStr}`, stale: true }
  const days = Math.floor((Date.now() - t) / 86_400_000)
  if (days <= 14) return { label: `Current — ${fmtDate(dateStr)} (${days}d ago)`, stale: false }
  return { label: `STALE — ${fmtDate(dateStr)} (${days}d ago)`, stale: true }
}
