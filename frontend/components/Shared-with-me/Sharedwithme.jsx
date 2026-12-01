import { useEffect, useState } from 'react'
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  CircularProgress,
  List,
  ListItem,
  ListItemText,
  Stack,
  TextField,
  Typography,
} from '@mui/material'
import DownloadOutlinedIcon from '@mui/icons-material/DownloadOutlined'
import PeopleAltOutlinedIcon from '@mui/icons-material/PeopleAltOutlined'
import InsertDriveFileOutlinedIcon from '@mui/icons-material/InsertDriveFileOutlined'
import api from '../../src/api/api'

export default function Sharedwithme() {
  const [link, setLink] = useState('')
  const [error, setError] = useState('')
  const [downloading, setDownloading] = useState(false)
  const [sharedFiles, setSharedFiles] = useState([])
  const [loadingShared, setLoadingShared] = useState(true)

  useEffect(() => {
    api.get('/files/shared-with-me')
      .then(({ data }) => setSharedFiles(data))
      .catch((requestError) => setError(requestError.response?.data?.detail || 'Could not load shared files.'))
      .finally(() => setLoadingShared(false))
  }, [])

  const handleDirectDownload = async (file) => {
    setError('')
    try {
      const response = await api.get(`/files/download/${file.id}`, { responseType: 'blob' })
      const downloadUrl = URL.createObjectURL(response.data)
      const anchor = document.createElement('a')
      anchor.href = downloadUrl
      anchor.download = file.name
      document.body.appendChild(anchor)
      anchor.click()
      anchor.remove()
      window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000)
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Could not download the shared file.')
    }
  }

  const handleDownload = async (event) => {
    event.preventDefault()
    setError('')
    let token
    try {
      const parsed = new URL(link)
      const expectedOrigin = new URL(import.meta.env.VITE_BACKEND_URL).origin
      if (parsed.origin !== expectedOrigin) throw new Error('Use a TrustShare share link.')
      token = parsed.pathname.match(/\/files\/download-link\/([^/]+)$/)?.[1]
      if (!token) throw new Error('This link does not look like a TrustShare file link.')
    } catch (requestError) {
      setError(requestError.message || 'Enter a valid share link.')
      return
    }

    setDownloading(true)
    try {
      const response = await api.get(`/files/download-link/${encodeURIComponent(token)}`, { responseType: 'blob' })
      const downloadUrl = URL.createObjectURL(response.data)
      const anchor = document.createElement('a')
      anchor.href = downloadUrl
      const disposition = response.headers['content-disposition'] || ''
      const encodedFilename = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1]
      anchor.download = encodedFilename ? decodeURIComponent(encodedFilename) : 'shared-file'
      document.body.appendChild(anchor)
      anchor.click()
      anchor.remove()
      window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000)
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'The share link may have expired or is invalid.')
    } finally {
      setDownloading(false)
    }
  }

  return (
    <Box>
      <Stack direction="row" spacing={2} alignItems="center" sx={{ mb: 3 }}>
        <PeopleAltOutlinedIcon color="primary" sx={{ fontSize: 36 }} />
        <Box>
          <Typography variant="h4" component="h1">Shared with me</Typography>
          <Typography color="text.secondary">Download a file using a secure link shared with you.</Typography>
        </Box>
      </Stack>
      <Card sx={{ maxWidth: 720 }}>
        <CardContent sx={{ p: { xs: 2, sm: 4 } }}>
          <Typography variant="h6" component="h2" gutterBottom>Open a shared file</Typography>
          <Typography color="text.secondary" sx={{ mb: 3 }}>
            Paste the TrustShare link you received. Links expire after one hour.
          </Typography>
          {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
          <Box component="form" onSubmit={handleDownload}>
            <Stack spacing={2}>
              <TextField
                fullWidth
                label="Share link"
                placeholder="https://…/files/download-link/…"
                value={link}
                onChange={(event) => setLink(event.target.value)}
                required
              />
              <Button
                type="submit"
                variant="contained"
                startIcon={<DownloadOutlinedIcon />}
                disabled={downloading}
                sx={{ alignSelf: 'flex-start' }}
              >
                {downloading ? 'Downloading…' : 'Download file'}
              </Button>
            </Stack>
          </Box>
        </CardContent>
      </Card>
      <Card sx={{ maxWidth: 720, mt: 3 }}>
        <CardContent>
          <Typography variant="h6" component="h2">Directly shared files</Typography>
          {loadingShared ? (
            <Stack alignItems="center" sx={{ py: 4 }}><CircularProgress /></Stack>
          ) : sharedFiles.length ? (
            <List>
              {sharedFiles.map((file) => (
                <ListItem key={file.id} divider secondaryAction={
                  <Button startIcon={<DownloadOutlinedIcon />} onClick={() => handleDirectDownload(file)}>Download</Button>
                }>
                  <InsertDriveFileOutlinedIcon color="action" sx={{ mr: 2 }} />
                  <ListItemText primary={file.name} secondary={`${file.type} · ${new Date(file.created_at).toLocaleString()}`} />
                </ListItem>
              ))}
            </List>
          ) : (
            <Typography color="text.secondary" sx={{ py: 4, textAlign: 'center' }}>No files have been directly shared with you.</Typography>
          )}
        </CardContent>
      </Card>
    </Box>
  )
}
