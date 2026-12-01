import { useEffect, useState } from 'react'
import {
  Alert,
  Box,
  Card,
  CardContent,
  CircularProgress,
  Stack,
  Tab,
  Tabs,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Typography,
} from '@mui/material'
import PropTypes from 'prop-types'
import api from '../../src/api/api'
import TrustShareAppBar from '../../components/TrustShareAppBar'

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(1)} GB`
}

export default function AdminDashboard() {
  const [tab, setTab] = useState('overview')
  const [dashboard, setDashboard] = useState(null)
  const [users, setUsers] = useState([])
  const [activity, setActivity] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    Promise.all([
      api.get('/admin/dashboard'),
      api.get('/admin/users', { params: { limit: 100 } }),
      api.get('/admin/activity', { params: { limit: 100 } }),
    ])
      .then(([dashboardResponse, usersResponse, activityResponse]) => {
        if (!active) return
        setDashboard(dashboardResponse.data)
        setUsers(usersResponse.data.items)
        setActivity(activityResponse.data.items)
      })
      .catch((requestError) => {
        if (!active) return
        if (requestError.response?.status === 403) {
          setError('Administrator access is required to view this dashboard.')
        } else {
          setError(requestError.response?.data?.detail || 'Could not load the admin dashboard.')
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [])

  const metrics = dashboard
    ? [
      ['Total users', dashboard.total_users],
      ['Stored files', dashboard.total_files],
      ['Storage used', formatBytes(dashboard.total_storage_bytes)],
      ['Recorded activities', dashboard.total_activities],
    ]
    : []

  return (
    <Box sx={{ minHeight: '100vh', bgcolor: 'background.default' }}>
      <TrustShareAppBar />
      <Box component="main" sx={{ maxWidth: 1200, mx: 'auto',my:10, p: { xs: 2, sm: 4 }, pt: 11 }}>
        <Typography variant="h4" component="h1" gutterBottom>
          Admin dashboard
        </Typography>
        <Typography color="text.secondary" sx={{ mb: 3 }}>
          Monitor users, storage, and recent platform activity.
        </Typography>

        {error && <Alert severity="error" sx={{ mb: 3 }}>{error}</Alert>}
        {loading ? (
          <Stack alignItems="center" sx={{ py: 8 }}>
            <CircularProgress aria-label="Loading admin dashboard" />
          </Stack>
        ) : !error && dashboard ? (
          <>
            <Box
              sx={{
                display: 'grid',
                gridTemplateColumns: { xs: '1fr 1fr', md: 'repeat(4, 1fr)' },
                gap: 2,
                mb: 3,
              }}
            >
              {metrics.map(([label, value]) => (
                <Card key={label}>
                  <CardContent>
                    <Typography color="text.secondary" variant="body2">{label}</Typography>
                    <Typography variant="h4" sx={{ mt: 1 }}>{value}</Typography>
                  </CardContent>
                </Card>
              ))}
            </Box>

            <Card>
              <Tabs
                value={tab}
                onChange={(_event, value) => setTab(value)}
                aria-label="Admin dashboard sections"
                variant="scrollable"
              >
                <Tab value="overview" label="Recent activity" />
                <Tab value="users" label={`Users (${users.length})`} />
                <Tab value="activity" label={`Activity (${activity.length})`} />
              </Tabs>
              {tab === 'overview' && (
                <ActivityTable rows={activity.slice(0, 10)} />
              )}
              {tab === 'users' && (
                <UserTable rows={users} />
              )}
              {tab === 'activity' && (
                <ActivityTable rows={activity} />
              )}
            </Card>
          </>
        ) : null}
      </Box>
    </Box>
  )
}

function UserTable({ rows }) {
  return (
    <TableContainer>
      <Table>
        <TableHead>
          <TableRow>
            <TableCell>ID</TableCell>
            <TableCell>Username</TableCell>
            <TableCell>Email</TableCell>
            <TableCell>Role</TableCell>
            <TableCell>MFA</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {rows.map((user) => (
            <TableRow key={user.id}>
              <TableCell>{user.id}</TableCell>
              <TableCell>{user.username}</TableCell>
              <TableCell>{user.email}</TableCell>
              <TableCell>{user.role === 1 ? 'Admin' : 'User'}</TableCell>
              <TableCell>{user.mfa ? 'Enabled' : 'Disabled'}</TableCell>
            </TableRow>
          ))}
          {rows.length === 0 && <TableRow><TableCell colSpan={5}>No users found.</TableCell></TableRow>}
        </TableBody>
      </Table>
    </TableContainer>
  )
}
UserTable.propTypes = {
  rows: PropTypes.arrayOf(PropTypes.shape({
    id: PropTypes.number.isRequired,
    username: PropTypes.string.isRequired,
    email: PropTypes.string.isRequired,
    role: PropTypes.number.isRequired,
    mfa: PropTypes.bool,
  })).isRequired,
}

function ActivityTable({ rows }) {
  return (
    <TableContainer>
      <Table>
        <TableHead>
          <TableRow>
            <TableCell>When</TableCell>
            <TableCell>User</TableCell>
            <TableCell>Activity</TableCell>
            <TableCell>Details</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {rows.map((item) => (
            <TableRow key={item.id}>
              <TableCell>{new Date(item.created_at).toLocaleString()}</TableCell>
              <TableCell>{item.username}</TableCell>
              <TableCell>{item.action.replaceAll('_', ' ')}</TableCell>
              <TableCell>{item.details || '—'}</TableCell>
            </TableRow>
          ))}
          {rows.length === 0 && <TableRow><TableCell colSpan={4}>No activity recorded yet.</TableCell></TableRow>}
        </TableBody>
      </Table>
    </TableContainer>
  )
}
ActivityTable.propTypes = {
  rows: PropTypes.arrayOf(PropTypes.shape({
    id: PropTypes.number.isRequired,
    created_at: PropTypes.string.isRequired,
    username: PropTypes.string.isRequired,
    action: PropTypes.string.isRequired,
    details: PropTypes.string,
  })).isRequired,
}
