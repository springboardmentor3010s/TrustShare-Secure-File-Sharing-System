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
import AccessTimeIcon from '@mui/icons-material/AccessTime'
import InsertDriveFileOutlinedIcon from '@mui/icons-material/InsertDriveFileOutlined'
import api from '../../src/api/api'

function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export default function Recent() {
  const [files, setFiles] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    api.get('/files/my-files')
      .then(({ data }) => {
        if (active) setFiles(data.slice(0, 10))
      })
      .catch((requestError) => {
        if (active) setError(requestError.response?.data?.detail || 'Could not load recent files.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [])

  return (
    <Box>
      <Stack direction="row" spacing={2} alignItems="center" sx={{ mb: 3 }}>
        <AccessTimeIcon color="primary" sx={{ fontSize: 36 }} />
        <Box>
          <Typography variant="h4" component="h1">Recent files</Typography>
          <Typography color="text.secondary">Your latest uploads, newest first.</Typography>
        </Box>
      </Stack>
      {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
      <Card>
        <CardContent>
          {loading ? (
            <Stack alignItems="center" sx={{ py: 6 }}><CircularProgress /></Stack>
          ) : files.length ? (
            <List>
              {files.map((file) => (
                <ListItem key={file.id} divider>
                  <InsertDriveFileOutlinedIcon color="action" sx={{ mr: 2 }} />
                  <ListItemText
                    primary={file.name}
                    secondary={`${formatSize(file.size)} · ${new Date(file.created_at).toLocaleString()}`}
                  />
                </ListItem>
              ))}
            </List>
          ) : (
            <Typography color="text.secondary" sx={{ py: 5, textAlign: 'center' }}>
              No uploads yet. Your recent files will appear here.
            </Typography>
          )}
        </CardContent>
      </Card>
    </Box>
  )
}
