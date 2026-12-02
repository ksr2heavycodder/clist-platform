import { useEffect, useState } from 'react'
import './App.css'

const API_URL =
  import.meta.env.VITE_API_URL || 'https://clist-platform.onrender.com'

function extractErrorMessage(data, fallback = 'Something went wrong.') {
  if (!data) return fallback
  if (Array.isArray(data.detail)) {
    return data.detail.map((item) => item.msg || String(item)).join(', ')
  }
  return data.detail || data.message || fallback
}

function formatRequestError(err, fallback = 'Unable to connect to the server.') {
  if (err?.name === 'AbortError') {
    return `Request timed out waiting for ${API_URL}. External platform APIs may be busy — please try again.`
  }
  if (err?.message === 'Failed to fetch') {
    return `Cannot reach backend server at ${API_URL}. The server may be waking up or blocked by CORS — please retry in a few seconds.`
  }
  return err?.message || fallback
}

const SAMPLE_CSV_TEMPLATE = [
  'platform,title,tags,difficulty,verdict,date',
  'leetcode,Two Sum,Arrays;Hash Table,Easy,AC,2026-01-15',
  'leetcode,Longest Increasing Subsequence,Dynamic Programming;Binary Search,Medium,WA,2026-01-16',
  'codechef,Chef and Strings,Strings;Greedy,Easy,AC,2026-01-18',
  'geeksforgeeks,Detect Cycle in a Directed Graph,Graphs;DFS,Medium,AC,2026-01-20',
].join('\n')

const menuItems = [
  {
    section: 'WORKSPACE',
    items: [
      { name: 'Dashboard', icon: '▦' },
      { name: 'My Profiles', icon: '◎' },
      { name: 'Analytics', icon: '▥' },
      { name: 'Contests', icon: '◷' },
    ],
  },
  {
    section: 'INTELLIGENCE',
    items: [
      { name: 'AI Recommendations', icon: '✧' },
      { name: 'Skill Analysis', icon: '⌘' },
      { name: 'Performance', icon: '↗' },
    ],
  },
  {
    section: 'ACCOUNT',
    items: [{ name: 'Settings', icon: '⚙' }],
  },
]

function App() {
  const [user, setUser] = useState(null)
  const [token, setToken] = useState(() => localStorage.getItem('clist_token'))
  const [loading, setLoading] = useState(true)
  const [active, setActive] = useState('Dashboard')

  const [authMode, setAuthMode] = useState('login')
  const [formData, setFormData] = useState({
    full_name: '',
    username: '',
    email: '',
    password: '',
  })
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [submitting, setSubmitting] = useState(false)

  // Coding platform profiles
  const [profiles, setProfiles] = useState([])
  const [profilesLoading, setProfilesLoading] = useState(false)
  const [profileError, setProfileError] = useState('')
  const [profileSuccess, setProfileSuccess] = useState('')
  const [profileSubmitting, setProfileSubmitting] = useState(false)
  const [syncingProfileId, setSyncingProfileId] = useState(null)

  // Bulk CSV import state
  const [csvFile, setCsvFile] = useState(null)
  const [csvFileKey, setCsvFileKey] = useState(0)
  const [csvUploading, setCsvUploading] = useState(false)
  const [csvError, setCsvError] = useState('')
  const [csvSuccess, setCsvSuccess] = useState('')

  // Account Settings state
  const [settingsProfile, setSettingsProfile] = useState({
    full_name: '',
    username: '',
    bio: '',
  })
  const [settingsSaving, setSettingsSaving] = useState(false)
  const [settingsError, setSettingsError] = useState('')
  const [settingsSuccess, setSettingsSuccess] = useState('')

  const [passwordForm, setPasswordForm] = useState({
    current_password: '',
    new_password: '',
    confirm_password: '',
  })
  const [passwordSaving, setPasswordSaving] = useState(false)
  const [passwordError, setPasswordError] = useState('')
  const [passwordSuccess, setPasswordSuccess] = useState('')

  const [profileForm, setProfileForm] = useState({
    platform: 'codeforces',
    username: '',
    problems_solved: '',
    current_rating: '',
    max_rating: '',
    contests_participated: '',
  })

  // Analytics, Skills, Performance, Contests & AI states
  const [overviewData, setOverviewData] = useState(null)
  const [activityData, setActivityData] = useState(null)
  const [weaknessData, setWeaknessData] = useState(null)
  const [ratingData, setRatingData] = useState(null)
  const [contestsData, setContestsData] = useState(null)

  const [aiSkillData, setAiSkillData] = useState(null)
  const [aiPerfData, setAiPerfData] = useState(null)
  const [aiRecData, setAiRecData] = useState(null)
  const [recFilters, setRecFilters] = useState({
    max_recommendations: 10,
    focus_weak_topics: true,
    platform_filter: '',
  })
  const [recLoading, setRecLoading] = useState(false)

  const [analyticsLoading, setAnalyticsLoading] = useState(false)
  const [analyticsError, setAnalyticsError] = useState('')

  useEffect(() => {
    async function verifyToken() {
      if (!token) {
        setLoading(false)
        return
      }

      try {
        const response = await fetch(`${API_URL}/api/auth/me`, {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        })

        if (!response.ok) {
          throw new Error('Session expired')
        }

        const userData = await response.json()
        setUser(userData)
      } catch {
        localStorage.removeItem('clist_token')
        setToken(null)
        setUser(null)
      } finally {
        setLoading(false)
      }
    }

    verifyToken()
  }, [token])

  function handleInputChange(event) {
    const { name, value } = event.target
    setFormData((previous) => ({
      ...previous,
      [name]: value,
    }))
  }

  async function handleAuthSubmit(event) {
    event.preventDefault()
    setError('')
    setSuccess('')
    setSubmitting(true)

    const isRegister = authMode === 'register'
    const endpoint = isRegister ? '/api/auth/register' : '/api/auth/login'

    const payload = isRegister
      ? {
          full_name: formData.full_name,
          username: formData.username || undefined,
          email: formData.email,
          password: formData.password,
        }
      : {
          email: formData.email,
          password: formData.password,
        }

    try {
      const response = await fetch(`${API_URL}${endpoint}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(payload),
      })

      const data = await response.json()

      if (!response.ok) {
        const message = Array.isArray(data.detail)
          ? data.detail.map((item) => item.msg).join(', ')
          : data.detail || 'Something went wrong. Please try again.'

        throw new Error(message)
      }

      if (isRegister) {
        setSuccess('Account created successfully! Please login.')
        setAuthMode('login')
        setFormData((previous) => ({
          ...previous,
          full_name: '',
          username: '',
          password: '',
        }))
      } else {
        localStorage.setItem('clist_token', data.access_token)
        setUser(data.user)
        setToken(data.access_token)
      }
    } catch (err) {
      setError(formatRequestError(err, 'Unable to connect to the server.'))
    } finally {
      setSubmitting(false)
    }
  }

  function handleLogout() {
    localStorage.removeItem('clist_token')
    setToken(null)
    setUser(null)
    setActive('Dashboard')
    setAuthMode('login')
    setFormData({
      full_name: '',
      username: '',
      email: '',
      password: '',
    })
    setError('')
    setSuccess('')
    setProfiles([])
    setProfileError('')
    setProfileSuccess('')
    setSyncingProfileId(null)
    setCsvFile(null)
    setCsvError('')
    setCsvSuccess('')
    setSettingsError('')
    setSettingsSuccess('')
    setPasswordForm({
      current_password: '',
      new_password: '',
      confirm_password: '',
    })
    setPasswordError('')
    setPasswordSuccess('')
    setOverviewData(null)
    setActivityData(null)
    setWeaknessData(null)
    setRatingData(null)
    setContestsData(null)
    setAiSkillData(null)
    setAiPerfData(null)
    setAiRecData(null)
  }

  // Fetch all connected coding profiles
  const fetchProfiles = async () => {
    if (!token) return

    setProfilesLoading(true)
    setProfileError('')

    try {
      const response = await fetch(`${API_URL}/api/profiles`, {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      })

      const data = await response.json().catch(() => ({}))

      if (!response.ok) {
        throw new Error(extractErrorMessage(data, 'Failed to load profiles'))
      }

      setProfiles(Array.isArray(data) ? data : data.profiles || [])
    } catch (err) {
      setProfileError(formatRequestError(err, 'Failed to load profiles'))
    } finally {
      setProfilesLoading(false)
    }
  }

  // Fetch AI Recommendations
  const fetchRecommendations = async (customFilters = recFilters) => {
    if (!token) return

    setRecLoading(true)
    try {
      const payload = {
        max_recommendations: Number(customFilters.max_recommendations) || 10,
        focus_weak_topics: Boolean(customFilters.focus_weak_topics),
      }
      if (customFilters.platform_filter) {
        payload.platform_filter = customFilters.platform_filter
      }

      const response = await fetch(`${API_URL}/api/ai/recommendations`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(payload),
      })

      if (response.ok) {
        setAiRecData(await response.json())
      }
    } catch (err) {
      setAnalyticsError(
        formatRequestError(err, 'Failed to load AI recommendations')
      )
    } finally {
      setRecLoading(false)
    }
  }

  // Fetch Analytics, Skills, Ratings, Contests & AI Endpoints
  const fetchIntelligenceData = async () => {
    if (!token) return

    setAnalyticsLoading(true)
    setAnalyticsError('')

    const headers = { Authorization: `Bearer ${token}` }

    try {
      const [
        overviewRes,
        activityRes,
        weaknessRes,
        ratingsRes,
        contestsRes,
        aiSkillRes,
        aiPerfRes,
      ] = await Promise.all([
        fetch(`${API_URL}/api/analytics/overview`, { headers }),
        fetch(`${API_URL}/api/analytics/activity?days=365`, { headers }),
        fetch(`${API_URL}/api/analytics/weaknesses`, { headers }),
        fetch(`${API_URL}/api/analytics/ratings`, { headers }),
        fetch(`${API_URL}/api/contests/upcoming`, { headers }),
        fetch(`${API_URL}/api/ai/skill-analysis`, { headers }),
        fetch(`${API_URL}/api/ai/performance`, { headers }),
      ])

      if (overviewRes.ok) setOverviewData(await overviewRes.json())
      if (activityRes.ok) setActivityData(await activityRes.json())
      if (weaknessRes.ok) setWeaknessData(await weaknessRes.json())
      if (ratingsRes.ok) setRatingData(await ratingsRes.json())
      if (contestsRes.ok) setContestsData(await contestsRes.json())
      if (aiSkillRes.ok) setAiSkillData(await aiSkillRes.json())
      if (aiPerfRes.ok) setAiPerfData(await aiPerfRes.json())

      await fetchRecommendations(recFilters)
    } catch (err) {
      setAnalyticsError(formatRequestError(err, 'Failed to load analytics data'))
    } finally {
      setAnalyticsLoading(false)
    }
  }

  // Connect a coding platform profile
  const connectProfile = async (e) => {
    e.preventDefault()

    if (!profileForm.username.trim()) {
      setProfileError('Please enter your platform username')
      return
    }

    setProfileSubmitting(true)
    setProfileError('')
    setProfileSuccess('')

    try {
      const manualData = {}
      const fields = [
        'problems_solved',
        'current_rating',
        'max_rating',
        'contests_participated',
      ]

      fields.forEach((field) => {
        if (profileForm[field] !== '') {
          manualData[field] = Number(profileForm[field])
        }
      })

      const payload = {
        platform: profileForm.platform,
        username: profileForm.username.trim(),
      }

      if (Object.keys(manualData).length > 0) {
        payload.manual_data = manualData
      }

      const response = await fetch(`${API_URL}/api/profiles/connect`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(payload),
      })

      const data = await response.json().catch(() => ({}))

      if (!response.ok) {
        throw new Error(extractErrorMessage(data, 'Failed to connect profile'))
      }

      if (data.sync_error) {
        setProfileSuccess(
          `Profile @${data.platform_username} connected. Note: ${data.sync_error}`
        )
      } else {
        setProfileSuccess(
          `Profile @${data.platform_username} connected successfully!`
        )
      }

      setProfileForm({
        platform: 'codeforces',
        username: '',
        problems_solved: '',
        current_rating: '',
        max_rating: '',
        contests_participated: '',
      })

      await fetchProfiles()
      await fetchIntelligenceData()
    } catch (err) {
      setProfileError(formatRequestError(err, 'Failed to connect profile'))
    } finally {
      setProfileSubmitting(false)
    }
  }

  // Delete a connected profile
  const deleteProfile = async (profileId) => {
    if (!window.confirm('Are you sure you want to disconnect this profile?')) {
      return
    }

    try {
      const response = await fetch(`${API_URL}/api/profiles/${profileId}`, {
        method: 'DELETE',
        headers: {
          Authorization: `Bearer ${token}`,
        },
      })

      const data =
        response.status === 204
          ? {}
          : await response.json().catch(() => ({}))

      if (!response.ok) {
        throw new Error(data.detail || 'Failed to disconnect profile')
      }

      setProfileSuccess('Profile disconnected successfully!')
      await fetchProfiles()
      await fetchIntelligenceData()
    } catch (err) {
      setProfileError(err.message)
    }
  }

  // Sync a connected profile
  const syncProfile = async (profileId) => {
    setProfileError('')
    setProfileSuccess('')
    setSyncingProfileId(profileId)

    try {
      const response = await fetch(
        `${API_URL}/api/profiles/${profileId}/sync`,
        {
          method: 'POST',
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      )

      const data = await response.json().catch(() => ({}))

      if (!response.ok) {
        throw new Error(extractErrorMessage(data, 'Profile sync failed'))
      }

      const subsCount = data.submissions_fetched ?? 0
      const ratingsCount = data.ratings_fetched ?? 0
      const feedbackMsg = `${data.message || 'Sync completed.'} (submissions_fetched: ${subsCount}, ratings_fetched: ${ratingsCount})`

      if (data.status === 'failed') {
        setProfileError(feedbackMsg)
      } else {
        setProfileSuccess(feedbackMsg)
      }

      await fetchProfiles()
      await fetchIntelligenceData()
    } catch (err) {
      setProfileError(formatRequestError(err, 'Profile sync failed'))
    } finally {
      setSyncingProfileId(null)
    }
  }

  // Download sample CSV template
  const handleDownloadSampleCsv = () => {
    const blob = new Blob([`${SAMPLE_CSV_TEMPLATE}\n`], {
      type: 'text/csv;charset=utf-8;',
    })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = 'clist_submissions_template.csv'
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    URL.revokeObjectURL(url)
  }

  // Upload CSV file for bulk submission import
  const handleCsvUpload = async (e) => {
    e.preventDefault()
    setCsvError('')
    setCsvSuccess('')

    if (!csvFile) {
      setCsvError('Please select a .csv file to upload.')
      return
    }

    setCsvUploading(true)
    try {
      const body = new FormData()
      body.append('file', csvFile)

      const response = await fetch(`${API_URL}/api/profiles/import-csv`, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
        },
        body,
      })

      const data = await response.json().catch(() => ({}))

      if (!response.ok) {
        throw new Error(
          extractErrorMessage(data, 'Failed to import CSV submissions.')
        )
      }

      setCsvSuccess(
        `${data.message || 'CSV import completed.'} (${data.imported ?? 0} submission(s) imported)`
      )
      setCsvFile(null)
      setCsvFileKey((k) => k + 1)

      await fetchProfiles()
      await fetchIntelligenceData()
    } catch (err) {
      setCsvError(formatRequestError(err, 'Failed to upload CSV file.'))
    } finally {
      setCsvUploading(false)
    }
  }

  // Update profile display name / username / bio
  const handleUpdateProfileSettings = async (e) => {
    e.preventDefault()
    setSettingsError('')
    setSettingsSuccess('')

    if (
      !settingsProfile.full_name.trim() ||
      settingsProfile.full_name.trim().length < 2
    ) {
      setSettingsError('Display name must be at least 2 characters.')
      return
    }

    setSettingsSaving(true)
    try {
      const payload = {
        full_name: settingsProfile.full_name.trim(),
        username: settingsProfile.username.trim() || undefined,
        bio: settingsProfile.bio.trim(),
      }

      const response = await fetch(`${API_URL}/api/auth/me`, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(payload),
      })

      const data = await response.json().catch(() => ({}))
      if (!response.ok) {
        throw new Error(extractErrorMessage(data, 'Failed to update profile.'))
      }

      setUser(data)
      setSettingsSuccess('Profile details updated successfully!')
    } catch (err) {
      setSettingsError(formatRequestError(err, 'Unable to update profile.'))
    } finally {
      setSettingsSaving(false)
    }
  }

  // Change account password
  const handleChangePassword = async (e) => {
    e.preventDefault()
    setPasswordError('')
    setPasswordSuccess('')

    if (passwordForm.new_password !== passwordForm.confirm_password) {
      setPasswordError('New password and confirmation do not match.')
      return
    }

    if (
      passwordForm.new_password.length < 8 ||
      !/[A-Z]/.test(passwordForm.new_password) ||
      !/[a-z]/.test(passwordForm.new_password) ||
      !/\d/.test(passwordForm.new_password)
    ) {
      setPasswordError(
        'New password must be at least 8 characters and include uppercase, lowercase, and a digit.'
      )
      return
    }

    setPasswordSaving(true)
    try {
      const response = await fetch(`${API_URL}/api/auth/change-password`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          current_password: passwordForm.current_password,
          new_password: passwordForm.new_password,
        }),
      })

      const data = await response.json().catch(() => ({}))
      if (!response.ok) {
        throw new Error(
          extractErrorMessage(data, 'Failed to change password.')
        )
      }

      setPasswordSuccess(data.message || 'Password updated successfully!')
      setPasswordForm({
        current_password: '',
        new_password: '',
        confirm_password: '',
      })
    } catch (err) {
      setPasswordError(formatRequestError(err, 'Unable to change password.'))
    } finally {
      setPasswordSaving(false)
    }
  }

  useEffect(() => {
    if (user) {
      setSettingsProfile({
        full_name: user.full_name || '',
        username: user.username || '',
        bio: user.bio || '',
      })
    }
  }, [user])

  useEffect(() => {
    if (user && token) {
      fetchProfiles()
      fetchIntelligenceData()
    }
  }, [user, token])

  if (loading) {
    return (
      <div className="auth-loading">
        <div className="brand-icon">C</div>
        <p>Loading CList...</p>
      </div>
    )
  }

  if (!user) {
    return (
      <div className="auth-page">
        <div className="auth-decoration auth-decoration-one" />
        <div className="auth-decoration auth-decoration-two" />

        <div className="auth-brand">
          <div className="brand-icon">C</div>
          <div>
            <h2>
              CList<span>.</span>
            </h2>
            <small>CODING INTELLIGENCE</small>
          </div>
        </div>

        <div className="auth-card">
          <div className="auth-heading">
            <p className="eyebrow">CODING INTELLIGENCE PLATFORM</p>
            <h1>
              {authMode === 'login' ? 'Welcome back' : 'Create your account'}
            </h1>
            <p>
              {authMode === 'login'
                ? 'Login to continue your coding journey.'
                : 'Start tracking your coding progress with CList.'}
            </p>
          </div>

          <div className="auth-tabs">
            <button
              type="button"
              className={authMode === 'login' ? 'selected' : ''}
              onClick={() => {
                setAuthMode('login')
                setError('')
                setSuccess('')
              }}
            >
              Login
            </button>
            <button
              type="button"
              className={authMode === 'register' ? 'selected' : ''}
              onClick={() => {
                setAuthMode('register')
                setError('')
                setSuccess('')
              }}
            >
              Register
            </button>
          </div>

          {error && <div className="auth-message error-message">{error}</div>}
          {success && (
            <div className="auth-message success-message">{success}</div>
          )}

          <form onSubmit={handleAuthSubmit} className="auth-form">
            {authMode === 'register' && (
              <>
                <label htmlFor="full_name">Full Name</label>
                <input
                  id="full_name"
                  name="full_name"
                  type="text"
                  autoComplete="name"
                  placeholder="Enter your full name"
                  value={formData.full_name}
                  onChange={handleInputChange}
                  minLength={2}
                  maxLength={100}
                  required
                />

                <label htmlFor="username">Username (Optional)</label>
                <input
                  id="username"
                  name="username"
                  type="text"
                  autoComplete="username"
                  placeholder="Choose a username"
                  value={formData.username}
                  onChange={handleInputChange}
                  minLength={3}
                  maxLength={50}
                />
              </>
            )}

            <label htmlFor="email">Email Address</label>
            <input
              id="email"
              name="email"
              type="email"
              autoComplete="email"
              placeholder="Enter your email"
              value={formData.email}
              onChange={handleInputChange}
              required
            />

            <label htmlFor="password">Password</label>
            <input
              id="password"
              name="password"
              type="password"
              autoComplete={
                authMode === 'login' ? 'current-password' : 'new-password'
              }
              placeholder="Enter your password"
              value={formData.password}
              onChange={handleInputChange}
              minLength={8}
              required
            />

            {authMode === 'register' && (
              <p className="password-hint">
                Password must contain uppercase, lowercase and a number.
              </p>
            )}

            <button
              type="submit"
              className="auth-submit"
              disabled={submitting}
            >
              {submitting
                ? 'Please wait...'
                : authMode === 'login'
                  ? 'Login to CList'
                  : 'Create Account'}
            </button>
          </form>

          <p className="auth-switch">
            {authMode === 'login'
              ? "Don't have an account?"
              : 'Already have an account?'}
            <button
              type="button"
              onClick={() => {
                setAuthMode(authMode === 'login' ? 'register' : 'login')
                setError('')
                setSuccess('')
              }}
            >
              {authMode === 'login' ? 'Register' : 'Login'}
            </button>
          </p>
        </div>

        <p className="auth-footer">
          © 2026 CList · Coding Intelligence Platform
        </p>
      </div>
    )
  }

  const displayName = user.full_name || user.username || 'User'
  const initials = displayName.charAt(0).toUpperCase()

  const monthlySummary = activityData?.monthly_summary || []
  const maxMonthlyTotal = Math.max(
    1,
    ...monthlySummary.map((m) => m.total || 0)
  )
  const upcomingContests = contestsData?.contests || []

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">C</div>
          <div>
            <h2>
              CList<span>.</span>
            </h2>
            <small>CODING INTELLIGENCE</small>
          </div>
        </div>

        <div className="workspace-label">YOUR WORKSPACE</div>

        {menuItems.map((group) => (
          <div className="menu-group" key={group.section}>
            <p className="menu-heading">{group.section}</p>
            {group.items.map((item) => (
              <button
                key={item.name}
                className={`menu-item ${active === item.name ? 'active' : ''}`}
                onClick={() => setActive(item.name)}
              >
                <span className="menu-icon">{item.icon}</span>
                {item.name}
                {item.name === 'AI Recommendations' && (
                  <span className="new-tag">AI</span>
                )}
              </button>
            ))}
          </div>
        ))}

        <div className="sidebar-bottom">
          <div className="upgrade-card">
            <div className="upgrade-icon">✧</div>
            <strong>Level up your coding</strong>
            <p>Track your progress and improve every day.</p>
          </div>

          <div className="user-card">
            <div className="avatar">{initials}</div>
            <div className="user-details">
              <strong>{displayName}</strong>
              <small>{user.email}</small>
            </div>
          </div>

          <button className="logout-button" onClick={handleLogout}>
            ↪ &nbsp; Logout
          </button>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div>
            <span className="breadcrumb">Workspace / </span>
            <strong>{active}</strong>
          </div>
          <div className="topbar-right">
            <span className="status-dot"></span>
            <span>Local Development</span>
            <div className="top-avatar">{initials}</div>
          </div>
        </header>

        <div className="page-content">
          <div className="welcome-row">
            <div>
              <p className="eyebrow">YOUR CODING JOURNEY</p>
              <h1>
                {active === 'Dashboard' ? `Welcome, ${displayName}` : active}
              </h1>
              <p className="subtitle">
                {active === 'Dashboard'
                  ? 'Your coding progress, all in one place.'
                  : `Explore your ${active.toLowerCase()} workspace.`}
              </p>
            </div>
            <button
              className="date-button"
              onClick={fetchIntelligenceData}
              disabled={analyticsLoading}
            >
              {analyticsLoading ? '↻ Refreshing...' : '↻ Refresh Data'}
            </button>
          </div>

          {analyticsError && (
            <div className="auth-message error-message">{analyticsError}</div>
          )}

          {active === 'Dashboard' ? (
            <>
              <div className="stats-grid">
                {[
                  [
                    'TOTAL PROBLEMS',
                    overviewData
                      ? overviewData.total_problems_solved
                      : profiles.reduce(
                          (sum, p) => sum + (p.problems_solved || 0),
                          0
                        ),
                    'Across connected platforms',
                    '◈',
                  ],
                  [
                    'TOTAL SUBMISSIONS',
                    overviewData
                      ? overviewData.total_submissions
                      : profiles.reduce(
                          (sum, p) => sum + (p.total_submissions || 0),
                          0
                        ),
                    'Your coding activity',
                    '↗',
                  ],
                  [
                    'CONTESTS JOINED',
                    overviewData
                      ? overviewData.total_contests_participated
                      : profiles.reduce(
                          (sum, p) => sum + (p.contests_participated || 0),
                          0
                        ),
                    'Competition history',
                    '◷',
                  ],
                  [
                    'CONNECTED PLATFORMS',
                    String(
                      overviewData
                        ? overviewData.platforms_connected
                        : profiles.length
                    ),
                    profiles.length > 0
                      ? 'Active coding profiles'
                      : 'Connect your profiles',
                    '◎',
                  ],
                ].map(([label, value, description, icon]) => (
                  <div className="stat-card" key={label}>
                    <div className="stat-top">
                      <span>{label}</span>
                      <span className="stat-icon">{icon}</span>
                    </div>
                    <h2>{value}</h2>
                    <p>{description}</p>
                  </div>
                ))}
              </div>

              <div className="dashboard-grid">
                <section className="panel activity-panel">
                  <div className="panel-heading">
                    <div>
                      <h3>Coding Activity</h3>
                      <p>
                        {activityData && activityData.total_submissions > 0
                          ? `${activityData.total_submissions} submissions · ${activityData.current_streak}d current streak`
                          : 'Your submission activity will appear here.'}
                      </p>
                    </div>
                    <button onClick={() => setActive('Analytics')}>
                      Details ↗
                    </button>
                  </div>

                  {monthlySummary.length > 0 ? (
                    <div className="monthly-bars">
                      {monthlySummary.slice(-6).map((item) => (
                        <div
                          className="monthly-bar-row"
                          key={`${item.year}-${item.month}`}
                        >
                          <span>
                            {item.month_name.slice(0, 3)} {item.year}
                          </span>
                          <div className="bar-track">
                            <div
                              className="bar-fill"
                              style={{
                                width: `${Math.round((item.total / maxMonthlyTotal) * 100)}%`,
                              }}
                            />
                          </div>
                          <strong>{item.total} sub</strong>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="empty-chart">
                      <div className="chart-symbol">▥</div>
                      <strong>No activity data yet</strong>
                      <p>
                        Sync a platform like Codeforces to see submission
                        trends.
                      </p>
                    </div>
                  )}
                </section>

                <section className="panel platforms-panel">
                  <div className="panel-heading">
                    <div>
                      <h3>Connected Platforms</h3>
                      <p>Your coding profiles</p>
                    </div>
                    <button onClick={() => setActive('My Profiles')}>
                      View all ↗
                    </button>
                  </div>

                  {['Codeforces', 'LeetCode', 'CodeChef'].map((name, index) => {
                    const linked = profiles.find(
                      (p) => p.platform?.slug === name.toLowerCase()
                    )
                    return (
                      <div className="platform-row" key={name}>
                        <div className={`platform-logo platform-${index}`}>
                          {name[0]}
                        </div>
                        <div className="platform-info">
                          <strong>{name}</strong>
                          <small>
                            {linked
                              ? `@${linked.platform_username} · ${linked.problems_solved || 0} solved`
                              : 'Not connected'}
                          </small>
                        </div>
                        <span className="connect-label">
                          {linked ? 'Connected' : 'Not linked'}
                        </span>
                      </div>
                    )
                  })}
                </section>
              </div>

              <div className="dashboard-grid bottom-grid">
                <section className="panel">
                  <div className="panel-heading">
                    <div>
                      <h3>AI Skill Insights</h3>
                      <p>Understand your strengths and weaknesses.</p>
                    </div>
                    <button onClick={() => setActive('Skill Analysis')}>
                      Analyze ↗
                    </button>
                  </div>

                  {weaknessData?.data_sufficient ? (
                    <div className="topic-chips">
                      {weaknessData.strong_topics.slice(0, 3).map((t) => (
                        <span className="topic-chip strong" key={t.tag_slug}>
                          ✓ {t.tag_name} ({Math.round(t.success_rate)}%)
                        </span>
                      ))}
                      {weaknessData.weak_topics.slice(0, 3).map((t) => (
                        <span className="topic-chip weak" key={t.tag_slug}>
                          ! {t.tag_name} ({Math.round(t.success_rate)}%)
                        </span>
                      ))}
                    </div>
                  ) : (
                    <div className="empty-small">
                      {weaknessData?.insufficient_reason ||
                        'Sync your Codeforces profile to unlock topic analysis.'}
                    </div>
                  )}
                </section>

                <section className="panel">
                  <div className="panel-heading">
                    <div>
                      <h3>Upcoming Contests</h3>
                      <p>Stay ready for your next challenge.</p>
                    </div>
                    <button onClick={() => setActive('Contests')}>
                      View all ↗
                    </button>
                  </div>

                  {upcomingContests.length > 0 ? (
                    <div className="connected-list">
                      {upcomingContests.slice(0, 2).map((c) => (
                        <div className="platform-row" key={c.id}>
                          <div className="platform-info">
                            <strong>{c.name}</strong>
                            <small>
                              {c.platform} ·{' '}
                              {new Date(c.start_time).toLocaleString()}
                            </small>
                          </div>
                          <a
                            className="contest-link"
                            href={c.url}
                            target="_blank"
                            rel="noreferrer"
                          >
                            Open ↗
                          </a>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="empty-small">
                      {contestsData?.source_error ||
                        'No upcoming contests loaded yet.'}
                    </div>
                  )}
                </section>
              </div>
            </>
          ) : active === 'My Profiles' ? (
            <div className="section-stack">
              <div className="profiles-layout">
                <section className="panel">
                  <div className="panel-heading">
                    <div>
                      <h3>Connect Profile</h3>
                      <p>Link your coding accounts</p>
                    </div>
                  </div>

                  {profileError && (
                    <div className="auth-message error-message">
                      {profileError}
                    </div>
                  )}
                  {profileSuccess && (
                    <div className="auth-message success-message">
                      {profileSuccess}
                    </div>
                  )}

                  <form onSubmit={connectProfile} className="profile-form">
                    <label htmlFor="profile-platform">Platform</label>
                    <select
                      id="profile-platform"
                      value={profileForm.platform}
                      onChange={(e) =>
                        setProfileForm({
                          ...profileForm,
                          platform: e.target.value,
                        })
                      }
                    >
                      <option value="codeforces">Codeforces (Auto API)</option>
                      <option value="leetcode">LeetCode (Auto / Manual)</option>
                      <option value="codechef">CodeChef (Manual Entry)</option>
                    </select>

                    <label htmlFor="profile-username">Platform Username</label>
                    <input
                      id="profile-username"
                      type="text"
                      placeholder="e.g. tourist"
                      value={profileForm.username}
                      onChange={(e) =>
                        setProfileForm({
                          ...profileForm,
                          username: e.target.value,
                        })
                      }
                      required
                    />

                    <p className="profile-note">
                      {profileForm.platform === 'codeforces'
                        ? 'Codeforces stats fetch automatically via official API.'
                        : profileForm.platform === 'leetcode'
                          ? 'LeetCode tries auto-fetch (profile, contest history & recent AC tags), or enter manual stats below.'
                          : 'CodeChef requires manual stats entry below.'}
                    </p>

                    <div className="manual-fields-grid">
                      <div>
                        <label htmlFor="problems_solved">Problems Solved</label>
                        <input
                          id="problems_solved"
                          type="number"
                          min="0"
                          placeholder="Optional"
                          value={profileForm.problems_solved}
                          onChange={(e) =>
                            setProfileForm({
                              ...profileForm,
                              problems_solved: e.target.value,
                            })
                          }
                        />
                      </div>

                      <div>
                        <label htmlFor="current_rating">Current Rating</label>
                        <input
                          id="current_rating"
                          type="number"
                          min="0"
                          placeholder="Optional"
                          value={profileForm.current_rating}
                          onChange={(e) =>
                            setProfileForm({
                              ...profileForm,
                              current_rating: e.target.value,
                            })
                          }
                        />
                      </div>

                      <div>
                        <label htmlFor="max_rating">Max Rating</label>
                        <input
                          id="max_rating"
                          type="number"
                          min="0"
                          placeholder="Optional"
                          value={profileForm.max_rating}
                          onChange={(e) =>
                            setProfileForm({
                              ...profileForm,
                              max_rating: e.target.value,
                            })
                          }
                        />
                      </div>

                      <div>
                        <label htmlFor="contests_participated">Contests</label>
                        <input
                          id="contests_participated"
                          type="number"
                          min="0"
                          placeholder="Optional"
                          value={profileForm.contests_participated}
                          onChange={(e) =>
                            setProfileForm({
                              ...profileForm,
                              contests_participated: e.target.value,
                            })
                          }
                        />
                      </div>
                    </div>

                    <button
                      type="submit"
                      className="auth-submit"
                      disabled={profileSubmitting}
                    >
                      {profileSubmitting ? 'Connecting...' : 'Connect Profile'}
                    </button>
                  </form>
                </section>

                <section className="panel">
                  <div className="panel-heading">
                    <div>
                      <h3>Connected Profiles ({profiles.length})</h3>
                      <p>Manage and sync your linked coding handles</p>
                    </div>
                    <button type="button" onClick={fetchProfiles}>
                      ↻ Refresh
                    </button>
                  </div>

                  {profilesLoading ? (
                    <div className="empty-small">Loading your profiles...</div>
                  ) : profiles.length === 0 ? (
                    <div className="empty-chart">
                      <div className="chart-symbol">◎</div>
                      <strong>No profiles connected yet</strong>
                      <p>
                        Use the form on the left to link your Codeforces,
                        LeetCode, or CodeChef account.
                      </p>
                    </div>
                  ) : (
                    <div className="connected-list">
                      {profiles.map((profile) => (
                        <div className="profile-card" key={profile.id}>
                          <div className="profile-card-top">
                            <div className="profile-card-identity">
                              <div className="profile-badge-platform">
                                {profile.platform?.name?.[0] || 'P'}
                              </div>
                              <div>
                                <h4>
                                  {profile.platform?.name} · @
                                  {profile.platform_username}
                                </h4>
                                <small>
                                  Status: {profile.sync_status}
                                  {profile.is_verified ? ' (Verified)' : ' (Manual / Unverified)'}
                                  {profile.rating_title
                                    ? ` · ${profile.rating_title}`
                                    : ''}
                                </small>
                                {profile.sync_error && (
                                  <small
                                    style={{
                                      display: 'block',
                                      color: '#f5cd79',
                                      marginTop: 4,
                                    }}
                                  >
                                    {profile.sync_error}
                                  </small>
                                )}
                              </div>
                            </div>

                            <div className="profile-actions">
                              <button
                                type="button"
                                className="sync-btn"
                                disabled={syncingProfileId === profile.id}
                                onClick={() => syncProfile(profile.id)}
                              >
                                {syncingProfileId === profile.id
                                  ? '↻ Syncing...'
                                  : '↻ Sync'}
                              </button>
                              <button
                                type="button"
                                className="disconnect-btn"
                                onClick={() => deleteProfile(profile.id)}
                              >
                                Disconnect
                              </button>
                            </div>
                          </div>

                          <div className="profile-stats-mini">
                            <div>
                              <span>Problems Solved</span>
                              <strong>{profile.problems_solved ?? 0}</strong>
                            </div>
                            <div>
                              <span>Current Rating</span>
                              <strong>{profile.current_rating ?? '—'}</strong>
                            </div>
                            <div>
                              <span>Max Rating</span>
                              <strong>{profile.max_rating ?? '—'}</strong>
                            </div>
                            <div>
                              <span>Contests</span>
                              <strong>
                                {profile.contests_participated ?? 0}
                              </strong>
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </section>
              </div>

              <section className="panel">
                <div className="panel-heading">
                  <div>
                    <h3>Bulk Import Submissions (CSV)</h3>
                    <p>
                      Import LeetCode, CodeChef, Codeforces, or GeeksforGeeks
                      problem histories to power Skill Analysis & AI
                      Recommendations
                    </p>
                  </div>
                  <button type="button" onClick={handleDownloadSampleCsv}>
                    ⬇ Sample CSV
                  </button>
                </div>

                {csvError && (
                  <div className="auth-message error-message">{csvError}</div>
                )}
                {csvSuccess && (
                  <div className="auth-message success-message">
                    {csvSuccess}
                  </div>
                )}

                <form onSubmit={handleCsvUpload} className="csv-import-form">
                  <div className="csv-dropzone">
                    <div>
                      <label htmlFor="csv-upload-input">
                        Select CSV File (.csv)
                      </label>
                      <input
                        key={csvFileKey}
                        id="csv-upload-input"
                        type="file"
                        accept=".csv,text/csv"
                        onChange={(e) => {
                          setCsvFile(e.target.files?.[0] || null)
                          setCsvError('')
                          setCsvSuccess('')
                        }}
                      />
                      {csvFile && (
                        <small className="csv-selected-file">
                          Selected: {csvFile.name} (
                          {Math.max(1, Math.round(csvFile.size / 1024))} KB)
                        </small>
                      )}
                    </div>

                    <button
                      type="submit"
                      className="primary-button csv-upload-btn"
                      disabled={csvUploading || !csvFile}
                    >
                      {csvUploading ? 'Uploading CSV...' : 'Upload & Import'}
                    </button>
                  </div>

                  <div className="csv-template-box">
                    <small>
                      Expected columns:{' '}
                      <code>platform,title,tags,difficulty,verdict,date</code>{' '}
                      (separate multiple tags with <code>;</code>)
                    </small>
                    <pre>{SAMPLE_CSV_TEMPLATE}</pre>
                  </div>
                </form>
              </section>
            </div>
          ) : active === 'Analytics' ? (
            <div className="section-stack">
              <div className="stats-grid">
                {[
                  [
                    'ACTIVE DAYS (1Y)',
                    activityData?.total_days_active ?? 0,
                    'Unique coding days',
                    '▦',
                  ],
                  [
                    'CURRENT STREAK',
                    `${activityData?.current_streak ?? 0}d`,
                    'Consecutive active days',
                    '↗',
                  ],
                  [
                    'LONGEST STREAK',
                    `${activityData?.longest_streak ?? 0}d`,
                    'Best consistency run',
                    '✧',
                  ],
                  [
                    'ACCEPTED SUBMISSIONS',
                    activityData?.total_accepted ?? 0,
                    `Out of ${activityData?.total_submissions ?? 0} total`,
                    '◈',
                  ],
                ].map(([label, value, description, icon]) => (
                  <div className="stat-card" key={label}>
                    <div className="stat-top">
                      <span>{label}</span>
                      <span className="stat-icon">{icon}</span>
                    </div>
                    <h2>{value}</h2>
                    <p>{description}</p>
                  </div>
                ))}
              </div>

              <div className="analytics-grid-2">
                <section className="panel">
                  <div className="panel-heading">
                    <div>
                      <h3>Monthly Submission Volume</h3>
                      <p>Last 12 months activity breakdown</p>
                    </div>
                  </div>

                  {monthlySummary.length > 0 ? (
                    <div className="monthly-bars">
                      {monthlySummary.map((item) => (
                        <div
                          className="monthly-bar-row"
                          key={`${item.year}-${item.month}`}
                        >
                          <span>
                            {item.month_name.slice(0, 3)} {item.year}
                          </span>
                          <div className="bar-track">
                            <div
                              className="bar-fill"
                              style={{
                                width: `${Math.round((item.total / maxMonthlyTotal) * 100)}%`,
                              }}
                            />
                          </div>
                          <strong>
                            {item.accepted}/{item.total}
                          </strong>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="empty-small">
                      No monthly submission records yet. Connect and sync
                      Codeforces to populate history.
                    </div>
                  )}
                </section>

                <section className="panel">
                  <div className="panel-heading">
                    <div>
                      <h3>Platform Comparison</h3>
                      <p>Separate performance per platform</p>
                    </div>
                  </div>

                  {(overviewData?.platform_stats || []).length > 0 ? (
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Platform</th>
                          <th>Solved</th>
                          <th>Rating</th>
                          <th>Max</th>
                          <th>Contests</th>
                        </tr>
                      </thead>
                      <tbody>
                        {overviewData.platform_stats.map((ps) => (
                          <tr key={`${ps.platform_slug}-${ps.platform_username}`}>
                            <td>
                              <strong>{ps.platform_name}</strong>
                              <br />
                              <small>@{ps.platform_username}</small>
                            </td>
                            <td>{ps.problems_solved}</td>
                            <td>{ps.current_rating ?? '—'}</td>
                            <td>{ps.max_rating ?? '—'}</td>
                            <td>{ps.contests_participated}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  ) : (
                    <div className="empty-small">
                      Connect a profile to compare platform metrics.
                    </div>
                  )}
                </section>
              </div>
            </div>
          ) : active === 'AI Recommendations' ? (
            <div className="section-stack">
              <section className="panel">
                <div className="panel-heading">
                  <div>
                    <h3>Personalized Problem Recommendations</h3>
                    <p>
                      Content-based filtering tailored to your weak topics and
                      rating level
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => fetchRecommendations(recFilters)}
                    disabled={recLoading}
                  >
                    {recLoading ? 'Generating...' : '↻ Regenerate'}
                  </button>
                </div>

                <div className="manual-fields-grid" style={{ marginBottom: 16 }}>
                  <div>
                    <label htmlFor="rec-platform">Platform Filter</label>
                    <select
                      id="rec-platform"
                      style={{
                        width: '100%',
                        padding: '10px 12px',
                        border: '1px solid #303247',
                        borderRadius: 8,
                        background: '#0c0e18',
                        color: '#f4f3fa',
                        fontSize: 12,
                      }}
                      value={recFilters.platform_filter}
                      onChange={(e) => {
                        const updated = {
                          ...recFilters,
                          platform_filter: e.target.value,
                        }
                        setRecFilters(updated)
                        fetchRecommendations(updated)
                      }}
                    >
                      <option value="">All Platforms</option>
                      <option value="codeforces">Codeforces</option>
                      <option value="leetcode">LeetCode</option>
                      <option value="codechef">CodeChef</option>
                      <option value="geeksforgeeks">GeeksforGeeks</option>
                    </select>
                  </div>

                  <div>
                    <label htmlFor="rec-count">Max Problems</label>
                    <select
                      id="rec-count"
                      style={{
                        width: '100%',
                        padding: '10px 12px',
                        border: '1px solid #303247',
                        borderRadius: 8,
                        background: '#0c0e18',
                        color: '#f4f3fa',
                        fontSize: 12,
                      }}
                      value={recFilters.max_recommendations}
                      onChange={(e) => {
                        const updated = {
                          ...recFilters,
                          max_recommendations: Number(e.target.value),
                        }
                        setRecFilters(updated)
                        fetchRecommendations(updated)
                      }}
                    >
                      <option value={5}>5 Problems</option>
                      <option value={10}>10 Problems</option>
                      <option value={20}>20 Problems</option>
                    </select>
                  </div>
                </div>

                {aiRecData?.weak_topics_identified?.length > 0 && (
                  <div style={{ marginBottom: 16 }}>
                    <p className="profile-note" style={{ marginBottom: 8 }}>
                      Strategy: <strong>{aiRecData.strategy}</strong> · Focus
                      Topics:
                    </p>
                    <div className="topic-chips">
                      {aiRecData.weak_topics_identified.map((topic) => (
                        <span className="topic-chip weak" key={topic}>
                          {topic}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {!aiRecData?.data_sufficient ? (
                  <div className="empty-chart">
                    <div className="chart-symbol">✧</div>
                    <strong>Not Enough Problem Data Yet</strong>
                    <p>
                      {aiRecData?.insufficient_reason ||
                        'Connect and sync your Codeforces profile so CList can build your personalized practice queue.'}
                    </p>
                    <button
                      className="primary-button"
                      onClick={() => setActive('My Profiles')}
                    >
                      Go to My Profiles
                    </button>
                  </div>
                ) : aiRecData.recommendations.length === 0 ? (
                  <div className="empty-small">
                    No matching unsolved problems found for current filters.
                  </div>
                ) : (
                  <div className="contest-list">
                    {aiRecData.recommendations.map((prob) => (
                      <div className="contest-card" key={prob.problem_id}>
                        <div style={{ flex: 1 }}>
                          <h4>{prob.title}</h4>
                          <div className="contest-meta" style={{ marginBottom: 8 }}>
                            <span>Platform: {prob.platform_name}</span>
                            <span>
                              Difficulty: {prob.difficulty.toUpperCase()}
                              {prob.difficulty_rating
                                ? ` (${prob.difficulty_rating})`
                                : ''}
                            </span>
                            <span>
                              Match Score:{' '}
                              {Math.round((prob.priority_score || 0) * 100)}%
                            </span>
                          </div>
                          <p
                            style={{
                              margin: '0 0 8px',
                              color: '#b5b7c9',
                              fontSize: 12,
                            }}
                          >
                            {prob.reason}
                          </p>
                          <div className="topic-chips">
                            {prob.tags.map((tag) => (
                              <span
                                className="topic-chip needs_improvement"
                                key={tag}
                              >
                                {tag}
                              </span>
                            ))}
                          </div>
                        </div>

                        {prob.url && (
                          <a
                            className="contest-link"
                            href={prob.url}
                            target="_blank"
                            rel="noreferrer"
                          >
                            Solve Problem ↗
                          </a>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </div>
          ) : active === 'Skill Analysis' ? (
            <div className="section-stack">
              {aiSkillData && (
                <div className="stats-grid">
                  {[
                    [
                      'ANALYSIS METHOD',
                      aiSkillData.method_used === 'ml_clustering'
                        ? 'ML Clustering'
                        : 'Statistical',
                      'Engine mode',
                      '⌘',
                    ],
                    [
                      'MODEL CONFIDENCE',
                      `${Math.round((aiSkillData.confidence || 0) * 100)}%`,
                      `${aiSkillData.total_submissions_analyzed} submissions analyzed`,
                      '✧',
                    ],
                    [
                      'CONSISTENCY SCORE',
                      `${Math.round(aiSkillData.consistency_score || 0)}/100`,
                      'Practice regularity',
                      '↗',
                    ],
                    [
                      'ACCEPTANCE RATE',
                      `${(aiSkillData.overall_acceptance_rate || 0).toFixed(1)}%`,
                      'Overall AC ratio',
                      '◈',
                    ],
                  ].map(([label, value, description, icon]) => (
                    <div className="stat-card" key={label}>
                      <div className="stat-top">
                        <span>{label}</span>
                        <span className="stat-icon">{icon}</span>
                      </div>
                      <h2>{value}</h2>
                      <p>{description}</p>
                    </div>
                  ))}
                </div>
              )}

              {!weaknessData?.data_sufficient && !aiSkillData?.data_sufficient ? (
                <section className="panel section-placeholder">
                  <div className="chart-symbol">⌘</div>
                  <h3>Insufficient Topic Data Yet</h3>
                  <p>
                    {aiSkillData?.insufficient_reason ||
                      weaknessData?.insufficient_reason ||
                      'Connect and sync your Codeforces profile (with at least 5 submissions per topic) to unlock tag-wise strength analysis.'}
                  </p>
                  <button
                    className="primary-button"
                    onClick={() => setActive('My Profiles')}
                  >
                    Go to My Profiles
                  </button>
                </section>
              ) : (
                <>
                  <div className="analytics-grid-2">
                    <section className="panel">
                      <div className="panel-heading">
                        <div>
                          <h3>Strong Topics (≥ 70% AC)</h3>
                          <p>Areas where your accuracy is high</p>
                        </div>
                      </div>
                      <div className="topic-chips">
                        {(weaknessData?.strong_topics || []).length > 0 ? (
                          weaknessData.strong_topics.map((t) => (
                            <span className="topic-chip strong" key={t.tag_slug}>
                              {t.tag_name} · {Math.round(t.success_rate)}% (
                              {t.accepted}/{t.total_attempted})
                            </span>
                          ))
                        ) : (
                          <p className="empty-small">No strong topics yet.</p>
                        )}
                      </div>
                    </section>

                    <section className="panel">
                      <div className="panel-heading">
                        <div>
                          <h3>Weak & Needs Practice (&lt; 70% AC)</h3>
                          <p>Focus areas for faster improvement</p>
                        </div>
                      </div>
                      <div className="topic-chips">
                        {[
                          ...(weaknessData?.weak_topics || []),
                          ...(weaknessData?.needs_improvement || []),
                        ].length > 0 ? (
                          [
                            ...(weaknessData?.weak_topics || []),
                            ...(weaknessData?.needs_improvement || []),
                          ].map((t) => (
                            <span
                              className={`topic-chip ${t.strength_level}`}
                              key={t.tag_slug}
                            >
                              {t.tag_name} · {Math.round(t.success_rate)}% (
                              {t.accepted}/{t.total_attempted})
                            </span>
                          ))
                        ) : (
                          <p className="empty-small">
                            Great job! No weak topics detected.
                          </p>
                        )}
                      </div>
                    </section>
                  </div>

                  {aiSkillData?.suggestions?.length > 0 && (
                    <section className="panel">
                      <div className="panel-heading">
                        <div>
                          <h3>AI Coach Suggestions</h3>
                          <p>Actionable next steps from your topic trends</p>
                        </div>
                      </div>
                      <ul style={{ margin: 0, paddingLeft: 18, color: '#d4d5e2', fontSize: 13, lineHeight: 1.7 }}>
                        {aiSkillData.suggestions.map((tip, idx) => (
                          <li key={idx}>{tip}</li>
                        ))}
                      </ul>
                    </section>
                  )}

                  {(weaknessData?.all_topic_stats || []).length > 0 && (
                    <section className="panel">
                      <div className="panel-heading">
                        <div>
                          <h3>All Analyzed Topics</h3>
                          <p>
                            Minimum {weaknessData.min_submissions_threshold}{' '}
                            attempts per topic
                          </p>
                        </div>
                      </div>
                      <table className="data-table">
                        <thead>
                          <tr>
                            <th>Topic</th>
                            <th>Attempted</th>
                            <th>Accepted</th>
                            <th>Success Rate</th>
                            <th>Level</th>
                          </tr>
                        </thead>
                        <tbody>
                          {weaknessData.all_topic_stats.map((t) => (
                            <tr key={t.tag_slug}>
                              <td>
                                <strong>{t.tag_name}</strong>
                              </td>
                              <td>{t.total_attempted}</td>
                              <td>{t.accepted}</td>
                              <td>{t.success_rate.toFixed(1)}%</td>
                              <td>
                                <span
                                  className={`topic-chip ${t.strength_level}`}
                                >
                                  {t.strength_level.replace('_', ' ')}
                                </span>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </section>
                  )}
                </>
              )}
            </div>
          ) : active === 'Performance' ? (
            <div className="section-stack">
              {aiPerfData?.platforms?.length > 0 && (
                <section className="panel">
                  <div className="panel-heading">
                    <div>
                      <h3>ML Rating Forecast</h3>
                      <p>
                        Independent per-platform rating projections (Ridge /
                        Moving Average)
                      </p>
                    </div>
                  </div>

                  <div className="contest-list">
                    {aiPerfData.platforms.map((pred) => (
                      <div
                        className="contest-card"
                        key={`${pred.platform_slug}-${pred.platform_username}`}
                      >
                        <div style={{ flex: 1 }}>
                          <h4>
                            {pred.platform_name} (@{pred.platform_username}) ·
                            Model: {pred.model_name}
                          </h4>
                          {pred.data_sufficient ? (
                            <div className="contest-meta">
                              <span>
                                Current: <strong>{pred.current_rating ?? '—'}</strong>
                              </span>
                              <span>
                                Next Contest:{' '}
                                <strong>{pred.predicted_next_rating ?? '—'}</strong>
                              </span>
                              <span>
                                30-Day:{' '}
                                <strong>{pred.predicted_30_day ?? '—'}</strong>
                              </span>
                              <span>
                                90-Day:{' '}
                                <strong>{pred.predicted_90_day ?? '—'}</strong>
                              </span>
                              <span>Trend: {pred.trend}</span>
                              {pred.mae != null && (
                                <span>MAE: ±{pred.mae.toFixed(1)}</span>
                              )}
                            </div>
                          ) : (
                            <p className="empty-small" style={{ padding: 0 }}>
                              {pred.insufficient_reason ||
                                'Insufficient contest history for ML forecast.'}
                            </p>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>

                  {aiPerfData.disclaimer && (
                    <p className="profile-note" style={{ marginTop: 12 }}>
                      Note: {aiPerfData.disclaimer}
                    </p>
                  )}
                </section>
              )}

              {(ratingData?.platforms || []).length === 0 ? (
                <section className="panel section-placeholder">
                  <div className="chart-symbol">↗</div>
                  <h3>No Rating History Available</h3>
                  <p>
                    Sync a rated profile (such as Codeforces) to view your
                    contest-by-contest rating progression.
                  </p>
                  <button
                    className="primary-button"
                    onClick={() => setActive('My Profiles')}
                  >
                    Sync Profiles
                  </button>
                </section>
              ) : (
                ratingData.platforms.map((plat) => (
                  <section
                    className="panel"
                    key={`${plat.platform_slug}-${plat.platform_username}`}
                  >
                    <div className="panel-heading">
                      <div>
                        <h3>
                          {plat.platform_name} (@{plat.platform_username})
                        </h3>
                        <p>
                          Current: {plat.current_rating ?? '—'} · Max:{' '}
                          {plat.max_rating ?? '—'}
                        </p>
                      </div>
                      <span className="panel-badge">
                        {plat.entries.length} Contests
                      </span>
                    </div>

                    {plat.entries.length === 0 ? (
                      <div className="empty-small">
                        No rated contest entries recorded for this profile yet.
                      </div>
                    ) : (
                      <table className="data-table">
                        <thead>
                          <tr>
                            <th>Contest</th>
                            <th>Date</th>
                            <th>Rank</th>
                            <th>New Rating</th>
                            <th>Change</th>
                          </tr>
                        </thead>
                        <tbody>
                          {[...plat.entries].reverse().map((entry, idx) => (
                            <tr key={`${entry.recorded_at}-${idx}`}>
                              <td>{entry.contest_name || 'Rated Contest'}</td>
                              <td>
                                {new Date(
                                  entry.recorded_at
                                ).toLocaleDateString()}
                              </td>
                              <td>{entry.rank ?? '—'}</td>
                              <td>
                                <strong>{entry.rating}</strong>
                              </td>
                              <td>
                                {entry.rating_change != null ? (
                                  <span
                                    className={
                                      entry.rating_change >= 0
                                        ? 'delta-plus'
                                        : 'delta-minus'
                                    }
                                  >
                                    {entry.rating_change >= 0
                                      ? `+${entry.rating_change}`
                                      : entry.rating_change}
                                  </span>
                                ) : (
                                  '—'
                                )}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    )}
                  </section>
                ))
              )}
            </div>
          ) : active === 'Contests' ? (
            <section className="panel">
              <div className="panel-heading">
                <div>
                  <h3>Upcoming Contests ({upcomingContests.length})</h3>
                  <p>Live contest schedule from supported platforms</p>
                </div>
                <button type="button" onClick={fetchIntelligenceData}>
                  ↻ Refresh
                </button>
              </div>

              {contestsData?.source_error && (
                <div className="auth-message error-message">
                  {contestsData.source_error}
                </div>
              )}

              {upcomingContests.length === 0 ? (
                <div className="empty-chart">
                  <div className="chart-symbol">◷</div>
                  <strong>No upcoming contests found</strong>
                  <p>Check back later or click Refresh.</p>
                </div>
              ) : (
                <div className="contest-list">
                  {upcomingContests.map((contest) => {
                    const hrs = (contest.duration_seconds / 3600).toFixed(1)
                    return (
                      <div className="contest-card" key={contest.id}>
                        <div>
                          <h4>{contest.name}</h4>
                          <div className="contest-meta">
                            <span>Platform: {contest.platform}</span>
                            <span>
                              Starts:{' '}
                              {new Date(contest.start_time).toLocaleString()}
                            </span>
                            <span>Duration: {hrs} hrs</span>
                            <span>Phase: {contest.phase}</span>
                          </div>
                        </div>
                        <a
                          className="contest-link"
                          href={contest.url}
                          target="_blank"
                          rel="noreferrer"
                        >
                          Register / Open ↗
                        </a>
                      </div>
                    )
                  })}
                </div>
              )}
            </section>
          ) : (
            <div className="analytics-grid-2">
              <section className="panel">
                <div className="panel-heading">
                  <div>
                    <h3>Profile Details</h3>
                    <p>Update your display name, username, and bio</p>
                  </div>
                </div>

                {settingsError && (
                  <div className="auth-message error-message">
                    {settingsError}
                  </div>
                )}
                {settingsSuccess && (
                  <div className="auth-message success-message">
                    {settingsSuccess}
                  </div>
                )}

                <form
                  onSubmit={handleUpdateProfileSettings}
                  className="profile-form"
                >
                  <label htmlFor="settings-email">Email Address</label>
                  <input
                    id="settings-email"
                    type="email"
                    value={user.email || ''}
                    disabled
                    className="readonly-input"
                  />

                  <label htmlFor="settings-fullname">Display Name</label>
                  <input
                    id="settings-fullname"
                    type="text"
                    placeholder="Your display name"
                    value={settingsProfile.full_name}
                    onChange={(e) =>
                      setSettingsProfile({
                        ...settingsProfile,
                        full_name: e.target.value,
                      })
                    }
                    minLength={2}
                    maxLength={100}
                    required
                  />

                  <label htmlFor="settings-username">Username</label>
                  <input
                    id="settings-username"
                    type="text"
                    placeholder="alphanumeric and underscores"
                    value={settingsProfile.username}
                    onChange={(e) =>
                      setSettingsProfile({
                        ...settingsProfile,
                        username: e.target.value,
                      })
                    }
                    minLength={3}
                    maxLength={50}
                  />

                  <label htmlFor="settings-bio">Bio</label>
                  <textarea
                    id="settings-bio"
                    rows={3}
                    maxLength={500}
                    placeholder="Tell others about your competitive programming goals..."
                    value={settingsProfile.bio}
                    onChange={(e) =>
                      setSettingsProfile({
                        ...settingsProfile,
                        bio: e.target.value,
                      })
                    }
                  />

                  <button
                    type="submit"
                    className="auth-submit"
                    disabled={settingsSaving}
                  >
                    {settingsSaving ? 'Saving Changes...' : 'Save Profile'}
                  </button>
                </form>
              </section>

              <section className="panel">
                <div className="panel-heading">
                  <div>
                    <h3>Change Password</h3>
                    <p>Keep your CList account secure</p>
                  </div>
                </div>

                {passwordError && (
                  <div className="auth-message error-message">
                    {passwordError}
                  </div>
                )}
                {passwordSuccess && (
                  <div className="auth-message success-message">
                    {passwordSuccess}
                  </div>
                )}

                <form
                  onSubmit={handleChangePassword}
                  className="profile-form"
                >
                  <label htmlFor="current-password">Current Password</label>
                  <input
                    id="current-password"
                    type="password"
                    autoComplete="current-password"
                    placeholder="Enter current password"
                    value={passwordForm.current_password}
                    onChange={(e) =>
                      setPasswordForm({
                        ...passwordForm,
                        current_password: e.target.value,
                      })
                    }
                    required
                  />

                  <label htmlFor="new-password">New Password</label>
                  <input
                    id="new-password"
                    type="password"
                    autoComplete="new-password"
                    placeholder="Minimum 8 characters"
                    value={passwordForm.new_password}
                    onChange={(e) =>
                      setPasswordForm({
                        ...passwordForm,
                        new_password: e.target.value,
                      })
                    }
                    minLength={8}
                    required
                  />

                  <label htmlFor="confirm-password">Confirm New Password</label>
                  <input
                    id="confirm-password"
                    type="password"
                    autoComplete="new-password"
                    placeholder="Re-enter new password"
                    value={passwordForm.confirm_password}
                    onChange={(e) =>
                      setPasswordForm({
                        ...passwordForm,
                        confirm_password: e.target.value,
                      })
                    }
                    minLength={8}
                    required
                  />

                  <p className="password-hint">
                    Password must be at least 8 characters with uppercase,
                    lowercase, and a digit.
                  </p>

                  <button
                    type="submit"
                    className="auth-submit"
                    disabled={passwordSaving}
                  >
                    {passwordSaving ? 'Updating Password...' : 'Update Password'}
                  </button>
                </form>
              </section>
            </div>
          )}

          <footer>© 2026 CList · Coding Intelligence Platform</footer>
        </div>
      </main>
    </div>
  )
}

export default App
