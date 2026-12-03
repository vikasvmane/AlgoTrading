import { useCallback, useEffect, useMemo, useState } from 'react'

const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
const SIGNAL_SESSION_KEY = 'kiteconnect.latestSignalScan.v1'
const MY_SIGNAL_SESSION_KEY = 'kiteconnect.latestMySignalScan.v1'
const THEME_STORAGE_KEY = 'kiteconnect.dashboardTheme.v1'
const THEMES = ['dark', 'light', 'colorful']

function savedScan(storageKey) {
  try {
    const saved = JSON.parse(sessionStorage.getItem(storageKey) || 'null')
    return saved?.status === 'complete' && saved?.summary && Array.isArray(saved?.results) ? saved : null
  } catch {
    return null
  }
}

function clearCachedScans() {
  try {
    sessionStorage.removeItem(SIGNAL_SESSION_KEY)
    sessionStorage.removeItem(MY_SIGNAL_SESSION_KEY)
  } catch {
    // Storage may be unavailable; signing out still proceeds.
  }
}

function savedTheme() {
  try {
    const theme = window.localStorage.getItem(THEME_STORAGE_KEY)
    return THEMES.includes(theme) ? theme : 'dark'
  } catch {
    return 'dark'
  }
}

function formatPrice(value) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—'
  return `₹${Number(value).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...options.headers,
    },
    cache: 'no-store',
  })
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    const error = new Error(body.detail || 'Something went wrong. Please try again.')
    error.status = response.status
    throw error
  }
  if (response.status === 204) return null
  return response.json()
}

function SortableHeader({ label, sortKey, sortBy, sortDirection, onSort, numeric = false }) {
  const active = sortBy === sortKey
  return <th className={numeric ? 'number-cell sortable-th' : 'sortable-th'} aria-sort={active ? (sortDirection === 'asc' ? 'ascending' : 'descending') : 'none'}><button type="button" onClick={() => onSort(sortKey)} title={`Sort by ${label}`} className={active ? 'sortable-heading active' : 'sortable-heading'}>{label}<span aria-hidden="true">{active ? (sortDirection === 'asc' ? ' ↑' : ' ↓') : ' ↕'}</span></button></th>
}

function Brand({ compact = false }) {
  return (
    <div className={`brand ${compact ? 'brand--compact' : ''}`} aria-label="Algo Trading">
      <span className="brand-mark" aria-hidden="true"><span /><span /><span /></span>
      {!compact && <span className="brand-name">algo<span>trading</span></span>}
    </div>
  )
}

function Spinner() {
  return <span className="spinner" aria-label="Loading" />
}

function Login({ onLogin }) {
  const [form, setForm] = useState({ api_key: '', api_secret: '', request_token: '' })
  const [provider, setProvider] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let active = true
    request('/api/providers/active')
      .then((details) => { if (active) setProvider(details) })
      .catch((err) => { if (active) setError(err.message) })
    return () => { active = false }
  }, [])

  function update(event) {
    setForm((current) => ({ ...current, [event.target.name]: event.target.value }))
  }

  async function submit(event) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      await request('/api/auth/login', { method: 'POST', body: JSON.stringify({ credentials: form }) })
      clearCachedScans()
      setForm({ api_key: '', api_secret: '', request_token: '' })
      onLogin()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function openProviderLogin() {
    setError('')
    const authorizationWindow = window.open('about:blank', '_blank')
    if (authorizationWindow) authorizationWindow.opener = null
    try {
      const result = await request(`/api/auth/authorize-url?api_key=${encodeURIComponent(form.api_key)}`)
      if (authorizationWindow) authorizationWindow.location = result.url
      else window.location.assign(result.url)
    } catch (err) {
      authorizationWindow?.close()
      setError(err.message)
    }
  }

  const providerName = provider?.name || 'broker'
  const workspaceName = provider?.id === 'upstox' ? 'Upstox' : provider?.id === 'zerodha' ? 'Kite' : 'Trading'

  return (
    <main className="login-page">
      <div className="login-orb login-orb--one" />
      <div className="login-orb login-orb--two" />
      <header className="login-header"><Brand /><span className="secure-label"><span /> PRIVATE SESSION</span></header>
      <section className="login-layout">
        <div className="login-intro">
          <div className="eyebrow"><span className="eyebrow-line" /> YOUR PERSONAL TRADING WORKSPACE</div>
          <h1>One secure connection.<br /><span>Your {workspaceName} workspace.</span></h1>
          <p>Connect your {providerName} account to view your profile and trading access in one calm, focused place.</p>
          <div className="intro-footnote"><span className="lock-icon">⌑</span> Your session token stays on this device.</div>
        </div>
        <form className="login-card" onSubmit={submit}>
          <div className="card-topline"><span className="card-kicker">ACCOUNT ACCESS</span><span className="card-step">01 <i /> 01</span></div>
          <h2>Welcome back</h2>
          <p className="card-subtitle">Enter your {providerName} app details to continue.</p>
          <label className="field">
            <span>API key</span>
            <input autoComplete="off" autoCapitalize="none" name="api_key" value={form.api_key} onChange={update} placeholder="Enter your API key" required />
          </label>
          <label className="field">
            <span>API secret</span>
            <input autoComplete="off" name="api_secret" type="password" value={form.api_secret} onChange={update} placeholder="Enter your API secret" required />
          </label>
          <label className="field">
            <span>{provider?.authorization_code_label || 'Request token'}</span>
            <input autoComplete="off" autoCapitalize="none" name="request_token" type="password" value={form.request_token} onChange={update} placeholder={`Paste the ${provider?.authorization_code_label?.toLowerCase() || 'request token'}`} required />
          </label>
          <button className="secondary-button" type="button" onClick={openProviderLogin} disabled={!provider || !form.api_key || busy}>
            Open {providerName} login <span aria-hidden="true">↗</span>
          </button>
          {error && <div className="form-error" role="alert">{error}</div>}
          <button className="primary-button" type="submit" disabled={busy}>
            {busy ? <><Spinner /> Connecting securely</> : <>Connect to {providerName} <span aria-hidden="true">↗</span></>}
          </button>
          <div className="form-note"><span className="shield">◈</span><span>Your API secret is used only for this exchange and is never saved.</span></div>
        </form>
      </section>
      <footer className="login-footer"><span>BUILT FOR YOUR LOCAL WORKSPACE</span><span>{providerName.toUpperCase()}</span></footer>
    </main>
  )
}

function Overview({ profile, onOpenUser }) {
  const firstName = profile?.user_name?.split(' ')[0]
  return (
    <section className="overview-view">
      <div className="welcome-panel">
        <div className="welcome-copy">
          <div className="eyebrow"><span className="eyebrow-line" /> WORKSPACE OVERVIEW</div>
          <h1>{firstName ? `Good to see you, ${firstName}.` : 'Your trading workspace is ready.'}</h1>
          <p>Your local connection is active. Your access token is stored securely on this device.</p>
          <button className="subtle-button" onClick={onOpenUser}>View account profile <span aria-hidden="true">→</span></button>
        </div>
        <div className="welcome-visual" aria-hidden="true"><div className="visual-ring visual-ring--outer" /><div className="visual-ring visual-ring--inner" /><div className="visual-core"><span className="brand-mark"><span /><span /><span /></span></div><span className="visual-spark visual-spark--a" /><span className="visual-spark visual-spark--b" /></div>
      </div>
      <div className="overview-grid">
        <article className="info-tile"><div className="tile-icon tile-icon--mint">↗</div><div className="tile-label">CONNECTION</div><div className="tile-value">Active</div><div className="tile-detail"><span className="online-dot" /> {profile?.provider_name || 'Provider'} session ready</div></article>
        <article className="info-tile"><div className="tile-icon tile-icon--blue">◉</div><div className="tile-label">ACCOUNT</div><div className="tile-value">{profile?.user_id || 'Connected'}</div><div className="tile-detail">Your {profile?.provider_name || 'broker'} profile</div></article>
        <article className="info-tile"><div className="tile-icon tile-icon--violet">⌘</div><div className="tile-label">ACCESS</div><div className="tile-value">{profile?.products?.length ?? '—'} products</div><div className="tile-detail">Available on this account</div></article>
      </div>
      <div className="privacy-strip"><span className="privacy-icon">✳</span><span><strong>Private by design.</strong> Your provider access token stays in the local backend and is never sent to the browser.</span></div>
    </section>
  )
}

function UserTab({ profile, loading, error, onRetry }) {
  if (loading) return <div className="profile-state"><Spinner /><span>Loading your broker profile…</span></div>
  if (error) return <div className="profile-state profile-state--error"><div className="state-icon">!</div><h2>Profile unavailable</h2><p>{error}</p><button className="secondary-button" onClick={onRetry}>Try again</button></div>
  if (!profile) return null
  return (
    <section className="user-view">
      <div className="section-heading"><div><div className="eyebrow"><span className="eyebrow-line" /> ACCOUNT DETAILS</div><h1>Your profile</h1><p>Information returned by your {profile.provider_name || 'broker'} account.</p></div><span className="profile-badge"><span className="online-dot" /> CONNECTED</span></div>
      <div className="profile-card">
        <div className="profile-identity"><div className="avatar">{(profile.user_name || 'U').trim().charAt(0).toUpperCase()}</div><div><div className="identity-overline">{(profile.provider_name || 'BROKER').toUpperCase()} ACCOUNT</div><h2>{profile.user_name || 'Broker user'}</h2><span className="identity-id">User ID <strong>{profile.user_id || '—'}</strong></span></div></div>
        <div className="profile-divider" />
        <div className="profile-access-grid">
          <AccessList title="Products" description="Enabled on your account" values={profile.products} empty="No products listed" />
          <AccessList title="Exchanges" description="Available exchanges" values={profile.exchanges} empty="No exchanges listed" />
        </div>
      </div>
      <p className="profile-footnote"><span>ⓘ</span> Profile details are fetched securely from the local FastAPI service.</p>
    </section>
  )
}

function SignalsTab() {
  const [job, setJob] = useState(() => savedScan(SIGNAL_SESSION_KEY))
  const [inputs, setInputs] = useState(() => ({
    short_period: String(job?.summary?.short_period ?? 6),
    long_period: String(job?.summary?.long_period ?? 30),
    lookback_days: String(job?.summary?.lookback_days ?? 90),
    max_stocks: String(job?.summary?.max_stocks ?? 25),
  }))
  const [jobId, setJobId] = useState('')
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState('')
  const [direction, setDirection] = useState('All signals')
  const [search, setSearch] = useState('')
  const [sortBy, setSortBy] = useState('crossover_date')
  const [sortDirection, setSortDirection] = useState('desc')
  const isScanning = job?.status === 'queued' || job?.status === 'running'
  const summary = job?.summary
  const results = job?.results || []
  const highlights = job?.highlights
  const visibleResults = useMemo(() => {
    const query = search.trim().toLowerCase()
    const filtered = results.filter((row) => {
      const matchesDirection = direction === 'All signals' || row.crossover_type === direction
      const matchesSearch = !query || row.ticker.toLowerCase().includes(query) || row.company.toLowerCase().includes(query)
      return matchesDirection && matchesSearch
    })
    const valueFor = (row) => ({
      rank: row.rank, ticker: row.ticker, company: row.company, crossover_type: row.crossover_type,
      action_label: row.action_label, crossover_date: row.crossover_date, close: row.entry_reference,
      atr: row.atr, stop_price: row.stop_price, target_1: row.target_1, target_2: row.target_2,
      sma_short: row.sma_short, sma_long: row.sma_long,
    })
    return filtered.sort((a, b) => {
      const left = valueFor(a)[sortBy]
      const right = valueFor(b)[sortBy]
      const factor = sortDirection === 'asc' ? 1 : -1
      if (left == null) return 1
      if (right == null) return -1
      if (typeof left === 'string') return factor * left.localeCompare(right || '') || a.ticker.localeCompare(b.ticker)
      return factor * (Number(left) - Number(right)) || a.ticker.localeCompare(b.ticker)
    })
  }, [results, direction, search, sortBy, sortDirection])

  useEffect(() => {
    if (!jobId) return undefined
    let active = true
    let timer
    const poll = async () => {
      try {
        const next = await request(`/api/signals/scans/${jobId}`)
        if (!active) return
        setJob((current) => ({
          ...current,
          ...next,
          summary: next.summary ?? current?.summary,
          results: next.results ?? current?.results,
          highlights: next.highlights ?? current?.highlights,
        }))
        if (next.status === 'queued' || next.status === 'running') timer = setTimeout(poll, 1000)
      } catch (err) {
        if (active) setError(err.message)
      }
    }
    poll()
    return () => { active = false; clearTimeout(timer) }
  }, [jobId])

  useEffect(() => {
    if (job?.status !== 'complete' || !job.summary || !Array.isArray(job.results)) return
    try {
      sessionStorage.setItem(SIGNAL_SESSION_KEY, JSON.stringify(job))
    } catch {
      // Keep the current page usable when browser session storage is unavailable or full.
    }
  }, [job])

  function toggleSort(key) {
    if (sortBy === key) setSortDirection((current) => current === 'asc' ? 'desc' : 'asc')
    else { setSortBy(key); setSortDirection(key === 'ticker' || key === 'company' || key === 'crossover_type' ? 'asc' : 'desc') }
  }

  function chooseSignalsSort(value) {
    const mappings = { newest: ['crossover_date', 'desc'], oldest: ['crossover_date', 'asc'], ticker: ['ticker', 'asc'], close_high: ['close', 'desc'], close_low: ['close', 'asc'] }
    if (!mappings[value]) return
    const [key, direction] = mappings[value]
    setSortBy(key); setSortDirection(direction)
  }

  function update(event) {
    setInputs((current) => ({ ...current, [event.target.name]: event.target.value }))
  }

  async function startScan() {
    setError('')
    if (Number(inputs.short_period) >= Number(inputs.long_period)) {
      setError('Short SMA must be smaller than Long SMA.')
      return
    }
    setStarting(true)
    try {
      const response = await request('/api/signals/scans', {
        method: 'POST',
        body: JSON.stringify({
          short_period: Number(inputs.short_period),
          long_period: Number(inputs.long_period),
          lookback_days: Number(inputs.lookback_days),
          max_stocks: Number(inputs.max_stocks),
        }),
      })
      setJob((current) => ({ ...current, status: 'queued', message: 'Preparing your scan…', progress: 0, processed: 0, total: 0 }))
      setJobId(response.job_id)
    } catch (err) {
      setError(err.message)
    } finally {
      setStarting(false)
    }
  }

  async function generate(event) {
    event.preventDefault()
    await startScan()
  }

  const refreshedAt = summary?.as_of
    ? new Date(summary.as_of).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })
    : null

  return (
    <section className="signals-view">
      <div className="section-heading signals-heading"><div><div className="eyebrow"><span className="eyebrow-line" /> MARKET SCANNER</div><h1>Signals</h1><p>Find recent moving average crossovers across the Nifty 100.</p></div><div className="signals-heading-actions"><div className="last-refreshed" aria-live="polite"><span>LAST REFRESHED</span><strong>{refreshedAt || 'No scan yet'}</strong></div><button className="secondary-button refresh-button" type="button" onClick={startScan} disabled={starting || isScanning} title="Fetch the latest completed daily candles and refresh signals">{starting || isScanning ? <><Spinner /> Refreshing</> : <>↻ <span>Refresh</span></>}</button><span className="signal-universe"><span className="universe-dot" /> NIFTY 100</span></div></div>

      <form className="scanner-controls" onSubmit={generate}>
        <div className="scanner-control-heading"><div><h2>Scanner settings</h2><p>Choose the moving average periods and recent signal window.</p></div><span className="control-hint">DAILY CANDLES</span></div>
        <div className="scanner-fields">
          <label className="scanner-field"><span>Short SMA</span><div className="number-wrap"><input name="short_period" type="number" min="2" max="100" step="1" required value={inputs.short_period} onChange={update} /><small>days</small></div><em>Fast moving average</em></label>
          <label className="scanner-field"><span>Long SMA</span><div className="number-wrap"><input name="long_period" type="number" min="3" max="250" step="1" required value={inputs.long_period} onChange={update} /><small>days</small></div><em>Slow moving average</em></label>
          <label className="scanner-field"><span>Lookback days</span><div className="number-wrap"><input name="lookback_days" type="number" min="1" max="365" step="1" required value={inputs.lookback_days} onChange={update} /><small>days</small></div><em>Recent crossover window</em></label>
          <label className="scanner-field"><span>Max stocks</span><div className="number-wrap"><input name="max_stocks" type="number" min="1" max="100" step="1" required value={inputs.max_stocks} onChange={update} /><small>rows</small></div><em>Top ranked results</em></label>
          <button className="primary-button generate-button" type="submit" disabled={starting || isScanning}>{starting ? <><Spinner /> Starting</> : isScanning ? <><Spinner /> Scanning</> : <>Generate signals <span aria-hidden="true">↗</span></>}</button>
        </div>
        <div className="scanner-caption"><span className="caption-info">ⓘ</span> Daily historical candles are checked for the full index. Results show each stock’s latest crossover in the selected lookback window.</div>
      </form>

      {error && <div className="scan-error" role="alert"><span>!</span>{error}</div>}

      {isScanning && <div className="scan-progress-card" aria-live="polite"><div className="progress-top"><div className="progress-spinner"><Spinner /></div><div className="progress-copy"><strong>{job.message || 'Scanning Nifty 100 stocks…'}</strong><span>{job.total ? `${job.processed} of ${job.total} symbols checked` : 'Preparing the official constituent list'}</span></div><span className="progress-percent">{job.progress || 0}%</span></div><div className="progress-track"><span style={{ width: `${job.progress || 0}%` }} /></div><p>Historical requests follow the selected provider’s configured rate. A full universe scan may take around half a minute.</p></div>}

      {job?.status === 'error' && <div className="scan-error scan-error--job" role="alert"><span>!</span><div><strong>Scan could not be completed</strong><p>{job.message}</p></div></div>}

      {summary && <div className="signals-summary"><div><span className="summary-value">{summary.signals_found}</span><span className="summary-label">signals found</span></div><div><span className="summary-value">{summary.matched}<small> / {summary.constituents}</small></span><span className="summary-label">stocks scanned</span></div><div className="summary-asof"><span>Updated {new Date(summary.as_of).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })}</span>{summary.failed > 0 && <span className="skipped-note">{summary.failed} historical requests unavailable</span>}</div></div>}
      {summary?.data_quality && <div className={`data-quality-card ${summary.data_quality.status}`} role="status"><div className="quality-heading"><span className="quality-indicator" /><strong>{summary.data_quality.status === 'partial' ? 'DATA QUALITY · REVIEW' : 'DATA QUALITY · GOOD'}</strong><span>Latest candle: {summary.data_quality.latest_available_candle_date || 'not available'}</span></div><p>Requested through {summary.data_quality.requested_through_date}. {summary.data_quality.symbols_with_history} of {summary.matched} mapped instruments returned usable history.</p>{summary.data_quality.warnings.length > 0 && <ul>{summary.data_quality.warnings.map((warning, index) => <li key={`${index}-${warning}`}>{warning}</li>)}</ul>}<details><summary>Source and calculation details</summary><div className="quality-details"><span>Constituents: official Nifty 100 CSV, fetched {summary.data_provenance?.universe?.retrieved_at ? new Date(summary.data_provenance.universe.retrieved_at).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }) : 'time unavailable'}.</span><span>Instrument master: {summary.data_provenance?.instrument_master?.cache_status || 'source unavailable'}; fetched {summary.data_provenance?.instrument_master?.retrieved_at ? new Date(summary.data_provenance.instrument_master.retrieved_at).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }) : 'time unavailable'}.</span><span>Daily candles: {summary.data_provenance?.historical_candles?.source || 'selected provider'}; retrieved {summary.data_provenance?.historical_candles?.retrieved_at ? new Date(summary.data_provenance.historical_candles.retrieved_at).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }) : 'time unavailable'}. Corporate-action adjustments are provider-managed and not independently verified.</span><span>Universe membership is current at scan time. Historical membership and survivorship-safe backtests are not supported.</span></div></details></div>}

      {summary && <>
        <div className="signal-guide"><div className="guide-heading"><span className="guide-icon">i</span><div><h2>How to read these signals</h2><p>Research factors · SMA crossover + ATR risk levels · no orders are submitted.</p></div></div><div className="guide-directions"><div><span className="guide-indicator bullish-dot" /><p><strong>BUY candidate</strong> — a bullish crossover: the short SMA crossed above the long SMA. Review it as a possible long-entry setup; it is not an instruction to buy.</p></div><div><span className="guide-indicator bearish-dot" /><p><strong>SELL / EXIT review</strong> — a bearish crossover: the short SMA crossed below the long SMA. Review existing long exposure; the app does not read positions, open shorts, or issue a sell order.</p></div></div><div className="levels-method"><strong>Reference levels:</strong> entry reference is the crossover candle close. Stop uses {summary.stop_atr_multiple} × Wilder ATR({summary.atr_period}); Target 1 is {summary.target_r_multiples[0]}R and Target 2 is {summary.target_r_multiples[1]}R, where 1R is the distance from reference close to stop. Bearish targets are downside scenario levels, not a short recommendation or an exit price.</div><div className="guide-footer">Only completed daily candles are scanned; today’s candle is excluded. These levels are formula-based research estimates, not tested or guaranteed outcomes. Review your goals, risk tolerance, the broader trend, volume, and other company information before making an independent decision. Possible future confirmations include relative volume, RSI/ADX trend strength, and market/sector breadth; these are not part of the current signal.</div></div>

        <div className="shortlists-heading"><div><div className="eyebrow"><span className="eyebrow-line" /> RECENT SIGNALS</div><h2>Top 3 to review</h2><p>Separate shortlists ranked by the newest crossover date.</p></div></div>
        <div className="shortlists-grid"><SignalShortlist title="Bullish signals" subtitle="Potential upward momentum to research" signals={highlights?.bullish || []} direction="bullish" /><SignalShortlist title="Bearish signals" subtitle="Potential weakness to review" signals={highlights?.bearish || []} direction="bearish" /></div>
      </>}

      <div className="signals-results-heading"><div><h2>Signal candidates and reference levels</h2><p>{summary ? `Ranked by most recent crossover · Showing up to ${summary.max_stocks}` : 'Results will appear here after you generate signals.'}</p></div>{summary && <span className="result-count">{visibleResults.length} of {results.length}</span>}</div>
      {summary && <div className="signals-toolbar"><label className="filter-search"><span aria-hidden="true">⌕</span><input aria-label="Search ticker or company" placeholder="Search ticker or company" value={search} onChange={(event) => setSearch(event.target.value)} /></label><label className="filter-select"><span>Signal</span><select value={direction} onChange={(event) => setDirection(event.target.value)}><option>All signals</option><option>Bullish</option><option>Bearish</option></select></label><label className="filter-select sort-select"><span>Sort by</span><select value={sortBy === 'crossover_date' ? (sortDirection === 'asc' ? 'oldest' : 'newest') : sortBy === 'close' ? (sortDirection === 'asc' ? 'close_low' : 'close_high') : ['newest','oldest','ticker','close_high','close_low'].includes(sortBy) ? sortBy : 'custom'} onChange={(event) => chooseSignalsSort(event.target.value)}><option value="newest">Newest crossover</option><option value="oldest">Oldest crossover</option><option value="ticker">Ticker A–Z</option><option value="close_high">Close: high to low</option><option value="close_low">Close: low to high</option><option value="custom">Selected column</option></select></label></div>}
      {visibleResults.length > 0 ? <div className="signals-table-wrap"><table className="signals-table"><thead><tr><SortableHeader label="Rank" sortKey="rank" {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label="Ticker" sortKey="ticker" {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label="Company" sortKey="company" {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label="Crossover" sortKey="crossover_type" {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label="Signal" sortKey="action_label" {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label="Crossover date" sortKey="crossover_date" {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label="Close / ref" sortKey="close" numeric {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label={`ATR ${summary.atr_period}`} sortKey="atr" numeric {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label="Stop" sortKey="stop_price" numeric {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label={`Target ${summary.target_r_multiples[0]}R`} sortKey="target_1" numeric {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label={`Target ${summary.target_r_multiples[1]}R`} sortKey="target_2" numeric {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label={`SMA ${summary.short_period}`} sortKey="sma_short" numeric {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label={`SMA ${summary.long_period}`} sortKey="sma_long" numeric {...{sortBy,sortDirection}} onSort={toggleSort} /></tr></thead><tbody>{visibleResults.map((row) => <tr key={`${row.ticker}-${row.crossover_date}`}><td><span className="rank-badge">{String(row.rank).padStart(2, '0')}</span></td><td><strong className="ticker">{row.ticker}</strong></td><td className="company-cell">{row.company}</td><td><span className={`crossover-pill ${row.crossover_type.toLowerCase()}`}><span>{row.crossover_type === 'Bullish' ? '↗' : '↘'}</span>{row.crossover_type}</span></td><td><span className={`signal-action ${row.crossover_type === 'Bullish' ? 'buy-action' : 'sell-action'}`}>{row.action_label}</span></td><td className="date-cell">{new Date(`${row.crossover_date}T00:00:00`).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' })}</td><td className="number-cell">{formatPrice(row.entry_reference)}</td><td className="number-cell muted-number">{formatPrice(row.atr)}</td><td className="number-cell level-stop">{formatPrice(row.stop_price)}</td><td className="number-cell level-target">{formatPrice(row.target_1)}</td><td className="number-cell level-target">{formatPrice(row.target_2)}</td><td className="number-cell muted-number">{formatPrice(row.sma_short)}</td><td className="number-cell muted-number">{formatPrice(row.sma_long)}</td></tr>)}</tbody></table></div> : summary && results.length > 0 ? <div className="no-signals"><span className="no-signal-mark">⌁</span><h3>No results match these filters</h3><p>Clear the search or choose a different signal direction.</p></div> : summary ? <div className="no-signals"><span className="no-signal-mark">⌁</span><h3>No crossovers in this window</h3><p>Try increasing Lookback days or generating a new scan after the next market session.</p></div> : !isScanning && job?.status !== 'error' && <div className="signals-empty"><div className="empty-chart" aria-hidden="true"><span /><span /><span /><span /><span /><i /></div><h3>Your signal list starts here</h3><p>Generate a scan to find bullish and bearish crossovers in Nifty 100 stocks.</p></div>}
      {summary && <p className="signals-disclaimer">BUY and SELL/EXIT labels are strategy candidates; the bearish label does not confirm a holding or open a short. Stop and target prices use the signal close, not an actual fill, and are not personalized recommendations. ATR-based levels are illustrative and have not been validated by backtesting. <a href="https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins-47" target="_blank" rel="noreferrer">Read about performance claims</a>.</p>}

      <div className="signals-source"><span>DATA SOURCES</span><span><a href="https://www.niftyindices.com/indices/equity/broad-based-indices/nifty-100" target="_blank" rel="noreferrer">NSE Indices · Nifty 100</a><i />{summary?.data_provenance?.historical_candles?.source || 'Selected provider'} · Daily candles</span></div>
    </section>
  )
}


function MySignalTab() {
  const [job, setJob] = useState(() => savedScan(MY_SIGNAL_SESSION_KEY))
  const [inputs, setInputs] = useState(() => ({
    short_period: String(job?.summary?.short_period ?? 6),
    long_period: String(job?.summary?.long_period ?? 30),
    lookback_days: String(job?.summary?.lookback_days ?? 90),
    max_stocks: String(job?.summary?.max_stocks ?? 100),
  }))
  const [jobId, setJobId] = useState('')
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState('')
  const isScanning = job?.status === 'queued' || job?.status === 'running'
  const summary = job?.summary
  const results = job?.results || []
  const [search, setSearch] = useState('')
  const [sortBy, setSortBy] = useState('crossover_date')
  const [sortDirection, setSortDirection] = useState('desc')
  const visibleResults = useMemo(() => {
    const query = search.trim().toLowerCase()
    const filtered = results.filter((row) => !query || row.ticker.toLowerCase().includes(query) || (row.company || '').toLowerCase().includes(query))
    const valueFor = (row) => ({
      ticker: row.ticker, company: row.company, holding_quantity: row.holding_quantity,
      average_price: row.average_price, last_price: row.last_price, portfolio_pnl: row.portfolio_pnl,
      action_label: row.crossover_type === 'Bullish' ? 'BUY MORE REVIEW' : row.crossover_type === 'Bearish' ? 'SELL / EXIT REVIEW' : row.signal_state,
      crossover_date: row.crossover_date, close: row.crossover_type ? row.entry_reference : row.close,
      sma_short: row.sma_short, sma_long: row.sma_long, atr: row.atr, stop_price: row.stop_price,
      target_1: row.target_1, target_2: row.target_2,
    })
    return filtered.sort((a, b) => {
      const left = valueFor(a)[sortBy], right = valueFor(b)[sortBy]
      const factor = sortDirection === 'asc' ? 1 : -1
      if (left == null) return 1
      if (right == null) return -1
      if (typeof left === 'string') return factor * left.localeCompare(right || '') || a.ticker.localeCompare(b.ticker)
      return factor * (Number(left) - Number(right)) || a.ticker.localeCompare(b.ticker)
    })
  }, [results, search, sortBy, sortDirection])

  useEffect(() => {
    if (!jobId) return undefined
    let active = true
    let timer
    const poll = async () => {
      try {
        const next = await request(`/api/signals/scans/${jobId}`)
        if (!active) return
        setJob((current) => ({ ...current, ...next, summary: next.summary ?? current?.summary, results: next.results ?? current?.results, highlights: next.highlights ?? current?.highlights }))
        if (next.status === 'queued' || next.status === 'running') timer = setTimeout(poll, 1000)
      } catch (err) {
        if (active) setError(err.message)
      }
    }
    poll()
    return () => { active = false; clearTimeout(timer) }
  }, [jobId])

  useEffect(() => {
    if (job?.status !== 'complete' || !job.summary || !Array.isArray(job.results)) return
    try {
      sessionStorage.setItem(MY_SIGNAL_SESSION_KEY, JSON.stringify(job))
    } catch {
      // Keep the current page usable when browser session storage is unavailable or full.
    }
  }, [job])

  function toggleSort(key) {
    if (sortBy === key) setSortDirection((current) => current === 'asc' ? 'desc' : 'asc')
    else { setSortBy(key); setSortDirection(['ticker', 'company', 'action_label'].includes(key) ? 'asc' : 'desc') }
  }

  function choosePortfolioSort(value) {
    const mappings = { newest: ['crossover_date', 'desc'], ticker: ['ticker', 'asc'], pnl_high: ['portfolio_pnl', 'desc'], pnl_low: ['portfolio_pnl', 'asc'] }
    if (!mappings[value]) return
    const [key, direction] = mappings[value]
    setSortBy(key); setSortDirection(direction)
  }

  function update(event) {
    setInputs((current) => ({ ...current, [event.target.name]: event.target.value }))
  }

  async function refresh(event) {
    event?.preventDefault()
    setError('')
    if (Number(inputs.short_period) >= Number(inputs.long_period)) {
      setError('Short SMA must be smaller than Long SMA.')
      return
    }
    setStarting(true)
    try {
      const response = await request('/api/signals/my-stocks/scans', {
        method: 'POST',
        body: JSON.stringify({
          short_period: Number(inputs.short_period),
          long_period: Number(inputs.long_period),
          lookback_days: Number(inputs.lookback_days),
          max_stocks: Number(inputs.max_stocks),
        }),
      })
      setJob((current) => ({ ...current, status: 'queued', message: 'Loading your broker holdings…', progress: 0, processed: 0, total: 0 }))
      setJobId(response.job_id)
    } catch (err) {
      setError(err.message)
    } finally {
      setStarting(false)
    }
  }

  const refreshedAt = summary?.as_of ? new Date(summary.as_of).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }) : null
  const quality = summary?.data_quality

  return (
    <section className="signals-view my-signal-view">
      <div className="section-heading signals-heading"><div><div className="eyebrow"><span className="eyebrow-line" /> PORTFOLIO REVIEW · MY STOCKS</div><h1>My Signal</h1><p>Review SMA crossover signals alongside your current broker NSE equity holdings.</p></div><div className="signals-heading-actions"><div className="last-refreshed"><span>LAST REFRESHED</span><strong>{refreshedAt || 'Not refreshed yet'}</strong></div><button className="secondary-button refresh-button" type="button" onClick={refresh} disabled={starting || isScanning}>{starting || isScanning ? <><Spinner /> Refreshing</> : <>↻ <span>Refresh</span></>}</button></div></div>

      <div className="signal-guide portfolio-guide"><div className="guide-heading"><span className="guide-icon">i</span><div><h2>How to use My Signal</h2><p>Portfolio review factors · SMA + ATR risk levels · read-only, no orders.</p></div></div><div className="guide-directions"><div><span className="guide-indicator bullish-dot" /><p><strong>BUY MORE review</strong> — a fresh bullish crossover in a stock you hold. Treat it as a reason to review, not a recommendation to add shares.</p></div><div><span className="guide-indicator bearish-dot" /><p><strong>SELL / EXIT review</strong> — a fresh bearish crossover. Review the holding and your own plan; no sell order is placed.</p></div></div><div className="levels-method"><strong>How each factor contributes:</strong> SMA crossover labels identify recent direction; ATR(14) sets historical reference risk levels; </div><div className="guide-footer">The broker holdings API supplies long-term equity holdings. P&amp;L and last price come from the holdings response. SMA/ATR reference levels use completed daily candles at the crossover, not your average cost or an actual fill. The last completed scan is cached in this browser tab's session storage to avoid repeat API calls; it is cleared when the tab session ends or storage is cleared. Volume confirmation, RSI/ADX, market breadth, and sector-relative strength are possible future filters and are not yet included.</div></div>

      <form className="scanner-controls" onSubmit={refresh}><div className="scanner-control-heading"><div><h2>Signal settings</h2><p>Use the same crossover and ATR method as the Nifty 100 scanner.</p></div><span className="control-hint">DAILY CANDLES</span></div><div className="scanner-fields my-signal-fields"><label className="scanner-field"><span>Short SMA</span><div className="number-wrap"><input name="short_period" type="number" min="2" max="100" required value={inputs.short_period} onChange={update} /><small>days</small></div></label><label className="scanner-field"><span>Long SMA</span><div className="number-wrap"><input name="long_period" type="number" min="3" max="250" required value={inputs.long_period} onChange={update} /><small>days</small></div></label><label className="scanner-field"><span>Lookback days</span><div className="number-wrap"><input name="lookback_days" type="number" min="1" max="365" required value={inputs.lookback_days} onChange={update} /><small>days</small></div></label><label className="scanner-field"><span>Max stocks</span><div className="number-wrap"><input name="max_stocks" type="number" min="1" max="100" required value={inputs.max_stocks} onChange={update} /><small>rows</small></div></label><button className="primary-button generate-button" type="submit" disabled={starting || isScanning}>{starting ? <><Spinner /> Starting</> : isScanning ? <><Spinner /> Scanning</> : <>Run My Signal <span aria-hidden="true">↗</span></>}</button></div><div className="scanner-caption"><span className="caption-info">ⓘ</span> My Signal reads your long-term broker NSE equity holdings and applies the same SMA and ATR calculations. BSE-only holdings are excluded from this scanner.</div></form>

      {error && <div className="scan-error" role="alert"><span>!</span>{error}</div>}
      {isScanning && <div className="scan-progress-card" aria-live="polite"><div className="progress-top"><div className="progress-spinner"><Spinner /></div><div className="progress-copy"><strong>{job.message || 'Reviewing your holdings…'}</strong><span>{job.total ? `${job.processed} of ${job.total} stocks checked` : 'Loading broker holdings and daily candles'}</span></div><span className="progress-percent">{job.progress || 0}%</span></div><div className="progress-track"><span style={{ width: `${job.progress || 0}%` }} /></div><p>Historical requests follow the selected provider’s configured rate.</p></div>}
      {job?.status === 'error' && <div className="scan-error scan-error--job" role="alert"><span>!</span><div><strong>Portfolio review could not be completed</strong><p>{job.message}</p></div></div>}
      {summary && <div className="signals-summary"><div><span className="summary-value">{summary.portfolio?.holding_count ?? summary.constituents}</span><span className="summary-label">NSE holdings</span></div><div><span className="summary-value">{summary.signals_found}</span><span className="summary-label">fresh crossovers</span></div><div className="summary-asof"><span>Updated {refreshedAt}</span><span className="skipped-note">Broker holdings snapshot · {summary.portfolio?.unsupported_exchange_holdings || 0} non-NSE holdings excluded</span></div></div>}
      {quality && <div className={`data-quality-card ${quality.status}`} role="status"><div className="quality-heading"><span className="quality-indicator" /><strong>{quality.status === 'partial' ? 'DATA QUALITY · REVIEW' : 'DATA QUALITY · GOOD'}</strong><span>Latest candle: {quality.latest_available_candle_date || 'not available'}</span></div><p>Requested through {quality.requested_through_date}. {quality.symbols_with_history} of {summary.matched} mapped holdings returned usable history.</p>{quality.warnings.length > 0 && <ul>{quality.warnings.map((warning, index) => <li key={`${index}-${warning}`}>{warning}</li>)}</ul>}</div>}
      {summary && <><div className="shortlists-heading"><div><div className="eyebrow"><span className="eyebrow-line" /> PORTFOLIO REVIEW</div><h2>Top 5 to review</h2><p>Five newest eligible crossover dates in each direction, limited to stocks you hold.</p></div></div><div className="shortlists-grid"><SignalShortlist title="BUY MORE reviews" subtitle="Bullish crossovers in current holdings" signals={job?.highlights?.bullish || []} direction="bullish" limit={5} buyLabel="BUY MORE REVIEW" /><SignalShortlist title="SELL / EXIT reviews" subtitle="Bearish crossovers in current holdings" signals={job?.highlights?.bearish || []} direction="bearish" limit={5} buyLabel="SELL / EXIT" /></div></>}
      <div className="signals-results-heading"><div><h2>Your holdings and signals</h2><p>Fresh crossovers first; holdings without a recent crossover remain visible for context.</p></div>{summary && <span className="result-count">{visibleResults.length} stocks</span>}</div>
      {summary && <div className="signals-toolbar"><label className="filter-search"><span aria-hidden="true">⌕</span><input aria-label="Search your holdings" placeholder="Search ticker or company" value={search} onChange={(event) => setSearch(event.target.value)} /></label><label className="filter-select sort-select"><span>Sort by</span><select value={sortBy === 'crossover_date' ? 'newest' : sortBy === 'portfolio_pnl' ? (sortDirection === 'asc' ? 'pnl_low' : 'pnl_high') : ['newest','ticker','pnl_high','pnl_low'].includes(sortBy) ? sortBy : 'custom'} onChange={(event) => choosePortfolioSort(event.target.value)}><option value="newest">Fresh crossover first</option><option value="ticker">Ticker A–Z</option><option value="pnl_high">P&amp;L: high to low</option><option value="pnl_low">P&amp;L: low to high</option><option value="custom">Selected column</option></select></label></div>}
      {visibleResults.length > 0 ? <div className="signals-table-wrap"><table className="signals-table my-signal-table"><thead><tr><SortableHeader label="Ticker" sortKey="ticker" {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label="Company" sortKey="company" {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label="Shares" sortKey="holding_quantity" numeric {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label="Avg cost" sortKey="average_price" numeric {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label="Provider last price" sortKey="last_price" numeric {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label="Provider P&L" sortKey="portfolio_pnl" numeric {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label="Portfolio signal" sortKey="action_label" {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label="Cross date" sortKey="crossover_date" {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label="Latest / signal close" sortKey="close" numeric {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label={`SMA ${summary.short_period}`} sortKey="sma_short" numeric {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label={`SMA ${summary.long_period}`} sortKey="sma_long" numeric {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label={`ATR ${summary.atr_period}`} sortKey="atr" numeric {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label="Stop" sortKey="stop_price" numeric {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label={`Target ${summary.target_r_multiples[0]}R`} sortKey="target_1" numeric {...{sortBy,sortDirection}} onSort={toggleSort} /><SortableHeader label={`Target ${summary.target_r_multiples[1]}R`} sortKey="target_2" numeric {...{sortBy,sortDirection}} onSort={toggleSort} /></tr></thead><tbody>{visibleResults.map((row) => { const bullish = row.crossover_type === 'Bullish'; const bearish = row.crossover_type === 'Bearish'; return <tr key={row.ticker}><td><strong className="ticker">{row.ticker}</strong></td><td className="company-cell">{row.company || row.ticker}</td><td className="number-cell">{row.holding_quantity ?? '—'}</td><td className="number-cell">{formatPrice(row.average_price)}</td><td className="number-cell">{formatPrice(row.last_price)}</td><td className={`number-cell ${Number(row.portfolio_pnl) >= 0 ? 'level-target' : 'level-stop'}`}>{formatPrice(row.portfolio_pnl)}</td><td><span className={`signal-action ${bullish ? 'buy-action' : bearish ? 'sell-action' : ''}`}>{bullish ? 'BUY MORE REVIEW' : bearish ? 'SELL / EXIT REVIEW' : row.signal_state || 'No recent crossover'}</span></td><td className="date-cell">{row.crossover_date ? new Date(`${row.crossover_date}T00:00:00`).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' }) : '—'}</td><td className="number-cell">{formatPrice(row.crossover_type ? row.entry_reference : row.close)}</td><td className="number-cell muted-number">{formatPrice(row.sma_short)}</td><td className="number-cell muted-number">{formatPrice(row.sma_long)}</td><td className="number-cell muted-number">{formatPrice(row.atr)}</td><td className="number-cell level-stop">{formatPrice(row.crossover_type ? row.stop_price : null)}</td><td className="number-cell level-target">{formatPrice(row.crossover_type ? row.target_1 : null)}</td><td className="number-cell level-target">{formatPrice(row.crossover_type ? row.target_2 : null)}</td></tr>})}</tbody></table></div> : summary ? <div className="signals-empty"><h3>{summary.portfolio?.holding_count === 0 ? 'No NSE equity holdings found' : 'No holdings to display'}</h3><p>{summary.portfolio?.unsupported_exchange_holdings ? 'Your current holdings are outside the NSE equity scanner scope.' : 'Refresh after your account has eligible NSE equity holdings.'}</p></div> : !isScanning && <div className="signals-empty"><h3>No My Signal scan loaded</h3><p>Select Refresh to load your current broker holdings and signals.</p></div>}
      {summary && <p className="signals-disclaimer">My Signal is a read-only research view. BUY MORE and SELL / EXIT labels are strategy review prompts, not personal recommendations or guaranteed outcomes. Portfolio P&amp;L and last price are supplied by your broker; crossover levels use a historical signal candle and do not consider your portfolio risk, taxes, costs, or goals. No orders are submitted.</p>}
    </section>
  )
}

function SignalShortlist({ title, subtitle, signals, direction, limit = 3, buyLabel }) {
  return <article className={`shortlist-card ${direction}`}><div className="shortlist-head"><div><h3>{title}</h3><p>{subtitle}</p></div><span className={`shortlist-count ${direction}`}>{signals.length}/{limit}</span></div>{signals.length ? <ol>{signals.map((signal) => <li key={`${signal.ticker}-${signal.crossover_date}`}><span className="shortlist-rank">{signal.rank}</span><span className="shortlist-company"><strong>{signal.ticker}</strong><small>{signal.company}</small></span><span className={`shortlist-action ${direction}`}>{buyLabel || (direction === 'bullish' ? 'BUY' : 'EXIT REVIEW')}</span><span className="shortlist-date">{new Date(`${signal.crossover_date}T00:00:00`).toLocaleDateString('en-IN', { day: '2-digit', month: 'short' })}</span></li>)}</ol> : <div className="shortlist-empty">No {direction} crossovers in this window.</div>}<div className="shortlist-note">Ranked by crossover date · for review</div></article>
}

function AccessList({ title, description, values = [], empty }) {
  return (
    <div className="access-list"><div className="access-heading"><div><h3>{title}</h3><p>{description}</p></div><span className="access-count">{values.length}</span></div>
      {values.length ? <div className="chip-list">{values.map((value) => <span className="access-chip" key={value}><span className="chip-dot" />{value}</span>)}</div> : <div className="empty-list">{empty}</div>}
    </div>
  )
}

function Dashboard({ onLogout }) {
  const [tab, setTab] = useState('Overview')
  const [theme, setTheme] = useState(savedTheme)
  const [profile, setProfile] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const loadProfile = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const data = await request('/api/profile')
      setProfile(data)
    } catch (err) {
      setError(err.message)
      if (err.status === 401) {
        await request('/api/auth/session', { method: 'DELETE' }).catch(() => {})
        clearCachedScans()
        onLogout()
      }
    } finally {
      setLoading(false)
    }
  }, [onLogout])

  useEffect(() => { loadProfile() }, [loadProfile])

  useEffect(() => {
    try { window.localStorage.setItem(THEME_STORAGE_KEY, theme) } catch { /* preference stays in memory if storage is unavailable */ }
  }, [theme])

  async function signOut() {
    try { await request('/api/auth/session', { method: 'DELETE' }) } catch { /* still return to login */ }
    clearCachedScans()
    onLogout()
  }

  return (
    <div className="dashboard-shell" data-theme={theme}>
      <header className="app-header">
        <div className="header-brand"><Brand /><span className="header-divider" /><span className="workspace-label">WORKSPACE</span></div>
        <div className="header-actions"><span className="connection-pill"><span className="online-dot" /> Connected</span><label className="theme-select"><span>Theme</span><select aria-label="Color theme" value={theme} onChange={(event) => setTheme(event.target.value)}><option value="dark">Dark</option><option value="light">Light</option><option value="colorful">Colorful</option></select></label><button className="signout-button" onClick={signOut}><span className="signout-icon">↗</span> Sign out</button></div>
      </header>
      <main className="dashboard-main">
        <div className="dashboard-top"><div className="breadcrumb">KITE CONNECT <span>/</span> ACCOUNT</div><div className="local-label"><span className="local-dot" /> LOCAL SESSION</div></div>
        <nav className="tabs" aria-label="Dashboard sections" role="tablist">
          {['Overview', 'User', 'Signals', 'My Signal'].map((item) => <button key={item} role="tab" aria-selected={tab === item} className={`tab-button ${tab === item ? 'is-active' : ''}`} onClick={() => setTab(item)}><span className="tab-icon">{item === 'Overview' ? '◫' : item === 'User' ? '◉' : item === 'Signals' ? '⌁' : '◎'}</span>{item}</button>)}
        </nav>
        {tab === 'Overview' && <Overview profile={profile} onOpenUser={() => setTab('User')} />}
        {tab === 'User' && <UserTab profile={profile} loading={loading} error={error} onRetry={loadProfile} />}
        <div className={tab === 'Signals' ? '' : 'tab-hidden'}><SignalsTab /></div>
        {tab === 'My Signal' && <MySignalTab />}
        <footer className="app-footer"><span><Brand compact /> <span>PRIVATE LOCAL WORKSPACE</span></span><span>POWERED BY KITE CONNECT</span></footer>
      </main>
    </div>
  )
}

export default function App() {
  const [state, setState] = useState('checking')
  const refreshAuth = useCallback(async () => {
    try {
      const data = await request('/api/auth/status')
      setState(data.authenticated ? 'authenticated' : 'anonymous')
    } catch {
      setState('offline')
    }
  }, [])

  useEffect(() => { refreshAuth() }, [refreshAuth])

  if (state === 'checking') return <main className="loading-screen"><Brand /><Spinner /></main>
  if (state === 'authenticated') return <Dashboard onLogout={() => setState('anonymous')} />
  return <Login onLogin={() => setState('authenticated')} />
}
