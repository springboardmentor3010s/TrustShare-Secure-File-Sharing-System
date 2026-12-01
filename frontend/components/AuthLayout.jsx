import { Box, Container, Paper, Typography } from '@mui/material'
import ShieldOutlinedIcon from '@mui/icons-material/ShieldOutlined'
import PropTypes from 'prop-types'

export default function AuthLayout({ title, subtitle, children, footer }) {
  return (
    <Box
      sx={{
        minHeight: '100vh',
        display: 'grid',
        placeItems: 'center',
        p: { xs: 2, sm: 4 },
        background: 'radial-gradient(circle at 15% 15%, #dbeafe 0, transparent 38%), linear-gradient(135deg, #f8fafc 0%, #eef2ff 100%)',
      }}
    >
      <Container maxWidth="sm" disableGutters>
        <Box sx={{ textAlign: 'center', mb: 3 }}>
          <Box
            sx={{
              display: 'inline-flex',
              p: 1.5,
              mb: 1.5,
              borderRadius: 3,
              color: 'primary.main',
              bgcolor: 'primary.50',
            }}
          >
            <ShieldOutlinedIcon fontSize="large" />
          </Box>
          <Typography variant="h4" fontWeight={800} color="text.primary">TrustShare</Typography>
          <Typography color="text.secondary">Private file sharing, protected end to end.</Typography>
        </Box>
        <Paper elevation={4} sx={{ p: { xs: 3, sm: 5 }, borderRadius: 4 }}>
          <Typography variant="h5" fontWeight={700} gutterBottom>{title}</Typography>
          <Typography color="text.secondary" sx={{ mb: 3 }}>{subtitle}</Typography>
          {children}
          {footer && <Box sx={{ mt: 3, textAlign: 'center' }}>{footer}</Box>}
        </Paper>
      </Container>
    </Box>
  )
}

AuthLayout.propTypes = {
  title: PropTypes.string.isRequired,
  subtitle: PropTypes.string.isRequired,
  children: PropTypes.node.isRequired,
  footer: PropTypes.node,
}
