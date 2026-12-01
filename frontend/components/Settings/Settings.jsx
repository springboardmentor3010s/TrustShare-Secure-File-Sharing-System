import { useEffect, useState } from 'react'
import {
  Alert,
  Avatar,
  Box,
  Card,
  CardContent,
  CircularProgress,
  Divider,
  Stack,
  Typography,
} from '@mui/material'
import SettingsOutlinedIcon from '@mui/icons-material/SettingsOutlined'
import SecurityOutlinedIcon from '@mui/icons-material/SecurityOutlined'
import api from '../../src/api/api'

export default function Settings() {
  const [profile, setProfile] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    api.get('/users/myprofile')
      .then(({ data }) => {
        if (active) setProfile(data)
      })
      .catch((requestError) => {
        if (active) setError(requestError.response?.data?.detail || 'Could not load account settings.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [])

  return (
    <Box>
      <Stack direction="row" spacing={2} alignItems="center" sx={{ mb: 3 }}>
        <SettingsOutlinedIcon color="primary" sx={{ fontSize: 36 }} />
        <Box>
          <Typography variant="h4" component="h1">Settings</Typography>
          <Typography color="text.secondary">Review your account and security status.</Typography>
        </Box>
      </Stack>
      {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
      {loading ? (
        <Stack alignItems="center" sx={{ py: 6 }}><CircularProgress /></Stack>
      ) : profile ? (
        <Stack spacing={2} sx={{ maxWidth: 760 }}>
          <Card><CardContent>
            <Stack direction="row" spacing={2} alignItems="center">
              <Avatar sx={{ width: 56, height: 56 }}>{profile.username?.[0]?.toUpperCase()}</Avatar>
              <Box>
                <Typography variant="h6">{profile.username}</Typography>
                <Typography color="text.secondary">{profile.email}</Typography>
              </Box>
            </Stack>
            <Divider sx={{ my: 2 }} />
            <Typography variant="body2" color="text.secondary">
              Account details are managed by TrustShare. Contact your administrator if you need to change your email or username.
            </Typography>
          </CardContent></Card>
          <Card><CardContent>
            <Stack direction="row" spacing={1} alignItems="center" sx={{ mb: 2 }}>
              <SecurityOutlinedIcon color="primary" />
              <Typography variant="h6">Security</Typography>
            </Stack>
            <Stack spacing={1}>
              <Typography>Multi-factor authentication: <strong>{profile.mfa ? 'Enabled' : 'Disabled'}</strong></Typography>
              <Typography>OAuth sign-in: <strong>{profile.oauth ? 'Enabled' : 'Disabled'}</strong></Typography>
              <Typography>File encryption: <strong>AES-256-GCM</strong></Typography>
            </Stack>
          </CardContent></Card>
        </Stack>
      ) : null}
    </Box>
  )
}
