# NexusAI observability lab
The Prometheus configuration in `../prometheus/` is an internal-only lab
baseline. It scrapes the backend `/metrics` endpoint over the application
network and contains no credentials. Grafana is intentionally not added to the
default Compose stack: an operator may attach a separately authenticated
Grafana instance to Prometheus without making dashboards or metrics public.
Metrics deliberately use route templates and bounded status labels. They must
never include user identifiers, conversation text, email addresses, Stripe IDs,
provider request IDs or API keys.
The worker health signal remains the Docker healthcheck and its heartbeat file;
the current worker has no HTTP listener. A future exporter may expose only
bounded worker state after an explicit design review.
