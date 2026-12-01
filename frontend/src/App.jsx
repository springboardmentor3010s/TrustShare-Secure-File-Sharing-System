import './App.css'
import Home from '../pages/Home/Home'
import Signin from '../pages/Signin/Signin'
import Signup from '../pages/Signup/Signup'
import { BrowserRouter, Routes, Route } from 'react-router-dom'
import {ToastContainer} from 'react-toastify'
import Verify from '../pages/Verification/Verify'
import Profile from '../pages/Profile/Profile'
import AdminDashboard from '../pages/Admin/AdminDashboard'
import NotFound from '../pages/NotFound'



function App() {
  
  return (
    <>
       <BrowserRouter>
    <ToastContainer/>
      <Routes>
        <Route path="/home" element={<Home/>}/>
        <Route path="/" element={<Home/>}/>
        <Route path="/signin" element={<Signin/>}/>
        <Route path="/signup" element={<Signup/>}/>
        <Route path="/verify" element={<Verify/>}/>
        <Route path="/profile" element={<Profile/>}/>
        <Route path="/admin" element={<AdminDashboard/>}/>
        <Route path="*" element={<NotFound/>}/>
      </Routes>
    </BrowserRouter>
    </>
  )
}

export default App
