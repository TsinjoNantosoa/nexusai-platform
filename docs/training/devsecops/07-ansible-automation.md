# Ansible automation
**Rôle/problème.** Configurer un hôte Linux idempotent sans verrouiller SSH.
Les rôles NexusAI séparent base, Docker, runtime et reverse proxy.
**Fichiers/preuves.** `infra/ansible/site.yml`, inventaire example, `no_log` pour
l’environnement et garde-fous `nexusai_allow_remote`/accès alternatif.
**Exercice.** Exécuter seulement `--syntax-check` sur l’inventaire fictif,
inspecter le diff d’un second run et vérifier qu’UFW/SSH restent désactivés par
défaut. Ne jamais cibler une machine réelle pendant ce laboratoire.

**Question.** Pourquoi Vault ? Pour chiffrer les variables au repos ; il ne
remplace pas une rotation ni un secret manager. Documentation :
https://docs.ansible.com/ansible/latest/.
