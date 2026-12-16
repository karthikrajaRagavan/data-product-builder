import { useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'
import { Route, Routes, useLocation, useNavigate } from 'react-router'
import { AppShell } from './components/AppShell'
import { api } from './lib/api'
import { DataProducts } from './pages/DataProducts'
import { Home } from './pages/Home'
import { KpiLibrary } from './pages/KpiLibrary'
import { Setup } from './pages/Setup'
import { Workspace } from './pages/Workspace'

/** On Databricks, opening the app while something it needs is missing goes to Setup first. */
function useSetupFirst() {
  const health = useQuery({ queryKey: ['health'], queryFn: api.health, staleTime: Infinity })
  const setup = useQuery({ queryKey: ['setup'], queryFn: api.setup, enabled: health.data?.platform === 'databricks' })
  const location = useLocation()
  const navigate = useNavigate()
  useEffect(() => {
    if (setup.data && !setup.data.ready && location.pathname === '/') navigate('/setup', { replace: true })
  }, [setup.data, location.pathname, navigate])
}

export default function App() {
  useSetupFirst()
  return (
    <AppShell>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/requests/:requestId" element={<Workspace />} />
        <Route path="/kpi-library" element={<KpiLibrary />} />
        <Route path="/data-products" element={<DataProducts />} />
        <Route path="/setup" element={<Setup />} />
        <Route path="*" element={<Home />} />
      </Routes>
    </AppShell>
  )
}
