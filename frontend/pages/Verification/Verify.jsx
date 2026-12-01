import { useState } from 'react'
import { Alert, Button, Stack, Typography } from '@mui/material'
import OtpInput from 'react-otp-input'
import { useLocation, useNavigate } from 'react-router-dom'
import axios from 'axios'
import AuthLayout from '../../components/AuthLayout'

export default function Verify() {
  const [otp, setOtp] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const location = useLocation()
  const navigate = useNavigate()
  const userData = location.state?.userData

  const onSubmit = async (event) => {
    event.preventDefault()
    setError('')
    if (!userData) {
      setError('Registration details are missing. Please start registration again.')
      return
    }
    if (!/^\d{6}$/.test(otp)) {
      setError('Enter the six-digit verification code.')
      return
    }
    setLoading(true)
    try {
      await axios.post(`${import.meta.env.VITE_BACKEND_URL}/users/verify`, { ...userData, otp })
      navigate('/signin', { replace: true, state: { verified: true } })
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Verification failed. Check the code and try again.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthLayout
      title="Verify your email"
      subtitle={userData ? `Enter the six-digit code sent to ${userData.email}.` : 'Complete registration to verify your email.'}
      footer={!userData && <>Need to start again? <Button onClick={() => navigate('/signup')}>Go to sign up</Button></>}
    >
      <Stack component="form" spacing={3} alignItems="center" onSubmit={onSubmit}>
        {error && <Alert severity="error" sx={{ width: '100%' }}>{error}</Alert>}
        <OtpInput
          value={otp}
          onChange={setOtp}
          numInputs={6}
          shouldAutoFocus
          renderInput={(props, index) => <input {...props} aria-label={`Verification digit ${index + 1}`} />}
          inputStyle={{
            width: 'clamp(38px, 11vw, 52px)',
            height: 56,
            margin: '0 4px',
            borderRadius: 10,
            border: '1px solid #cbd5e1',
            fontSize: 22,
            background: '#fff',
          }}
        />
        <Button type="submit" variant="contained" size="large" fullWidth disabled={loading || !userData}>
          {loading ? 'Verifying…' : 'Verify email'}
        </Button>
        <Typography variant="caption" color="text.secondary">
          The verification code expires after five minutes.
        </Typography>
      </Stack>
    </AuthLayout>
  )
}
