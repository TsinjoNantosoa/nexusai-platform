# Incident CI distant 001 - Gitleaks et Trivy

## Contexte

Le commit `81684c4` a ete pousse sur `feat/devsecops-infrastructure`.
Le run GitHub `48027267825` de `NexusAI Security` a echoue le 8 decembre 2026.
Les jobs CodeQL Python et JavaScript/TypeScript ont reussi. Le job Dependency
Review a ete ignore, ce qui est attendu sur un evenement `push`.

Jobs concernes :

- `Repository secret scan`, job `147342972903`.
- `Infrastructure configuration scan`, job `147342972124`.

Les identifiants de run et de job sont des preuves operationnelles non
financieres ; aucune valeur de secret n'est reproduite ici.

## Gitleaks : cause exacte

Le workflow distant executait :

```text
docker run --rm --volume "...:/repo:ro" zricethezav/gitleaks@sha256:b5918eb91b8d2473cec722f066abb4352e4ffdc4ec9f4283ec143aba9ec9ebc4 detect --source=/repo --no-banner --redact --exit-code 1
```

La configuration du projet se trouve dans
`/repo/infra/security/gitleaks.toml`, mais l'argument `--config` manquait.
Gitleaks a donc utilise sa configuration par defaut et a scanne 98 commits.
Le code de sortie 1 correspondait a deux detections `generic-api-key` :

| Fichier | Ligne | Commit | Interpretation |
|---|---:|---|---|
| `backend/tests/test_ai_conversations.py` | 362 | `1a6e7be` | Nom de header de test `Idempotency-Key`, non credential |
| `compose.e2e.yaml` | 8 | `33941a9` | Placeholder Stripe E2E synthetique |

La reproduction locale de la commande distante a donne les memes 98 commits et
les memes deux resultats. La reproduction avec
`--config=/repo/infra/security/gitleaks.toml` a donne 98 commits et zero fuite.
Il ne s'agit pas d'un credential expose et aucune rotation n'est requise.
L'historique n'a pas ete reecrit et Gitleaks n'a pas ete desactive.

## Trivy : cause exacte

Le workflow appelait `aquasecurity/trivy-action@b6643a29...`. Ce wrapper a
telecharge `aquasecurity/setup-trivy@e6c2c5e3...`, puis a tente d'installer
Trivy `v0.65.0` avec son script `contrib/install.sh`.

Preuves distantes :

- `version: v0.65.0`.
- Le tag a ete trouve.
- L'etape `Install Trivy` s'est terminee par `Process completed with exit code 1`.
- Le binaire n'a jamais ete ajoute au PATH et la commande `trivy config` n'a
  jamais ete executee.

Le log distant ne fournit pas l'erreur interne du script d'installation. La
cause certaine est donc un echec de bootstrap du wrapper, pas une
misconfiguration Terraform/Kubernetes/Compose prouvee par ce run. Il serait
incorrect d'inventer une cause reseau plus precise.

La reproduction locale avec l'image officielle
`aquasec/trivy@sha256:a22415a38938a56c379387a8163fcb0ce38b10ace73e593475d3658d578b2436`
a permis d'executer le scan. Trivy 0.65 a alors revele un finding HIGH reel
`AVD-KSV-0118` sur le StatefulSet PostgreSQL : contexte de securite du pod
insuffisant. Le manifeste impose maintenant UID/GID 70, `runAsNonRoot`,
`fsGroup` et `seccompProfile: RuntimeDefault`.

Apres correction, le scan equivalent checkout GitHub a donne 0 finding
HIGH/CRITICAL sur Dockerfiles, Helm, Kubernetes et Terraform.

## Corrections retenues

- Gitleaks conserve son image digestee et recoit explicitement
  `--config=/repo/infra/security/gitleaks.toml` et `--platform github`.
- Le wrapper Trivy est remplace par une execution Docker de l'image Trivy
  digestee. Le seuil `HIGH,CRITICAL` et `--exit-code 1` sont conserves.
- Le scan Trivy utilise les checks embarques avec `--skip-check-update` et
  `--helm-kube-version 1.28.0` pour eviter une dependance de bootstrap/policy
  non reproductible et rendre le rendu Helm coherent.
- Le StatefulSet PostgreSQL est durci ; aucun secret, volume ou runtime
  existant n'a ete modifie.

## Reproduction locale

```powershell
docker run --rm --volume "${PWD}:/repo:ro" `
  zricethezav/gitleaks@sha256:b5918eb91b8d2473cec722f066abb4352e4ffdc4ec9f4283ec143aba9ec9ebc4 `
  detect --source=/repo --config=/repo/infra/security/gitleaks.toml --platform github --no-banner --redact --exit-code 1

docker run --rm --volume "${PWD}:/repo:ro" `
  aquasec/trivy@sha256:a22415a38938a56c379387a8163fcb0ce38b10ace73e593475d3658d578b2436 `
  config --skip-check-update --helm-kube-version 1.28.0 --severity HIGH,CRITICAL --exit-code 1 --format table /repo
```

Le premier code 0 signifie aucune fuite ; le code 1 signifie une detection
Gitleaks. Pour Trivy, le code 0 confirme l'absence de finding au-dessus du
seuil ; le code 1 bloque la pipeline. Un code d'installation non nul doit etre
diagnostique avant de modifier un seuil ou une allowlist.

## Pourquoi local et GitHub divergent

- Le worktree Windows est un linked worktree ; le mode Git de Gitleaks monte
  localement ne peut pas resoudre son chemin `.git` externe. Une copie Git
  isolee a ete utilisee pour la reproduction historique.
- La validation locale precedente donnait le chemin `--config` a Gitleaks,
  alors que le workflow publie ne le donnait pas.
- La validation locale utilisait l'image Trivy 0.60 ; GitHub lancait le
  wrapper qui installait 0.65 pendant le job.
- Les images, les caches, les permissions, les versions de runner et les
  bundles de checks ne sont pas implicitement identiques entre postes et
  runners GitHub.

## Concepts GH-200 / GH-500

- Pinning par SHA ou digest, permissions minimales et verification des actions
  transitives reduisent le risque de supply-chain.
- Un secret scan doit distinguer detection, faux positif documente et credential
  reel ; une allowlist doit viser une ligne synthetique, jamais tout le depot.
- Un job de securite doit echouer sur un finding reel et sur une erreur d'outil,
  sans transformer une erreur de bootstrap en succes silencieux.
- Les PR non fiables restent sur `pull_request`, sans secrets ni publication ;
  GHCR reste un workflow manuel protege par environnement.

## Etat de l'incident

Les corrections ont d'abord ete validees localement. Le run distant original
reste en echec dans l'historique ; le resultat du nouveau run figure ci-dessous.
Codex ne declenche pas de workflow, ne pousse pas et ne publie aucune image.

## Suivi distant et blocage Dependency Review de la PR #7

Apres publication proprietaire du commit `3750cf3`, le run Security sur `push`
`48047435929` a reussi, ainsi que CI `48047436226`. La PR #7 a declenche
CI `48048641005` (PASS) et Security `48048640978` : CodeQL
Python et JavaScript/TypeScript, Gitleaks et Trivy ont reussi. Seul le job
Dependency Review (`147416299526`) a echoue. Son message declare que le review
n'est pas pris en charge et demande de verifier l'activation de Dependency
Graph ; il ne s'agit pas d'un finding de vulnerabilite. La verification et
l'activation eventuelle dans les parametres GitHub incombent au proprietaire,
puis le check PR doit etre relance et reussi avant le merge.

Le meme job signale que l'ancienne action `v4.9.0`
(`2031cfc080254a8a887f58cffee85186f0e49e48`) cible Node.js 20, force
sur Node.js 24 par le runner. La [release officielle v5.0.0](https://github.com/actions/dependency-review-action/releases/tag/v5.0.0)
annonce Node.js 24 et un runner Actions >= `v2.327.1` ; le tag pointe vers
`a1d282b36b6f3519aa1f3fc636f609c47dddb294` et son `action.yml` declare
`using: node24`. Le runner du job distant est `2.338.2`, donc au-dessus du
minimum annonce. Le workflow utilise desormais ce SHA complet immuable. Le job
reste sur `pull_request`, avec `contents: read` uniquement,
`fail-on-severity: high`, sans `continue-on-error` ni commentaire PR privilegie.
La mise a jour de l'action ne remplace pas l'activation de Dependency Graph.

Preuve distante : [run PR #7](https://github.com/TsinjoNantosoa/nexusai-platform/actions/runs/48048640978).
La validation locale du workflow ne prouve pas encore l'execution distante de
la version v5 ; ce resultat depend du prochain push proprietaire et du nouveau
run PR apres activation de Dependency Graph.
