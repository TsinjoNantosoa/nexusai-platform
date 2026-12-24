# Laboratoire Kubernetes et Helm
Kubernetes est optionnel. Compose reste l’architecture de déploiement supportée
pour le premier staging. Le laboratoire sous `infra/kubernetes/base/` et
`infra/helm/nexusai/` permet de rendre et inspecter des manifests sans cluster
payant.
Les manifests incluent deployments frontend/backend, services ClusterIP,
probes, limites de ressources, pod security, NetworkPolicies, Ingress SSE
compatible et un StatefulSet PostgreSQL explicitement éducatif. Les secrets sont
référencés par `nexusai-runtime` et ne sont pas créés dans Git.
Avant un test local, vérifier les ressources disponibles et utiliser un cluster
jetable séparé. Ne pas appliquer ces manifests à un cluster owner ou public.
`helm template` et `kubectl apply --dry-run=client` sont des validations de
syntaxe, pas une preuve de disponibilité ni de sécurité réseau réelle.
