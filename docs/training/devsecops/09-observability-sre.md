# Observabilité et SRE
**Rôle/problème.** Détecter une dégradation avant l’utilisateur et relier alerte
à une action. `/metrics` expose des labels bornés ; Prometheus fournit alertes
API, AI et webhook ; le worker utilise un heartbeat Docker.
**Exercice.** Démarrer un runtime synthétique, vérifier `/metrics`, provoquer un
healthcheck défaillant dans un conteneur disposable et suivre le runbook.
**Sécurité/choix.** Pas d’email, texte, Stripe ID ou token dans les labels.
Prometheus local est préféré à un service payant tant qu’aucun besoin n’est
mesuré. Fichiers : `backend/app/observability.py`, `infra/observability/`.

**Questions.** Différence SLI/SLO/SLA ? Mesure, objectif interne, engagement
contractuel. Documentation : https://prometheus.io/docs/.
