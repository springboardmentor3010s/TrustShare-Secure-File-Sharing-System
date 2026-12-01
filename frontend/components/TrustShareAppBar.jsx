import { useState } from 'react'
import AppBar from '@mui/material/AppBar'
import IconButton from '@mui/material/IconButton'
import Menu from '@mui/material/Menu'
import MenuItem from '@mui/material/MenuItem'
import Toolbar from '@mui/material/Toolbar'
import Typography from '@mui/material/Typography'
import AccountCircleIcon from '@mui/icons-material/AccountCircle'
import AdminPanelSettingsOutlinedIcon from '@mui/icons-material/AdminPanelSettingsOutlined'
import MenuIcon from '@mui/icons-material/Menu'
import { useNavigate } from 'react-router-dom'
import Button from '@mui/material/Button'
import PropTypes from 'prop-types'

export default function TrustShareAppBar({ onMenuClick }) {
  const navigate = useNavigate()
  const [anchorEl, setAnchorEl] = useState(null)

  const closeMenu = () => setAnchorEl(null)
  const handleMenuItemClick = (item) => {
    closeMenu()
    if (item === 'Profile') {
      navigate('/profile')
    } else if (item === 'Admin dashboard') {
      navigate('/admin')
    } else {
      localStorage.clear()
      navigate('/signin')
    }
  }

  return (
    <AppBar position="fixed" sx={{ zIndex: (theme) => theme.zIndex.drawer + 1 }}>
      <Toolbar sx={{ justifyContent: 'space-between' }}>
        {onMenuClick && (
          <IconButton
            color="inherit"
            onClick={onMenuClick}
            aria-label="open navigation"
            sx={{ display: { md: 'none' }, mr: 1 }}
          >
            <MenuIcon />
          </IconButton>
        )}
        <Typography
          variant="h6"
          noWrap
          component="button"
          onClick={() => navigate('/home')}
          sx={{
            border: 0,
            p: 0,
            bgcolor: 'transparent',
            color: 'inherit',
            font: 'inherit',
            cursor: 'pointer',
          }}
        >
          Trust-Share
        </Typography>
        <Button
          color="inherit"
          startIcon={<AdminPanelSettingsOutlinedIcon />}
          onClick={() => navigate('/admin')}
          sx={{ ml: 'auto', mr: 1 }}
        >
          Admin
        </Button>
        <IconButton
          onClick={(event) => setAnchorEl(event.currentTarget)}
          color="inherit"
          aria-label="open user menu"
        >
          <AccountCircleIcon sx={{ height: 30, width: 30 }} />
        </IconButton>
        <Menu
          anchorEl={anchorEl}
          anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
          transformOrigin={{ vertical: 'top', horizontal: 'right' }}
          open={Boolean(anchorEl)}
          onClose={closeMenu}
        >
          {['Profile', 'Logout'].map((item) => (
            <MenuItem key={item} onClick={() => handleMenuItemClick(item)}>
              {item}
            </MenuItem>
          ))}
        </Menu>
      </Toolbar>
    </AppBar>
  )
}

TrustShareAppBar.propTypes = {
  onMenuClick: PropTypes.func,
}
