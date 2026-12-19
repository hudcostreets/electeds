export interface Env {
  ASSETS: Fetcher
  DB: D1Database
  /** Deploys change the data, so they key the preview-card cache. */
  CF_VERSION_METADATA?: { id: string }
  /** This host serves the API at its root, and nothing else. */
  API_HOST: string
  REPO_URL: string
  SITE_NAME: string
}
