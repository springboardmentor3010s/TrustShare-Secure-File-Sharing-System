import { useEffect, useMemo, useState } from 'react'
import {
  Alert,
  Box,
  Card,
  CardContent,
  CircularProgress,
  LinearProgress,
  Stack,
  Typography,
} from '@mui/material'
import AnalyticsOutlinedIcon from '@mui/icons-material/AnalyticsOutlined'
import InsertDriveFileOutlinedIcon from '@mui/icons-material/InsertDriveFileOutlined'
import StorageOutlinedIcon from '@mui/icons-material/StorageOutlined'
import api from '../../src/api/api'

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(1)} GB`
}

export default function Analytics() {
  const [files, setFiles] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    api.get('/files/my-files')
      .then(({ data }) => {
        if (active) setFiles(data)
      })
      .catch((requestError) => {
        if (active) setError(requestError.response?.data?.detail || 'Could not load your file analytics.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [])

  const analytics = useMemo(() => {
    const totalBytes = files.reduce((total, file) => total + file.size, 0)
    const byType = files.reduce((types, file) => {
      const type = file.type?.split('/')[0] || 'other'
      types[type] = (types[type] || 0) + 1
      return types
    }, {})
    const types = Object.entries(byType).sort((a, b) => b[1] - a[1])
    const peak = Math.max(1, ...types.map(([, count]) => count))
    return { totalBytes, types, peak }
  }, [files])

  return (
    <Box>
      <Stack direction="row" spacing={2} alignItems="center" sx={{ mb: 3 }}>
        <AnalyticsOutlinedIcon color="primary" sx={{ fontSize: 36 }} />
        <Box>
          <Typography variant="h4" component="h1">Your storage</Typography>
          <Typography color="text.secondary">An overview of files in your account.</Typography>
        </Box>
      </Stack>
      {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
      {loading ? (
        <Stack alignItems="center" sx={{ py: 6 }}><CircularProgress /></Stack>
      ) : (
        <>
          <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr' }, gap: 2, mb: 3 }}>
            <Card><CardContent>
              <Stack direction="row" spacing={2} alignItems="center">
                <InsertDriveFileOutlinedIcon color="primary" />
                <Box>
                  <Typography color="text.secondary" variant="body2">Total files</Typography>
                  <Typography variant="h4">{files.length}</Typography>
                </Box>
              </Stack>
            </CardContent></Card>
            <Card><CardContent>
              <Stack direction="row" spacing={2} alignItems="center">
                <StorageOutlinedIcon color="primary" />
                <Box>
                  <Typography color="text.secondary" variant="body2">Storage used</Typography>
                  <Typography variant="h4">{formatBytes(analytics.totalBytes)}</Typography>
                </Box>
              </Stack>
            </CardContent></Card>
          </Box>
          <Card><CardContent>
            <Typography variant="h6" component="h2" sx={{ mb: 2 }}>File types</Typography>
            {analytics.types.length ? analytics.types.map(([type, count]) => (
              <Box key={type} sx={{ mb: 2 }}>
                <Stack direction="row" justifyContent="space-between" sx={{ mb: 0.5 }}>
                  <Typography sx={{ textTransform: 'capitalize' }}>{type}</Typography>
                  <Typography color="text.secondary">{count} {count === 1 ? 'file' : 'files'}</Typography>
                </Stack>
                <LinearProgress variant="determinate" value={(count / analytics.peak) * 100} sx={{ height: 8, borderRadius: 4 }} />
              </Box>
            )) : (
              <Typography color="text.secondary">Upload files to see storage analytics.</Typography>
            )}
          </CardContent></Card>
        </>
      )}
    </Box>
  )
}
