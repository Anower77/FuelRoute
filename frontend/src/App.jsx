import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import { useHealthCheck } from './hooks/useHealthCheck'
import LandingPage from './pages/LandingPage'
import StatusPage from './pages/StatusPage'
import TripPlannerPage from './pages/TripPlannerPage'

export default function App() {
  const health = useHealthCheck()

  return (
    <BrowserRouter>
      <Layout health={health}>
        <Routes>
          <Route path="/" element={<LandingPage health={health} />} />
          <Route path="/planner" element={<TripPlannerPage />} />
          <Route path="/status" element={<StatusPage health={health} />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Layout>
    </BrowserRouter>
  )
}
