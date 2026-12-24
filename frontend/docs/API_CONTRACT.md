# Contrat frontend / FastAPI

Phase 4A contract addendum: the public character catalogue is
`{id,name,category,description,avatarRef}`;
conversation responses use `{id,characterId,messages,createdAt,updatedAt,memoryEnabled,summary,affinity,lastAffinityDay}`;
message responses use `{id,role,content,createdAt}`. Message mutations require
CSRF and a stable `Idempotency-Key`. SSE frames are `delta` `{delta}`, `done`
`{message}`, or `error` `{code,request_id?}`. The API client never retries a
paid request automatically and API mode never falls back to mock data. Advanced
memory, blocking, affinity reset, detailed moderation, and export/delete remain
`integration_pending` until separately approved.

Préfixe configurable `VITE_API_BASE_URL=/api/v1`. `VITE_DATA_MODE` accepte uniquement `mock` ou `api`; une valeur inconnue est une erreur de configuration. Mode `api` : aucun fallback vers les données fictives.

Implémentés dans HttpApiClient : POST auth/register, auth/login, auth/logout ; GET users/me, characters, wallet, wallet/transactions, billing/products, billing/subscription, billing/subscription/attempts/{id}, billing/orders, billing/orders/{id} ; POST billing/checkout, billing/portal, conversations, reports ; GET conversations, conversations/{id}, conversations/{id}/messages, admin/reports, admin/catalogue, admin/events ; PATCH admin/catalogue/{slug} ; DELETE conversations/{id} ; POST conversations/{id}/messages avec SSE.

Checkout Phase 3.2 : `{sku}` (`starter` ou `plus`) et `Idempotency-Key` stable ; réponse `{checkout_url, order_id}`. Aucun prix/gemmes envoyé comme autorité. Redirection HTTPS vers checkout.stripe.com uniquement. Premium reste indisponible en mode API. Portal : `{portal_url}`, HTTPS billing.stripe.com. Retour de paiement : observation bornée, 12 lectures maximum espacées de 2,5 s ; `paymentStatus` et `fulfillmentStatus` restent séparés et aucune attribution automatique ne vient de la page.

Les structures du cahier des charges sont initiales, pas un OpenAPI complet : les types de `types.ts` sont des propositions d’adaptateur à valider. Les listes sont actuellement attendues comme tableaux ; la pagination serveur et les formes JSON doivent être finalisées. Les commandes en attente globales, la mémoire, le blocage, le reset d’affinité, la modération détaillée, l’export/suppression et les modifications catalogue n’ont pas d’endpoints approuvés : erreur integration_pending, jamais faux succès.

SSE proposé, à approuver : `event: delta`, `data: {"delta":"texte"}` ; `event: done`, `data: {"message": {...Message}}` ; `event: error`, `data: {"code":"...","request_id":"..."}`. Parser fetch streaming avec frames partielles ; état final obligatoire. Aucun retry automatique payant.

Cookies credentials include ; aucune session/token en localStorage. `HttpApiClient.setCsrfToken` envoie `X-CSRF-Token` sur mutations ; acquisition, association session, rotation, expiration et logout restent à contracter avec FastAPI. Le serveur doit vérifier CSRF, propriétaire, rôles et limites. Erreurs structurées : code métier, request_id, HTTP 401/403/404/409/422/429/503. Aucune intégration réelle n’a été testée.
