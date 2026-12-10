import { useEffect, useState } from 'react'
import pearSprite from './assets/pearProgrammerHAPPYSprite.png'
import pearKnowledgeIcon from './assets/PearKnowledgeIcon.png'
import MainPage from './MainPage.jsx'
import './App.css'

const CONDITIONS = ['A', 'B', 'C']
const CONDITION_STORAGE_KEY = 'pear-condition'

function getConditionFromUrl() {
  const urlCondition = new URLSearchParams(window.location.search).get('condition')
  if (CONDITIONS.includes(urlCondition)) {
    return urlCondition
  }

  const savedCondition = sessionStorage.getItem(CONDITION_STORAGE_KEY)
  return CONDITIONS.includes(savedCondition) ? savedCondition : 'A'
}

function App() {
  const [userId, setUserId] = useState('')
  const [condition, setCondition] = useState('A')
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
      throw new Error('Brugeren kunne ikke registreres.')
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

      {/* Diagonal title banner */}
      <h1 className="start-banner">
        Din Pear-Programmer Per
      </h1>

      {/* LEFT SIDE */}
      <section className="login-panel">
        <div className="login-card">

          {/* Graduation pear decoration */}
          <img
            src={pearKnowledgeIcon}
            className="login-pear-icon"
            alt=""
          />

          {/* Information */}
          <div className="info">
            <h2>Hvad er Pear Programmer?</h2>

            <p>
              Pear Programmer er en virtuel programmeringsmakker,
              som hjælper dig med at læse, forstå og skrive Python-kode
              direkte i browseren.
            </p>

            <h2>Hvordan virker det?</h2>

            <p>
              Du arbejder med små programmeringsøvelser, hvor du skal
              finde og rette fejl i koden. Du kan skrive, ændre og
              køre koden direkte i kodeeditoren og se resultatet
              med det samme.
            </p>
          </div>

          {/* Login form */}
          <form className="login-form" onSubmit={handleLogin}>

            <label htmlFor="login-id">
              Bruger-ID
            </label>

            <input
              id="login-id"
              className="login-input"
              type="text"
              placeholder="Indtast bruger-ID"
              value={userId}
              onChange={(event) => setUserId(event.target.value)}
              autoComplete="username"
              required
            />

            <label htmlFor="login-condition">
              Condition
            </label>

            <select
              id="login-condition"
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

            <button type="submit" className="btn-login">
              Log ind
            </button>

          </form>
        </div>
      </section>

      {/* RIGHT SIDE */}
      <section className="stage" aria-label="Pear Programmer">
        <img
          src={pearSprite}
          className="pear"
          alt="Per, din programmeringsmakker"
        />
      </section>

      {/* Decorative bottom banner */}
      <div className="start-bottom-banner" aria-hidden="true" />

    </main>
  )
}

export default App