import SwaggerUI from 'swagger-ui-react'
import 'swagger-ui-react/swagger-ui.css'

// The Pi serves its OpenAPI description at /openapi.json (same origin through the proxy). Loaded lazily from
// ApiDocsPage, so users who never open this tab do not download Swagger UI.
export default function ApiDocs() {
  return <SwaggerUI url="/openapi.json" docExpansion="list" deepLinking={false} />
}
