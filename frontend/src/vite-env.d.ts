/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Where the server is, for example https://scores.example.com. Empty means the page's own origin. */
  readonly VITE_SERVER_URL?: string
}
