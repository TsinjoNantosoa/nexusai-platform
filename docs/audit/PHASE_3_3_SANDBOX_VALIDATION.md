# NEXUSAI — PHASE 3.3 REAL SANDBOX VALIDATION

Date: 2026-12-01
Branche: `feat/stripe-webhooks`
Baseline: `origin/main` / `333eef5`

## 1. Périmètre et sécurité

Cette validation prépare la première démonstration Sandbox propriétaire. Aucun
`stripe trigger`, paiement, remboursement, nouvelle Checkout Session ou appel de
fulfillment n’a été exécuté par Codex. Les secrets n’ont pas été affichés,
committés ou transmis au frontend.

La clé API locale et le secret du listener ont été injectés uniquement dans les
processus backend/worker. Le listener Stripe CLI utilise le mode Sandbox par
défaut et forwarde exclusivement vers l’endpoint local suivant:

`http://127.0.0.1:8100/api/v1/billing/webhooks/stripe`

## 2. État du runtime

| Composant | Résultat | Preuve |
| --- | --- | --- |
| Backend FastAPI | GO | `GET /health/live` = 200; `GET /health/ready` = 200 |
| PostgreSQL | GO | conteneur healthy; volume existant conservé |
| Migration | GO | `0004_stripe_webhook_inbox` |
| Frontend React | GO | `http://127.0.0.1:5173/` et `/pricing` = 200 |
| Mode frontend | GO | lancé en mode API, proxy vers `http://127.0.0.1:8100` |
| Worker continu | GO | conteneur `stripe-worker` actif après attente sur inbox vide |
| Stripe CLI | GO | listener actif sous WSL2; backend joignable depuis WSL2 |
| Compose standard | CONSERVÉ | le profil `stripe-demo` est utilisé; aucun mode live |

Boutique propriétaire: **http://127.0.0.1:5173/pricing**

Le catalogue API répond en 200 et contient 4 offres: `free`, `starter`,
`plus` et `premium`. Le mapping PostgreSQL contient toujours 3 mappings Stripe.

## 3. Correction appliquée pendant la validation

Le worker quittait son processus dès que l’inbox était vide, ce qui contredisait
la garantie de traitement continu demandée par la démonstration. Le comportement
a été corrigé: seul `--once` termine la boucle. Un test de régression vérifie
qu’un état `idle` entraîne un nouveau polling.

Validation locale de la correction:

- test worker: `1 passed`;
- Ruff backend: PASS;
- `git diff --check`: PASS;
- images Docker backend et worker reconstruites depuis le code courant.

## 4. État PostgreSQL avant paiement propriétaire

- Inbox webhook: `0` événement;
- mappings Stripe: `3`;
- commandes préexistantes: `2` (`1 expired`, `1 pending`);
- écritures wallet préexistantes: `3`, toutes de type `welcome`;
- aucune commande, écriture ledger ou fulfillment n’a été créé pendant cette
  préparation;
- aucune modification SQL manuelle n’a été effectuée.

Le contenu préexistant est conservé. Ces compteurs ne constituent pas une
preuve de paiement Sandbox.

## 5. Actions minimales du propriétaire

1. Utiliser un compte utilisateur de test dédié, sans données réelles.
2. Ouvrir `http://127.0.0.1:5173/register` ou `/login`.
3. Vérifier le solde initial et ouvrir ensuite `/pricing`.
4. Choisir uniquement Starter, puis utiliser une carte Stripe de test officielle.
5. Revenir dans NexusAI et attendre le traitement du webhook.
6. Ne pas relancer le bouton d’achat en cas de délai; relever d’abord l’état
   affiché et prévenir si l’état passe en review ou failed.

Résultat attendu après un paiement accepté:

- Checkout Session Sandbox payée et `livemode=false`;
- PaymentIntent `succeeded`, montant Starter et devise conformes;
- webhook signé accepté et persistant dans l’inbox;
- worker en état `fulfilled`;
- une seule écriture ledger `purchase` pour exactement `100` gemmes;
- solde React actualisé sans double crédit.

## 6. Rejeu contrôlé après paiement

Le rejeu ne doit être préparé qu’après identification d’un événement déjà
`fulfilled`. Il doit réutiliser son UUID interne, sans créer de nouvelle Session
ou de nouveau paiement:

```powershell
docker compose --project-name nexusai-phase3-stripe exec backend python -m app.billing.worker --replay <event-uuid> --once
```

Résultat attendu: traitement idempotent, aucune nouvelle écriture ledger et
aucun gemme supplémentaire. Cette commande n’a pas été exécutée pendant la
préparation car l’inbox est vide.

## 7. Décisions

- Runtime: **GO**
- Webhook listener: **GO**
- Worker continu: **GO**
- Paiement Sandbox propriétaire: **GO pour exécution manuelle**; résultat réel
  encore non validé tant que le propriétaire n’a pas effectué le paiement.
- Phase 3.4: **NO-GO** jusqu’à validation complète du paiement, du webhook, du
  fulfillment, du ledger et du rejeu idempotent.

## 8. Git et limites

La branche reste `feat/stripe-webhooks`, sans push ni merge. La correction du
worker, son test et ce rapport sont inclus dans le commit local de validation.
Aucun secret, fichier `.env`, volume Docker ou donnée PostgreSQL n’est inclus
dans le rapport.

## 9. Addendum d’acceptation propriétaire

Le paiement Starter effectué par le propriétaire le 1er décembre 2026 a été
recoupé avec Stripe Sandbox en lecture seule et avec PostgreSQL:

- Checkout Session: `paid`, `livemode=false`, montant `299` EUR, une ligne;
- PaymentIntent: `succeeded`, `livemode=false`, montant reçu `299` EUR;
- compte Stripe, Checkout Session, PaymentIntent et commande cohérents;
- événement `checkout.session.completed` présent dans l’inbox, `completed`, sans
  code d’erreur ni événement `failed`/`review` pour cet achat;
- commande `paid/fulfilled`;
- wallet concerné: solde `120`, une entrée `welcome` de `20` et une entrée
  `purchase` de `100`.

Le rejeu de l’événement `completed` a été tenté avec le mécanisme supporté
`--replay <event-uuid> --once`. La protection a répondu
`webhook_replay_invalid` car seuls les événements `failed` ou `review` peuvent
être requeueés. Aucun état n’a été modifié par ce refus. Avant et après cette
tentative, le wallet était `120|1 achat|1 bienvenue|120`. Après redémarrage
propre du worker, les mêmes compteurs et l’état `completed` ont persisté.

La preuve complémentaire d’idempotence est fournie par le test backend de
double livraison, qui passe dans la suite isolée. Un rejeu réel d’un événement
`completed` reste volontairement non exécuté, conformément à la protection
applicative.
