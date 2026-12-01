import { useState } from 'react'
import { Alert, Button, Stack, TextField, Typography } from '@mui/material'
import { Link, useNavigate } from 'react-router-dom'
import axios from 'axios'
import AuthLayout from '../../components/AuthLayout'

export default function Signin() {
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const onSubmit = async (event) => {
    event.preventDefault()
    setLoading(true)
    setError('')
    const formData = new URLSearchParams()
    formData.append('username', email)
    formData.append('password', password)
    try {
      const { data } = await axios.post(`${import.meta.env.VITE_BACKEND_URL}/users/login`, formData, {
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      })
      if (!data.access_token) throw new Error('Login response did not include an access token.')
      localStorage.setItem('access_token', data.access_token)
      localStorage.setItem('user_role', String(data.role ?? 0))
      if (data.refresh_token) localStorage.setItem('refresh_token', data.refresh_token)
      if (data.token_type) localStorage.setItem('token_type', data.token_type)
      navigate(data.role === 1 ? '/admin' : '/home', { replace: true })
    } catch (requestError) {
      setError(requestError.response?.data?.detail || requestError.message || 'Sign in failed. Please try again.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthLayout
      title="Welcome back"
      subtitle="Sign in to securely access your files."
      footer={<>New to TrustShare? <Link to="/signup">Create an account</Link></>}
    >
      <Stack component="form" spacing={2} onSubmit={onSubmit}>
        {error && <Alert severity="error">{error}</Alert>}
        <TextField
          label="Email address"
          type="email"
          autoComplete="email"
          required
          fullWidth
          value={email}
          onChange={(event) => setEmail(event.target.value)}
        />
        <TextField
          label="Password"
          type="password"
          autoComplete="current-password"
          required
          fullWidth
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <Button type="submit" variant="contained" size="large" disabled={loading}>
          {loading ? 'Signing in…' : 'Sign in'}
        </Button>
        <Typography variant="caption" color="text.secondary" textAlign="center">
          Your credentials are sent securely to the TrustShare backend.
        </Typography>
      </Stack>
    </AuthLayout>
  )
}
