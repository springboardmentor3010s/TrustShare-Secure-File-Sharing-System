import { useEffect, useState } from 'react'
import {
  Alert,
  Box,
  Card,
  CardContent,
  CircularProgress,
  List,
  ListItem,
  ListItemText,
  Stack,
  Typography,
} from '@mui/material'
import NotificationsOutlinedIcon from '@mui/icons-material/NotificationsOutlined'
import api from '../../src/api/api'

export default function Notifications() {
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    api.get('/users/myactivity', { params: { limit: 30 } })
      .then(({ data }) => {
        if (active) setItems(data)
      })
      .catch((requestError) => {
        if (active) setError(requestError.response?.data?.detail || 'Could not load updates.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [])

  return (
    <Box>
      <Stack direction="row" spacing={2} alignItems="center" sx={{ mb: 3 }}>
        <NotificationsOutlinedIcon color="primary" sx={{ fontSize: 36 }} />
        <Box>
          <Typography variant="h4" component="h1">Notifications</Typography>
          <Typography color="text.secondary">Recent updates about your TrustShare account.</Typography>
        </Box>
      </Stack>
      {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
      <Card><CardContent>
        {loading ? (
          <Stack alignItems="center" sx={{ py: 6 }}><CircularProgress /></Stack>
        ) : items.length ? (
          <List>
            {items.map((item) => (
              <ListItem key={item.id} divider>
                <ListItemText
                  primary={item.action.replaceAll('_', ' ')}
                  secondary={`${item.details || 'Account update'} · ${new Date(item.created_at).toLocaleString()}`}
                  slotProps={{ primary: { sx: { textTransform: 'capitalize' } } }}
                />
              </ListItem>
            ))}
          </List>
        ) : (
          <Typography color="text.secondary" sx={{ py: 5, textAlign: 'center' }}>
            You’re all caught up. New account updates will appear here.
          </Typography>
        )}
      </CardContent></Card>
    </Box>
  )
}
