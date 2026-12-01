
import { useState } from 'react';
import AccountCircleIcon from '@mui/icons-material/AccountCircle';
import 'bootstrap/dist/css/bootstrap.min.css';
import './appbar.css';

import IconButton from '@mui/material/IconButton';
import Menu from '@mui/material/Menu';
import MenuItem from '@mui/material/MenuItem';
import Typography from '@mui/material/Typography';

import { useNavigate } from 'react-router-dom';

const AppBar = () => {
  const settings = ['Profile', 'Logout'];
  const navigate = useNavigate();

  const [anchorElUser, setAnchorElUser] = useState(null);

  const handleOpenUserMenu = (event) => {
    setAnchorElUser(event.currentTarget);
  };

  const handleCloseUserMenu = () => {
    setAnchorElUser(null);
  };

  const handleSettingClick = (setting) => {
    handleCloseUserMenu();

    if (setting === 'Profile') {
      navigate('/home', { state: { page: 'Settings' } });
    } else if (setting === 'Logout') {
      localStorage.clear(); navigate('/signin');
    }
  };

  return (
    <div className="main">
      <div className="bg-custom container-fluid d-flex flex-row justify-content-between align-items-center p-3 text-white">

        {/* Brand */}
        <h5
          className="mb-0 text-nowrap"
          style={{ cursor: 'pointer' }}
          onClick={() => navigate('/home')}
        >
          Trust Share
        </h5>

        {/* Profile Dropdown */}
        <div>
          <IconButton
            onClick={handleOpenUserMenu}
            color="inherit"
          >
            <AccountCircleIcon sx={{ height: 30, width: 30 }} />
          </IconButton>

          <Menu
            anchorEl={anchorElUser}
            anchorOrigin={{
              vertical: 'bottom',
              horizontal: 'right',
            }}
            transformOrigin={{
              vertical: 'top',
              horizontal: 'right',
            }}
            open={Boolean(anchorElUser)}
            onClose={handleCloseUserMenu}
          >
            {settings.map((setting) => (
              <MenuItem
                key={setting}
                onClick={() => handleSettingClick(setting)}
              >
                <Typography textAlign="center">
                  {setting}
                </Typography>
              </MenuItem>
            ))}
          </Menu>
        </div>

      </div>
    </div>
  );
};

export default AppBar;
