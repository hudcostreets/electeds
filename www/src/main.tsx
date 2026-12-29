import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { TooltipGroup } from 'tk-tooltip'
import { HotkeysProvider } from 'use-kbd'
import 'use-kbd/styles.css'
import 'tk-tooltip/style.css'
import App from './App'
import { HttpError } from './lib/api'
import { HoverProvider } from './lib/hover'
import './App.scss'

const client = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 5 * 60e3,
      // A 404 is an answer.
      retry: (n, e) => n < 2 && !(e instanceof HttpError && e.status < 500),
    },
  },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <HotkeysProvider config={{ storageKey: 'electeds' }}>
          <HoverProvider>
            <TooltipGroup>
              <App />
            </TooltipGroup>
          </HoverProvider>
        </HotkeysProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
