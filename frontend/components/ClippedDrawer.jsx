import { useState } from 'react'
import useMediaQuery from '@mui/material/useMediaQuery'
import { useTheme } from '@mui/material/styles'
import Box from '@mui/material/Box'
import Drawer from '@mui/material/Drawer'
import CssBaseline from '@mui/material/CssBaseline'
import Toolbar from '@mui/material/Toolbar'
import List from '@mui/material/List'
import Divider from '@mui/material/Divider'
import ListItem from '@mui/material/ListItem'
import ListItemButton from '@mui/material/ListItemButton'
import ListItemIcon from '@mui/material/ListItemIcon'
import ListItemText from '@mui/material/ListItemText'
import FolderOutlinedIcon from '@mui/icons-material/FolderOutlined'
import PeopleAltOutlinedIcon from '@mui/icons-material/PeopleAltOutlined'
import ShareOutlinedIcon from '@mui/icons-material/ShareOutlined'
import AccessTimeIcon from '@mui/icons-material/AccessTime'
import HistoryIcon from '@mui/icons-material/History'
import NotificationsOutlinedIcon from '@mui/icons-material/NotificationsOutlined'
import AnalyticsOutlinedIcon from '@mui/icons-material/AnalyticsOutlined'
import StorageOutlinedIcon from '@mui/icons-material/StorageOutlined'
import { useLocation } from 'react-router-dom'

import TrustShareAppBar from './TrustShareAppBar'
import Myfiles from './myfiles/Myfiles'
import Notifications from './Notifications/Notifications'
import Sharedbyme from './Shared-by-me/Sharedbyme'
import Sharedwithme from './Shared-with-me/Sharedwithme'
import Recent from './Recent/Recent'
import Activity from './Activity/Activity'
import Analytics from './Analytics/Analytics'
import Settings from './Settings/Settings'

const drawerWidth = 240
const menuItems = [
  { text: 'My files', icon: <FolderOutlinedIcon /> },
  { text: 'Shared with me', icon: <PeopleAltOutlinedIcon /> },
  { text: 'Shared by me', icon: <ShareOutlinedIcon /> },
  { text: 'Recent', icon: <AccessTimeIcon /> },
  { text: 'Activity', icon: <HistoryIcon /> },
  { text: 'Notifications', icon: <NotificationsOutlinedIcon /> },
  { text: 'Analytics', icon: <AnalyticsOutlinedIcon /> },
  { text: 'Settings', icon: <StorageOutlinedIcon /> },
]

export default function ClippedDrawer() {
  const location = useLocation()
  const theme = useTheme()
  const isDesktop = useMediaQuery(theme.breakpoints.up('md'))
  const [mobileOpen, setMobileOpen] = useState(false)
  const [page, setPage] = useState(location.state?.page || 'My files')

  const renderPage = () => {
    switch (page) {
      case 'Notifications':
        return <Notifications />
      case 'Analytics':
        return <Analytics />
      case 'Shared with me':
        return <Sharedwithme />
      case 'Shared by me':
        return <Sharedbyme />
      case 'Settings':
        return <Settings />
      case 'Recent':
        return <Recent />
      case 'Activity':
        return <Activity />
      case 'My files':
      default:
        return <Myfiles />
    }
  }

  return (
    <Box sx={{ display: 'flex' }}>
      <CssBaseline />
      <TrustShareAppBar onMenuClick={() => setMobileOpen(true)} />

      <Drawer
        variant={isDesktop ? 'permanent' : 'temporary'}
        open={isDesktop || mobileOpen}
        onClose={() => setMobileOpen(false)}
        sx={{
          width: drawerWidth,
          flexShrink: 0,
          '& .MuiDrawer-paper': { width: drawerWidth, boxSizing: 'border-box' },
        }}
      >
        <Toolbar />
        <Box sx={{ overflow: 'auto' }}>
          <List>
            {menuItems.map((item) => (
              <ListItem key={item.text} disablePadding>
                <ListItemButton
                  selected={page === item.text}
                  onClick={() => {
                    setPage(item.text)
                    setMobileOpen(false)
                  }}
                >
                  <ListItemIcon>{item.icon}</ListItemIcon>
                  <ListItemText primary={item.text} />
                </ListItemButton>
              </ListItem>
            ))}
          </List>
          <Divider />
        </Box>
      </Drawer>

      <Box component="main" sx={{ flexGrow: 1, p: { xs: 2, sm: 3 }, minWidth: 0 }}>
        <Toolbar />
        {renderPage()}
      </Box>
    </Box>
  )
}
