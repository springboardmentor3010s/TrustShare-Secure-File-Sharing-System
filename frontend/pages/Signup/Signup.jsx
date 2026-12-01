import { useState } from 'react'
import { Alert, Button, Stack, TextField, Typography } from '@mui/material'
import { Link, useNavigate } from 'react-router-dom'
import axios from 'axios'
import AuthLayout from '../../components/AuthLayout'

export default function Signup() {
  const navigate = useNavigate()
  const [form, setForm] = useState({ username: '', email: '', password: '', confirmPassword: '' })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const update = (field) => (event) => setForm((current) => ({ ...current, [field]: event.target.value }))

  const onSubmit = async (event) => {
    event.preventDefault()
    setError('')
    if (form.password !== form.confirmPassword) {
      setError('Passwords do not match.')
      return
    }
    setLoading(true)
    const userData = {
      username: form.username.trim(),
      email: form.email.trim(),
      password: form.password,
      role: 'user',
    }
    try {
      await axios.post(`${import.meta.env.VITE_BACKEND_URL}/users/create`, userData)
      navigate('/verify', { state: { userData } })
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Could not start registration. Please try again.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthLayout
      title="Create your account"
      subtitle="Register with your email, then verify it to get started."
      footer={<>Already registered? <Link to="/signin">Sign in</Link></>}
    >
      <Stack component="form" spacing={2} onSubmit={onSubmit}>
        {error && <Alert severity="error">{error}</Alert>}
        <TextField label="Full name" autoComplete="name" required fullWidth inputProps={{ minLength: 3, maxLength: 100 }} value={form.username} onChange={update('username')} />
        <TextField label="Email address" type="email" autoComplete="email" required fullWidth value={form.email} onChange={update('email')} />
        <TextField label="Password" type="password" autoComplete="new-password" required fullWidth inputProps={{ minLength: 8, maxLength: 128 }} value={form.password} onChange={update('password')} />
        <TextField label="Confirm password" type="password" autoComplete="new-password" required fullWidth value={form.confirmPassword} onChange={update('confirmPassword')} />
        <Button type="submit" variant="contained" size="large" disabled={loading}>
          {loading ? 'Sending verification code…' : 'Continue'}
        </Button>
        <Typography variant="caption" color="text.secondary" textAlign="center">
          New accounts are created with standard user access.
        </Typography>
      </Stack>
    </AuthLayout>
  )
}
