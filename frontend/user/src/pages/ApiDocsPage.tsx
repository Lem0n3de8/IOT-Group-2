import { lazy, Suspense } from 'react'

const ApiDocs = lazy(() => import('../components/ApiDocs'))

export function ApiDocsPage() {
  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>API for developers</h1>
          <p className="subtitle">
            REST API 1 (input data) and REST API 2 (ranking). Routes marked with a lock need a token
            from <code>/api/v1/auth/login</code>.
          </p>
        </div>
      </header>
      <div className="card api-docs">
        <Suspense fallback={<p className="placeholder">Loading the API documentation…</p>}>
          <ApiDocs />
        </Suspense>
      </div>
    </div>
  )
}
