import { Box, Button, Paper, Typography } from '@mui/material'
import { Link } from 'react-router-dom'

export default function NotFound() {
  return (
    <Box sx={{ minHeight: '100vh', display: 'grid', placeItems: 'center', p: 2, bgcolor: 'grey.50' }}>
      <Paper sx={{ maxWidth: 480, p: { xs: 3, sm: 5 }, textAlign: 'center', borderRadius: 4 }}>
        <Typography variant="overline" color="primary">404 · Page not found</Typography>
        <Typography variant="h4" component="h1" sx={{ my: 1 }}>This page isn’t here</Typography>
        <Typography color="text.secondary" sx={{ mb: 3 }}>
          The link may be incorrect, or the page may have moved.
        </Typography>
        <Button component={Link} to="/home" variant="contained">Back to TrustShare</Button>
      </Paper>
    </Box>
  )
}
