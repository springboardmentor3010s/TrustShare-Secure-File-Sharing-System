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
import ContentCopyOutlinedIcon from '@mui/icons-material/ContentCopyOutlined'
import ShareOutlinedIcon from '@mui/icons-material/ShareOutlined'
import InsertDriveFileOutlinedIcon from '@mui/icons-material/InsertDriveFileOutlined'
import api from '../../src/api/api'

export default function Sharedbyme() {
  const [files, setFiles] = useState([])
  const [loading, setLoading] = useState(true)
  const [sharingId, setSharingId] = useState(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [shareLink, setShareLink] = useState('')

  useEffect(() => {
    let active = true
    api.get('/files/my-files')
      .then(({ data }) => {
        if (active) setFiles(data)
      })
      .catch((requestError) => {
        if (active) setError(requestError.response?.data?.detail || 'Could not load your files.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [])

  const createShareLink = async (file) => {
    setSharingId(file.id)
    setError('')
    setNotice('')
    try {
      const { data } = await api.post(`/files/create/link/${file.id}`)
      const url = new URL(data.download_url, import.meta.env.VITE_BACKEND_URL).toString()
      setShareLink(url)
      try {
        await navigator.clipboard.writeText(url)
        setNotice(`A one-hour link for ${file.name} was copied to your clipboard.`)
      } catch {
        setNotice(`A one-hour link for ${file.name} is ready. Copy it below.`)
      }
    } catch (requestError) {
      if (requestError.response?.data?.detail) {
        setError(requestError.response.data.detail)
      } else {
        setError('Could not create or copy the share link. Check clipboard permissions and try again.')
      }
    } finally {
      setSharingId(null)
    }
  }

  return (
    <Box>
      <Stack direction="row" spacing={2} alignItems="center" sx={{ mb: 3 }}>
        <ShareOutlinedIcon color="primary" sx={{ fontSize: 36 }} />
        <Box>
          <Typography variant="h4" component="h1">Shared by me</Typography>
          <Typography color="text.secondary">Create secure, one-hour download links for your files.</Typography>
        </Box>
      </Stack>
      {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
      {notice && (
        <Stack spacing={1} sx={{ mb: 2 }}>
          <Alert severity="success">{notice}</Alert>
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1}>
            <TextField fullWidth size="small" label="Share link" value={shareLink} InputProps={{ readOnly: true }} />
            <Button
              variant="outlined"
              startIcon={<ContentCopyOutlinedIcon />}
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(shareLink)
                  setNotice('Share link copied.')
                } catch {
                  setError('Clipboard access is unavailable. Select and copy the share link manually.')
                }
              }}
            >
              Copy
            </Button>
          </Stack>
        </Stack>
      )}
      <Card><CardContent>
        <Typography variant="h6" component="h2">Your files</Typography>
        <Typography color="text.secondary" variant="body2" sx={{ mb: 2 }}>
          Anyone with a link can download that file until the link expires. Share it only with people you trust.
        </Typography>
        {loading ? (
          <Stack alignItems="center" sx={{ py: 6 }}><CircularProgress /></Stack>
        ) : files.length ? (
          <List>
            {files.map((file) => (
              <ListItem
                key={file.id}
                divider
                secondaryAction={
                  <Button
                    variant="outlined"
                    startIcon={sharingId === file.id ? <CircularProgress size={16} /> : <ContentCopyOutlinedIcon />}
                    disabled={sharingId !== null}
                    onClick={() => createShareLink(file)}
                  >
                    {sharingId === file.id ? 'Creating…' : 'Create link'}
                  </Button>
                }
              >
                <InsertDriveFileOutlinedIcon color="action" sx={{ mr: 2 }} />
                <ListItemText primary={file.name} secondary={`${file.type} · ${new Date(file.created_at).toLocaleString()}`} />
              </ListItem>
            ))}
          </List>
        ) : (
          <Typography color="text.secondary" sx={{ py: 5, textAlign: 'center' }}>
            Upload a file first, then you can create a share link for it.
          </Typography>
        )}
      </CardContent></Card>
    </Box>
  )
}
