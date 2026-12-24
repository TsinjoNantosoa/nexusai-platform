# NexusAI - Phase 5 Final Acceptance

Date de validation locale : 8 decembre 2026.

## 1. Perimetre et gouvernance

- Branche : `feat/devsecops-infrastructure`.
- Baseline : `origin/main` et `main` a `ef8f375` au debut de la phase.
- Commits de la validation locale initiale : `bf50d94`, `08b9a04`,
  `e8c7073`, `a095232`, `38bf00f`, `de1063a`.
- Aucun `git push`, merge, Pull Request, deploiement, provisionnement Azure,
  `terraform plan/apply`, appel Stripe/OpenAI ou paiement n'a ete execute par
  Codex. Le proprietaire a depuis publie la branche et ouvert la PR #7.
- Le fichier `.env` proprietaire est reste ignore, non stage et non affiche.
- La specification `frontend/docs/CAHIER_DES_CHARGES.md` n'a pas ete modifiee.

Cette acceptance distingue les preuves locales des validations distantes ou
proprietaires. Une configuration correcte n'est pas une preuve de production.

## 2. Decision executive

| Decision | Verdict | Justification |
|---|---|---|
| Implementation locale Phase 5 | GO | Fonctionnalites, outils, tests et scans locaux passent. |
| Commit local | GO | Commits logiques crees apres validation ; diff propre. |
| Push proprietaire | CONDITIONAL GO | Autorise apres revue du diff et verification GitHub manuelle. |
| Merge dans `main` | NO-GO | CI, CodeQL, Dependabot, settings et revue distante restent a confirmer. |
| Staging cloud | NO-GO | Aucun plan/apply, secret manager, TLS ou environnement Azure valide. |
| Production | NO-GO | Aucun runbook execute contre un hote ou un cloud reel. |
| Stripe/OpenAI externe | NO-GO par conception | Les integrations restent desactivees et aucun appel externe n'a ete emis. |

## 3. Fonctionnalites livrees

### CI/CD et supply chain

- `.github/workflows/ci.yml` : backend PostgreSQL disposable, migrations,
  Pytest JUnit, Ruff, pip-audit, builds Docker, verification non-root/sans pip,
  Bun audit, lint, typecheck, tests, build et validation Compose.
- `.github/workflows/security.yml` : CodeQL Python/TypeScript, dependency review,
  Gitleaks, motifs de secrets suivis et Trivy config.
- `.github/workflows/publish-images.yml` : publication manuelle GHCR sur ref
  immuable, environnement `ghcr-publication`, permissions packages/OIDC et
  attestations de provenance.
- `.github/dependabot.yml` et `.github/codeql/config.yml` sont fournis.
- Les actions GitHub et les images de controle utilisent des references pinnees
  lorsque le workflow l'exige.

### Runtime et conteneurs

- `backend/Dockerfile` et `backend/Dockerfile.test` utilisent une base Python
  digestee, mettent a niveau les paquets OS au build, installent pip 26.2,
  retirent pip au runtime et executent sous l'utilisateur `app`.
- `frontend/Dockerfile` construit avec Bun verrouille, utilise Nginx
  unprivileged digestee, met a niveau Alpine et s'execute sous UID 101.
- `infra/frontend/nginx.conf` fournit headers de securite, CSP, limite de corps,
  proxy `/api/`, health endpoint et fallback SPA.
- `compose.staging.yaml` separe les reseaux app/db, n'expose pas PostgreSQL,
  rend la migration explicite et conserve les profils `ai-recovery` et
  `stripe-worker` sans activation par defaut.
- Les services applicatifs de staging ont filesystem read-only, capabilities
  supprimees, `no-new-privileges`, limites de logs et healthchecks.

### Observabilite

- `backend/app/observability.py` expose des compteurs et histogrammes
  Prometheus a cardinalite bornee, sans identifiants de requete dans les labels.
- Les cycles IA, recovery et webhooks Stripe enregistrent leurs issues sans
  exposer de contenu sensible.
- `infra/observability/prometheus/prometheus.yml` et `rules.yml` couvrent
  disponibilite, erreurs 5xx, latence, echec IA et retard webhook.
- Le endpoint `/metrics` reste interne dans le Compose de staging ; aucune
  exposition publique n'est declaree.

### IaC, exploitation et reprise

- Terraform Azure staging dans `infra/terraform/azure/staging` : provider et
  lockfile, variables sans secret, PostgreSQL managé, reseaux, registry et
  outputs, sans backend distant ni execution cloud.
- Ansible dans `infra/ansible` : roles common/docker/app runtime/reverse proxy,
  inventaire exemple, `no_log`, permissions 0600 et garde-fous contre localhost,
  placeholders et acces SSH/UFW non confirmes.
- Kubernetes et Helm dans `infra/kubernetes` et `infra/helm` : namespaces,
  probes, ressources, network policies, images digestees et references a un
  Secret externe ; aucun Secret en clair n'est genere.
- `tools/backup_postgres.ps1`, `verify_backup.ps1`,
  `restore_postgres_isolated.ps1` et `rollback_release.ps1` refusent les cibles
  ambigues, demandent une approbation explicite et interdisent les downgrades
  de schema ou la suppression implicite de donnees.
- Les SBOM SPDX des images candidates ont ete produits hors depot avec Syft ;
  ils ne contiennent aucun secret et ne sont pas publies par cette phase.

## 4. Preuves de validation locale

| Controle | Resultat reel |
|---|---|
| Backend Pytest | PASS : 143 tests, 121.49 s, PostgreSQL disposable sur `127.0.0.1:56433` |
| Frontend tests | PASS : 42 tests dans 6 fichiers |
| Frontend lint | PASS avec 10 warnings preexistants `react-refresh/only-export-components`, aucune erreur |
| Frontend typecheck | PASS |
| Frontend build | PASS |
| Ruff | PASS |
| Migrations | PASS : `alembic upgrade head`, puis `alembic check` sans drift |
| Bun audit | PASS : aucune vulnerabilite connue |
| pip-audit | PASS : aucune vulnerabilite connue ; le paquet local `nexusai-backend` est non auditable sur PyPI |
| Compose standard | PASS : `docker compose config -q` |
| Compose staging | PASS avec variables synthetiques uniquement |
| Docker backend | PASS : image candidate non-root et pip absent au runtime |
| Docker frontend | PASS : image candidate UID 101, filesystem read-only et `/health/live` HTTP 200 |
| Terraform | PASS : `fmt -check`, `init -backend=false`, `validate` dans Terraform 1.10.5 |
| Ansible | PASS : syntax-check et ansible-lint 25.1.3 dans conteneur disposable ; aucun hote reel touche |
| Kustomize | PASS : rendu `infra/kubernetes/base` |
| Helm | PASS : `helm lint` et `helm template` ; seule la recommandation d'icon reste informative |
| PowerShell | PASS : parse de tous les scripts sous `tools/` |
| GitHub workflows | PASS : actionlint 1.7.7 sur les trois workflows |
| Gitleaks | PASS : aucun leak sur les fichiers suivis et nouveaux fichiers non ignores ; valeurs redigees |
| Trivy images | PASS : 0 finding HIGH/CRITICAL sur backend et frontend apres mises a niveau OS |
| Trivy IaC | PASS : 0 finding HIGH/CRITICAL sur Docker, Kubernetes, Helm et Terraform |
| Git diff check | PASS : `git diff --cached --check` avant chaque commit |

Le PostgreSQL disposable de test a ete arrete proprement apres validation. Son
volume n'a pas ete supprime. Aucun PostgreSQL de developpement ou owner n'a ete
redemarre, migre ou modifie.

## 5. Corrections realisees pendant l'acceptance

1. Le scan Trivy a trouve un finding HIGH sur le StatefulSet PostgreSQL
   Kubernetes : absence de `readOnlyRootFilesystem`. Le manifeste a ete durci
   avec filesystem read-only et volumes `emptyDir` explicites pour `/tmp` et
   `/var/run/postgresql`, puis le scan a ete relance avec 0 finding.
2. Le fallback Docker de `tools/verify_backup.ps1` permet de verifier le
   catalogue `pg_restore` quand le binaire natif est indisponible, sans ouvrir
   de connexion ni modifier une base.
3. Le workflow Trivy config n'envoie plus les options CLI vulnerabilite qui ne
   sont pas applicables a la sous-commande config ; les secrets restent couverts
   par Gitleaks et les motifs suivis.
4. Les permissions `security-events: write` sont limitees au job CodeQL ; les
   autres jobs restent en lecture seule.
5. Les images PostgreSQL CI et Gitleaks sont referencees par digest immuable.
6. Dependency Review reste en lecture seule ; le commentaire automatique PR est
   desactive pour ne pas exiger `pull-requests: write` sur des PR non fiables.

## Remote CI incident 001

- Run distant : `48027267825`, commit `81684c4`, evenement `push`.
- CodeQL Python et JavaScript/TypeScript : PASS ; Dependency Review : SKIPPED,
  attendu sur `push`.
- Gitleaks a echoue parce que le workflow ne passait pas
  `infra/security/gitleaks.toml`. La reproduction historique a retrouve deux
  faux positifs synthetiques, sans credential reel.
- Trivy a echoue pendant l'installation de `v0.65.0` via `setup-trivy`, avant
  tout scan de configuration. La cause exacte de l'erreur interne n'est pas
  exposee par le log distant ; elle n'est pas inventee.
- La reproduction avec l'image Trivy digestee a revele puis corrige le contexte
  de securite PostgreSQL (`AVD-KSV-0118`) et termine a 0 finding HIGH/CRITICAL.
- Les corrections locales sont documentees dans
  `docs/training/devsecops/REMOTE_CI_INCIDENT_001.md` ; le nouveau run GitHub
  proprietaire est decrit ci-dessous.

## Suivi distant de la PR #7

- Le push proprietaire du commit `3750cf3` a declenche Security
  `48047435929` et CI `48047436226` : PASS. Le run CI de la PR
  `48048641005` a aussi reussi. Le run Security PR `48048640978` a reussi
  CodeQL Python et JavaScript/TypeScript, Gitleaks et Trivy, mais Dependency
  Review a echoue.
- Le job Dependency Review `147416299526` demande de verifier l'activation de
  Dependency Graph dans les parametres du depot. Cette action est reservee au
  proprietaire ; aucun resultat de vulnerability review n'est disponible pour
  cette PR tant que le job echoue.
- L'action `v4.9.0` emet un warning Node.js 20. Le SHA complet de la release
  officielle `v5.0.0`, `a1d282b36b6f3519aa1f3fc636f609c47dddb294`,
  declare `node24` et remplace l'ancienne reference. Le seuil `high`, le
  blocage des echecs et la permission `contents: read` sont inchanges.
- L'execution distante de `v5.0.0` et le resultat Dependency Review apres
  activation de Dependency Graph restent a prouver ; merge toujours NO-GO.

## 6. Risques et limitations residuels

- Les workflows CI et Security ont ete executes par GitHub ; Dependency Review
  echoue sur la PR #7 faute de Dependency Graph. La version `v5.0.0`,
  Dependabot, les protections d'environnement, GHCR et les attestations
  restent a verifier apres les actions proprietaire requises.
- Aucun certificat TLS, DNS, reverse proxy public, Azure identity, registry
  distant, backup chiffre ou restore d'un environnement reel n'a ete valide.
- Terraform n'a pas de backend distant et n'a subi ni `plan` ni `apply`.
- Ansible n'a pas ete execute contre un hote reel ; Kubernetes/Helm n'ont pas
  ete appliques a un cluster.
- Le `apt-get upgrade` et le `apk upgrade` reduisent les CVE de l'image au build,
  mais introduisent une dependance au contenu courant des depots OS. Une future
  chaine de build devra utiliser des snapshots reproductibles ou un processus
  de rebuild automatise.
- Le lint frontend conserve 10 warnings preexistants ; ils ne bloquent pas la
  Phase 5 mais doivent etre traites dans une phase frontend dediee.
- Le budget IA applicatif et les protections Stripe sont conserves, mais aucune
  generation reelle, aucun paiement et aucun worker financier n'ont ete executes.

## 7. Conditions proprietaire avant publication

1. Examiner `git diff origin/main...feat/devsecops-infrastructure` et les
   nouveaux commits locaux sans modifier la baseline.
2. Verifier et activer Dependency Graph si necessaire dans les parametres
   GitHub du depot ; verifier aussi la protection de `main`, les checks
   obligatoires, secret scanning/push protection, Dependabot alerts/security
   updates et les limites du plan CodeQL/dependency review.
3. Creer l'environnement protege `ghcr-publication` avec approbation manuelle ;
   ne fournir aucun secret dans les fichiers du depot.
4. Pousser manuellement la branche deja publiee, attendre les workflows
   CI/Security verts et confirmer que Dependency Review passe sur la PR #7
   apres activation de Dependency Graph. Examiner les artefacts, SBOM et
   attestations avant toute publication d'image.
5. Ne lancer Terraform, Ansible, une migration staging, un worker Stripe/IA ou
   une publication qu'apres une approbation distincte et un plan de rollback.

Commande de publication proposee, a executer uniquement par le proprietaire
apres cette revue :

```powershell
git switch feat/devsecops-infrastructure
git status --short
git push --set-upstream origin feat/devsecops-infrastructure
```

Titre de Pull Request recommande :
`Phase 5 - professional DevSecOps and cloud engineering foundation`

Description recommandee :

```text
Adds the Phase 5 DevSecOps foundation without deploying or provisioning anything.

- Adds pinned CI, CodeQL, dependency review, Gitleaks, Trivy and Dependabot controls.
- Hardens backend/frontend images and adds an isolated staging Compose profile.
- Adds Prometheus metrics, Terraform/Ansible/Kubernetes/Helm labs and fail-closed recovery tools.
- Includes local validation evidence: backend 143 tests, frontend 42 tests, image/IaC scans and diff checks.

No Stripe/OpenAI calls, payments, cloud changes, push or merge were performed by Codex.
```

## 8. Final acceptance

`GLOBAL_LOCAL_GO`: GO.

`OWNER_PUSH`: CONDITIONAL GO, uniquement apres revue manuelle du correctif et
des reglages GitHub ; le nouveau check distant reste a confirmer.

`MERGE`: NO-GO tant que Dependency Review ne passe pas sur la PR #7.
`CLOUD_STAGING`, `PRODUCTION`, `STRIPE_EXTERNAL` et `OPENAI_EXTERNAL`: NO-GO ;
aucune operation cloud ou provider correspondante n'a ete autorisee.

Le rapport a ete complete apres les commits de validation initiale ; le journal
`git log --oneline` fait foi pour les hashes exacts. Aucun push ni merge n'est
effectue automatiquement par Codex.
