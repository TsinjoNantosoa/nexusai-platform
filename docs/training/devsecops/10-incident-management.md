# Gestion d’incident
**Rôle/problème.** Réduire l’impact sans détruire les preuves. NexusAI classe
P0 financier/secrets, P1 disponibilité/webhook, P2 dégradation et P3 amélioration.
**Exercice.** Simuler un backend indisponible avec des ressources jetables,
capturer commit/digest/métriques sans secret, décider rollback ou forward fix,
puis rédiger une chronologie.
**Sécurité.** Ne jamais corriger un ledger par SQL direct ni rejouer un paiement
à l’aveugle. Fichier : `docs/devsecops/INCIDENT_RESPONSE.md`.

**Interview/dépannage.** Distinguer symptôme, impact financier, cause et action
préventive ; préserver la confidentialité pendant la collecte. Documentation :
https://sre.google/books/.
