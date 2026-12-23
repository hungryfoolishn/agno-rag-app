import React from 'react'
import { HashRouter } from 'react-router-dom'
import Providers from './app/providers.jsx'
import Router from './app/router.jsx'

export default function App() {
  return (
    <Providers>
      <HashRouter>
        <Router />
      </HashRouter>
    </Providers>
  )
}
