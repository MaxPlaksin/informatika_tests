import { Routes, Route, Link } from 'react-router-dom'
import AdminDashboard from './pages/AdminDashboard'
import TestPage from './pages/TestPage'
import { useTheme } from './contexts/ThemeContext'
import './App.css'

function App() {
  const { theme, toggleTheme } = useTheme()

  return (
    <div className="app">
      <nav className="navbar">
        <div className="container">
          <Link to="/" className="logo">Тесты по информатике</Link>
          <div className="nav-links">
            <Link to="/admin">Админ-панель</Link>
            <button className="theme-toggle" onClick={toggleTheme} aria-label="Переключить тему">
              {theme === 'light' ? '🌙' : '☀️'}
            </button>
          </div>
        </div>
      </nav>
      <main className="main-content">
        <Routes>
          <Route path="/admin" element={<AdminDashboard />} />
          <Route path="/test/:shareLink" element={<TestPage />} />
          <Route path="/" element={<HomePage />} />
        </Routes>
      </main>
    </div>
  )
}

function HomePage() {
  return (
    <div className="container">
      <div className="home-hero">
        <img
          src="/informatics-portal-hero.jpg"
          alt="Образовательный портал по информатике"
          className="home-hero-image"
        />
      </div>
      <div className="home-page">
        <h1>Добро пожаловать в систему тестирования</h1>
        <p>Для прохождения теста используйте ссылку, предоставленную преподавателем.</p>
        <p>Для доступа к админ-панели перейдите по <Link to="/admin">ссылке</Link>.</p>
      </div>
    </div>
  )
}

export default App

