# Architecture Ansible
Le playbook `infra/ansible/site.yml` cible uniquement un inventaire fictif
`staging.example.invalid` et refuse localhost, les placeholders et toute cible
non explicitement autorisée par `nexusai_allow_remote=true`.
## Rôles
- `common` : paquets de base, unattended-upgrades, répertoire applicatif et SSH
  conditionnel.
- `docker` : installation explicitement activée seulement par l’opérateur.
- `app_runtime` : Compose de staging, environnement owner-provided en mode
  `no_log`, permissions 0600 et rotation des logs.
- `reverse_proxy` : Nginx, proxy SSE-compatible et UFW uniquement après accord.

Le durcissement SSH exige une confirmation d’accès alternatif avant toute
modification. Les secrets doivent être fournis via Ansible Vault ou un secret
manager ; aucun inventory réel n’est commité.

## Validation

`ansible-playbook --syntax-check`, `ansible-lint` et un test idempotence Molecule
sont à exécuter dans un environnement disposant des outils. Aucun playbook n’a
été lancé contre une machine réelle dans Phase 5.
