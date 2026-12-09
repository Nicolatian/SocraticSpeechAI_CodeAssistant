import { useEffect, useState } from 'react'
import pearSprite from './assets/pearProgrammerSprite.png'
import MainPage from './MainPage.jsx'
import './App.css'

const CONDITIONS = ['1', '2', '3']
const CONDITION_STORAGE_KEY = 'pear-condition'

function getConditionFromUrl() {
  const urlCondition = new URLSearchParams(window.location.search).get('condition')
  if (CONDITIONS.includes(urlCondition)) {
    return urlCondition
  }

  const savedCondition = sessionStorage.getItem(CONDITION_STORAGE_KEY)
  return CONDITIONS.includes(savedCondition) ? savedCondition : '1'
}

function ArrowIcon() {
  return (
    <svg
      className="btn-arrow"
      viewBox="0 0 24 24"
      width="28"
      height="28"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M4 12h16M14 6l6 6-6 6" />
    </svg>
  )
}

function App() {
  const [userId, setUserId] = useState('')
  const [condition, setCondition] = useState('1')
  const [currentPage, setCurrentPage] = useState('loading')

  // Check the URL after the component has mounted
  useEffect(() => {
    function checkPage() {
      const isMainPage = window.location.pathname === '/MainPage'
      if (isMainPage) {
        setCondition(getConditionFromUrl())
      }
      setCurrentPage(isMainPage ? 'main' : 'home')
    }

    checkPage()

    // Listen for browser back/forward navigation
    window.addEventListener('popstate', checkPage)

    return () => {
      window.removeEventListener('popstate', checkPage)
    }
  }, [])

  
async function handleLogin(event) {
  event.preventDefault()

  const trimmedId = userId.trim()

  if (!trimmedId) {
    return
  }

  // Package the User ID as JSON
  const loginData = {
    userId: trimmedId,
    conditionId: condition,
  }

  try {
    const response = await fetch('/api/log-login', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify(loginData)
    })

    if (!response.ok) {
      throw new Error('Could not register user.')
    }

    // Save the User ID in F12 application session storage for later use
    sessionStorage.setItem('pear-user-id', trimmedId)
    sessionStorage.setItem(CONDITION_STORAGE_KEY, condition)

    // Navigate to MainPage
    window.history.pushState({}, '', `/MainPage?condition=${condition}`)
    setCurrentPage('main')

  } catch (error) {
    console.error(error)
  }
}

  function handleExit() {
    setUserId('')
    window.close()
  }

  if (currentPage === 'loading') {
    return <main>Loading PEAR...</main>
  }

  if (currentPage === 'main') {
    return <MainPage condition={condition} />
  }

  return (
    <main className="start-page">
      {/* LEFT SIDE: title, info and login */}
      <section className="login-panel">
        <h1 className="logo-title">Programming Pear</h1>

        <div className="info">
          <h2>Hvad er Pear Programmer?</h2>
          <p>
            Pear Programmer er en hjemmeside, der lærer dig at skrive og køre
            Python-kode direkte i browseren.
          </p>

          <h2>Hvordan virker det?</h2>
          <p>
            Pear Programmer bruger Pyodide, som gør det muligt at køre
            Python-kode direkte i browseren. Du skriver din kode i
            kodeeditoren og ser resultatet med det samme.
          </p>
        </div>

        <form className="login-form" onSubmit={handleLogin}>
          <label className="visually-hidden" htmlFor="login-id">
            Login ID
          </label>
          <input
            id="login-id"
            className="login-input"
            type="text"
            placeholder="Insert LogIn ID"
            value={userId}
            onChange={(event) => setUserId(event.target.value)}
            autoComplete="username"
            required
          />

          <label className="condition-field">
            <span>Condition</span>
            <select
              className="login-input"
              value={condition}
              onChange={(event) => setCondition(event.target.value)}
            >
              {CONDITIONS.map((option) => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </select>
          </label>

          <button type="submit" className="btn btn-login">
            <span>Log ind</span>
            <ArrowIcon />
          </button>
        </form>
      </section>

      {/* RIGHT SIDE: purple stage with the pear */}
      <section className="stage" aria-label="Pear Programmer">
        <div className="pear-wrap">
          <p className="speech-bubble">Er du klar til at lære noget kode?!</p>
          <img
            src={pearSprite}
            className="pear"
            alt="Pear Programmer Sprite"
          />
        </div>
      </section>
    </main>
  )
}

export default App
