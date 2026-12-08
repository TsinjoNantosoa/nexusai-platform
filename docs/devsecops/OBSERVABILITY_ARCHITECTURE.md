# Observabilité et SRE
## Mesures
Le backend expose `/metrics` avec des labels bornés : méthode, template de route
et code HTTP. Les compteurs couvrent les requêtes, durée, cycle AI, opérations
de récupération et issues de traitement webhook. Aucun identifiant utilisateur,
texte de conversation, email, montant ou identifiant Stripe n’est une étiquette.
`infra/observability/prometheus/` fournit un scrape interne et des alertes pour
backend indisponible, erreurs 5xx, latence p95, échecs AI et événements webhook
en retry/review. Le worker Stripe reste surveillé par son heartbeat et son
healthcheck Docker ; il n’expose pas de listener HTTP.

## SLI/SLO initiaux proposés

- Disponibilité API : SLI `/health/ready`, objectif 99 % sur une fenêtre mensuelle
  de staging, non mesuré dans cette phase.
- Erreurs HTTP : moins de 5 % sur cinq minutes, alerte après dix minutes.
- Latence : p95 inférieur à 1,5 s hors génération streaming, à calibrer.
- Fulfillment : aucun événement financier en état retry/review sans alerte.

Ces objectifs sont des seuils de départ et ne constituent pas une disponibilité
observée ou garantie.
