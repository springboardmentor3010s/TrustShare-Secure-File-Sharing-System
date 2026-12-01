import { useEffect, useRef, useState } from 'react'
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  CircularProgress,
  LinearProgress,
  List,
  ListItem,
  ListItemText,
  Stack,
  Typography,
} from '@mui/material'
import CloudUploadOutlinedIcon from '@mui/icons-material/CloudUploadOutlined'
import DownloadOutlinedIcon from '@mui/icons-material/DownloadOutlined'
import DeleteIcon from '@mui/icons-material/Delete'
import InsertDriveFileOutlinedIcon from '@mui/icons-material/InsertDriveFileOutlined'
import api from '../../src/api/api'

const MAX_FILE_SIZE = 20 * 1024 * 1024

function formatFileSize(size) {
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / (1024 * 1024)).toFixed(1)} MB`
}

function getErrorMessage(error, fallback) {
  return error.response?.data?.detail || error.message || fallback
}

export default function Myfiles() {
  const fileInputRef = useRef(null)
  const [files, setFiles] = useState([])
  const [loading, setLoading] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [uploadProgress, setUploadProgress] = useState(0)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [isDragging, setIsDragging] = useState(false)

  useEffect(() => {
    let active = true
    api.get('/files/my-files')
      .then((response) => {
        if (active) setFiles(response.data)
      })
      .catch((requestError) => {
        if (active) setError(getErrorMessage(requestError, 'Could not load your files.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [])

  const handleUpload = async (event) => {
    const file = event.target.files?.[0] || event.dataTransfer?.files?.[0]
    if (fileInputRef.current) fileInputRef.current.value = ''
    setNotice('')
    setError('')
    if (!file) return

    if (file.size > MAX_FILE_SIZE) {
      setError('File exceeds the 20 MB limit.')
      return
    }

    const formData = new FormData()
    formData.append('file', file)
    setUploading(true)
    setUploadProgress(0)
    try {
      await api.post('/files/add/file', formData, {
        onUploadProgress: (progressEvent) => {
          if (progressEvent.total) {
            setUploadProgress(Math.round((progressEvent.loaded * 100) / progressEvent.total))
          }
        },
      })
      setNotice(`${file.name} uploaded successfully.`)
      const response = await api.get('/files/my-files')
      setFiles(response.data)
    } catch (requestError) {
      setError(getErrorMessage(requestError, 'File upload failed.'))
    } finally {
      setUploading(false)
      setUploadProgress(0)
    }
  }

  const handleDelete = async (file) => {
    setError('')
    setNotice('')
    try {
      await api.delete(`/files/delete/file/${file.id}`)
      setFiles((currentFiles) => currentFiles.filter((item) => item.id !== file.id))
      setNotice(`${file.name} deleted.`)
    } catch (requestError) {
      setError(getErrorMessage(requestError, 'Could not delete the file.'))
    }
  }

  const handleDownload = async (file) => {
    setError('')
    try {
      const response = await api.get(`/files/download/${file.id}`, {
        responseType: 'blob',
      })
      const downloadUrl = URL.createObjectURL(response.data)
      const link = document.createElement('a')
      link.href = downloadUrl
      link.download = file.name
      document.body.appendChild(link)
      link.click()
      link.remove()
      window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000)
    } catch (requestError) {
      setError(getErrorMessage(requestError, 'Could not download the file.'))
    }
  }

  return (
    <Box>
      <Stack
        direction={{ xs: 'column', sm: 'row' }}
        justifyContent="space-between"
        alignItems={{ xs: 'stretch', sm: 'center' }}
        spacing={2}
        sx={{ mb: 3 }}
      >
        <Box>
          <Typography variant="h4" component="h1">My files</Typography>
          <Typography color="text.secondary">
            Upload and manage your securely stored files.
          </Typography>
        </Box>
        <input
          ref={fileInputRef}
          type="file"
          hidden
          onChange={handleUpload}
          aria-label="Choose a file to upload"
        />
      </Stack>

      <Card
        variant="outlined"
        onDragOver={(event) => {
          event.preventDefault()
          setIsDragging(true)
        }}
        onDragLeave={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget)) setIsDragging(false)
        }}
        onDrop={(event) => {
          event.preventDefault()
          setIsDragging(false)
          handleUpload(event)
        }}
        sx={{
          mb: 3,
          borderWidth: 2,
          borderStyle: 'dashed',
          borderColor: isDragging ? 'primary.main' : 'divider',
          bgcolor: isDragging ? 'action.hover' : 'background.paper',
          transition: 'background-color 160ms ease, border-color 160ms ease',
        }}
      >
        <CardContent>
          <Stack spacing={1.5} alignItems="center" sx={{ py: { xs: 2, sm: 4 } }}>
            <CloudUploadOutlinedIcon color="primary" sx={{ fontSize: 44 }} />
            <Typography variant="h6">
              {isDragging ? 'Drop your file to upload' : 'Drag and drop a file here'}
            </Typography>
            <Typography variant="body2" color="text.secondary">
              or choose a file from your device · Maximum size 20 MB
            </Typography>
            <Button
              variant="contained"
              startIcon={<CloudUploadOutlinedIcon />}
              disabled={uploading}
              onClick={() => fileInputRef.current?.click()}
            >
              {uploading ? 'Uploading…' : 'Choose file'}
            </Button>
          </Stack>
        </CardContent>
      </Card>
      {uploading && (
        <Box sx={{ mb: 2 }}>
          <LinearProgress variant="determinate" value={uploadProgress} />
          <Typography variant="caption" color="text.secondary">
            Uploading… {uploadProgress}%
          </Typography>
        </Box>
      )}
      {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
      {notice && <Alert severity="success" sx={{ mb: 2 }}>{notice}</Alert>}

      <Card>
        <CardContent>
          <Typography variant="h6" component="h2">Your uploads</Typography>
          {loading ? (
            <Stack alignItems="center" sx={{ py: 5 }}>
              <CircularProgress aria-label="Loading files" />
            </Stack>
          ) : files.length === 0 ? (
            <Typography color="text.secondary" sx={{ py: 4, textAlign: 'center' }}>
              You haven’t uploaded any files yet.
            </Typography>
          ) : (
            <List>
              {files.map((file) => (
                <ListItem
                  key={file.id}
                  divider
                  secondaryAction={
                    <Stack direction="row" spacing={1}>
                      <Button
                        color="primary"
                        aria-label={`Download ${file.name}`}
                        onClick={() => handleDownload(file)}
                      >
                        <DownloadOutlinedIcon />
                      </Button>
                      <Button
                        color="error"
                        aria-label={`Delete ${file.name}`}
                        onClick={() => handleDelete(file)}
                      >
                        <DeleteIcon />
                      </Button>
                    </Stack>
                  }
                >
                  <InsertDriveFileOutlinedIcon color="action" sx={{ mr: 2 }} />
                  <ListItemText
                    primary={file.name}
                    secondary={`${file.type} · ${formatFileSize(file.size)} · ${new Date(file.created_at).toLocaleString()}`}
                  />
                </ListItem>
              ))}
            </List>
          )}
        </CardContent>
      </Card>
    </Box>
  )
}
