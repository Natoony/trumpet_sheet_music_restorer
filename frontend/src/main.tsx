import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Toaster } from 'react-hot-toast'
import App from './App'
import './styles/globals.css'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
})

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
        <Toaster
          position="bottom-right"
          toastOptions={{
            duration: 4000,
            style: {
              background: '#1B2A24',
              color: '#F6F3EC',
              borderRadius: '12px',
              padding: '1rem 1.25rem',
              fontFamily: 'Karla, sans-serif',
              boxShadow: '0 12px 40px rgba(27, 42, 36, 0.12)',
            },
            success: {
              iconTheme: {
                primary: '#9A6418',
                secondary: '#F6F3EC',
              },
            },
            error: {
              iconTheme: {
                primary: '#8B2E2E',
                secondary: '#F6F3EC',
              },
            },
          }}
        />
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>
)