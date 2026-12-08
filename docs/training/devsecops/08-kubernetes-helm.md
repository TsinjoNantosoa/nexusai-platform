# Kubernetes et Helm
**Rôle/problème.** Décrire rollout, probes, réseau et ressources lorsque Compose
ne suffit plus. NexusAI garde Compose supporté et fournit un lab séparé.
**Fichiers/preuves.** `infra/kubernetes/base/` et `infra/helm/nexusai/` :
Deployments, Services, Ingress SSE, NetworkPolicies, probes, limites et
références de Secret externe.
**Exercice.** Utiliser `helm template`, puis `kubectl apply --dry-run=client`
sur un cluster jetable. Tester `kubectl rollout undo` sans données financières.

**Sécurité/choix.** Les manifests ne créent aucun secret et le StatefulSet
PostgreSQL est éducatif. Un cluster payant n’est pas requis. Documentation :
https://kubernetes.io/docs/ et https://helm.sh/docs/.
