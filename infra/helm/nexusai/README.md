# NexusAI Helm laboratory
This chart is an optional learning and manifest-rendering laboratory. It does
not replace the supported Docker Compose staging architecture and it is not
enabled by default. `existingSecret` must refer to an owner-created secret;
the chart never creates credentials.
Use reviewed immutable image digests for a real lab release:
```powershell
helm template nexusai . --namespace nexusai-staging
helm upgrade --install nexusai . --namespace nexusai-staging --create-namespace `
  --set images.backend.digest=sha256:<reviewed-backend-digest> `
  --set images.frontend.digest=sha256:<reviewed-frontend-digest>
```

The commands are examples only. No cluster is provisioned or modified by Phase
5. PostgreSQL is intentionally not templated by default; use a managed service
or a separately reviewed StatefulSet for a real environment.
