import { useEffect, useState } from 'react'
import {
  Alert,
  Avatar,
  Box,
  Button,
  Card,
  CardContent,
  CircularProgress,
  Stack,
  Typography,
} from '@mui/material'
import { useNavigate } from 'react-router-dom'
import api from '../../src/api/api'
import TrustShareAppBar from '../../components/TrustShareAppBar'

export default function Profile() {
  const navigate = useNavigate()
  const [profile, setProfile] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [reloadCount, setReloadCount] = useState(0)

  useEffect(() => {
    let active = true
    const accessToken = localStorage.getItem('access_token')
    const profileRequest = accessToken
      ? api.get('/users/myprofile', {
        headers: { Authorization: `Bearer ${accessToken}` },
      })
      : Promise.reject(new Error('No access token found. Please sign in again.'))

    profileRequest
      .then((response) => {
        if (active) setProfile(response.data)
      })
      .catch((requestError) => {
        if (!active) return
        if (!accessToken || requestError.response?.status === 401) {
          setError('Your session has expired. Please sign in again.')
        } else {
          setError(requestError.response?.data?.detail || 'Could not load your profile.')
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [reloadCount])

  const retryProfileLoad = () => {
    setLoading(true)
    setError('')
    setReloadCount((count) => count + 1)
  }

  return (
    <Box sx={{ minHeight: '100vh', bgcolor: 'background.default' }}>
      <TrustShareAppBar />
      <Box component="main" sx={{ maxWidth: 760, mx: 'auto', p: { xs: 2, sm: 4 }, pt: 11, my:10 }}>
        <Typography variant="h4" component="h1" gutterBottom>
          Profile
        </Typography>
        <Typography color="text.secondary" sx={{ mb: 3 }}>
          Your account information
        </Typography>

        {loading ? (
          <Stack alignItems="center" sx={{ py: 8 }}>
            <CircularProgress aria-label="Loading profile" />
          </Stack>
        ) : error ? (
          <Stack spacing={2}>
            <Alert severity="error">{error}</Alert>
            {error.includes('session has expired') ? (
              <Button variant="contained" onClick={() => navigate('/signin')}>
                Sign in
              </Button>
            ) : (
              <Button variant="contained" onClick={retryProfileLoad}>
                Try again
              </Button>
            )}
          </Stack>
        ) : profile ? (
          <Card>
            <CardContent>
              <Stack direction="row" spacing={2} alignItems="center" sx={{ mb: 3 }}>
                <Avatar sx={{ width: 64, height: 64 }}>
                  {profile.username?.charAt(0)?.toUpperCase()}
                </Avatar>
                <Box>
                  <Typography variant="h5">{profile.username}</Typography>
                  <Typography color="text.secondary">{profile.email}</Typography>
                </Box>
              </Stack>
              <Stack spacing={2}>
                <Box>
                  <Typography variant="overline" color="text.secondary">User ID</Typography>
                  <Typography>{profile.id}</Typography>
                </Box>
                <Box>
                  <Typography variant="overline" color="text.secondary">Multi-factor authentication</Typography>
                  <Typography>{profile.mfa ? 'Enabled' : 'Disabled'}</Typography>
                </Box>
                <Box>
                  <Typography variant="overline" color="text.secondary">OAuth</Typography>
                  <Typography>{profile.oauth ? 'Enabled' : 'Disabled'}</Typography>
                </Box>
              </Stack>
            </CardContent>
          </Card>
        ) : null}
      </Box>
    </Box>
  )
}
