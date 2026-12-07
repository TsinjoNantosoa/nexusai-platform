# NexusAI — Advanced AI Platform Final Acceptance

Date: 2026-12-07
Branch: `feat/advanced-ai-platform`
Baseline: `origin/main` at `fb85b20`
Mode: isolated local acceptance only

## 1. Executive decision

This report is the consolidated acceptance evidence for the local Phase 4C–4G scope. It does not authorize Phase 5, GitHub publication, merge, deployment, real OpenAI usage, real Stripe usage, or public community release.

| Lot | Local decision | Evidence boundary |
| --- | --- | --- |
| A — Backend image security | `GO` for the isolated candidate; `NO-GO` for production | Runtime image is non-root, base is digest-pinned, `pip` is removed, and the actual final site-packages scan reports no known vulnerabilities. Registry provenance, Trivy-equivalent image scanning and deployment hardening remain owner gates. |
| B — Requirements and coverage | `CONDITIONAL GO` | The traceability matrix below separates automated, browser, real-provider and production evidence. P0 Stripe and real OpenAI acceptance remain unexecuted. |
| C — Migration 0008 | `GO` in disposable PostgreSQL | Fresh install, 0007 upgrade, synthetic data preservation, downgrade to 0007 and upgrade back to head all passed. The owner database was not contacted. |
| D — Browser acceptance | `GO` for isolated MockAI/API mode | The final candidate image passed the browser journey on loopback with Stripe disabled, synthetic accounts and an ephemeral database. It is not a real OpenAI or Stripe acceptance. |
| E — Regression and CI parity | `GO` for local parity; `CONDITIONAL GO` for publication | Backend, frontend, lint, typecheck, build, dependency, migration, Compose and secret checks passed locally. No remote CI run is claimed. |
| F — Release readiness | `CONDITIONAL GO` for local Phase 4C–4G; `NO-GO` for public production | Age self-declaration, external moderation, legal/privacy review, real-provider acceptance and live financial operations remain incomplete. |

### Final decisions

| Decision | Result |
| --- | --- |
| Phase 4C memory/context | `GO` isolated / `CONDITIONAL GO` product |
| Phase 4D affinity/narrative | `GO` isolated / `CONDITIONAL GO` product |
| Phase 4E community workflow | `GO` private workflow / `NO-GO` public release |
| Phase 4F safety/privacy | `GO` technical local scope / `NO-GO` legal or GDPR certification |
| Phase 4G final acceptance | `CONDITIONAL GO` local only |
| Backend image security | `GO` isolated candidate / `NO-GO` production publication |
| Owner push | `CONDITIONAL GO` after owner review |
| Merge into `main` | `NO-GO` until owner validates external gates |
| Local Phase 5 development | `NO-GO` before owner acceptance and explicit authorization |
| Public production | `NO-GO` |

## 2. Scope and safety boundary

- No real OpenAI request was made.
- No Stripe API or payment operation was made.
- Stripe remained disabled in all automated/browser acceptance environments.
- No owner PostgreSQL database, owner Docker volume, Stripe credential, OpenAI credential or production service was used.
- The browser runtime used an ephemeral PostgreSQL container, synthetic accounts, loopback ports and explicit `VITE_DATA_MODE=api`.
- The frontend API mode did not silently fall back to `frontend/src/services/mock.ts`; browser traffic was observed against the isolated FastAPI API.
- The authoritative `frontend/docs/CAHIER_DES_CHARGES.md` was read and not modified.

## 3. Backend image security investigation

### 3.1 Baseline finding

The baseline final image contained `pip 25.0.1`. `pip-audit` reported 12 output rows representing six unique pip advisories. The application package was skipped because it is local and not published to PyPI. The advisories were build-tool vulnerabilities present in the single-stage image, so the original Dockerfiles did expose the build tool in the runtime image.

| Advisory | Affected package/version observed | Severity | Fixed version | Applicability |
| --- | --- | --- | --- | --- |
| `PYSEC-2026-1795` / `CVE-2025-8869` / `GHSA-4xh5-x5gv-qwph` | `pip 25.0.1` | Moderate | `25.3` | Malformed fallback archive extraction and symlink handling; requires package installation input. |
| `PYSEC-2026-1796` / `CVE-2026-1703` / `GHSA-6vgw-5pg2-w6jp` | `pip 25.0.1` | Low | `26.0` | Wheel path traversal handling. |
| `PYSEC-2026-2875` / `CVE-2026-3219` / `GHSA-58qw-9mgm-455v` | `pip 25.0.1` | Moderate | `26.1` | Differential interpretation of concatenated archive formats. |
| `PYSEC-2026-2876` / `CVE-2026-6357` / `GHSA-jp4c-xjxw-mgf9` | `pip 25.0.1` | Moderate | `26.1` | Untrusted control/self-update import handling. |
| `PYSEC-2026-196` / `CVE-2026-8643` / `GHSA-wf93-45jw-7689` | `pip 25.0.1` | Moderate | `26.1.2` | `console_scripts`/`gui_scripts` path traversal. |
| `PYSEC-2026-3721` / `CVE-2026-13346` / `GHSA-qwm4-qh6w-59xr` | `pip 25.0.1` | Moderate | `26.2` | Doubly encoded package URLs can install to arbitrary locations under malicious-index conditions. |

The advisories describe installation-time attack preconditions, not an application runtime request path. The final correction avoids a dependency-wide major upgrade: `pip` is used only during image construction and is removed before the runtime layer is finalized. The CI runner still upgrades its own pip before installing and auditing dependencies.

### 3.2 Correction and final evidence

- `backend/Dockerfile` and `backend/Dockerfile.test` now use the resolved digest `sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b` for `python:3.12-slim`.
- Both Dockerfiles uninstall `pip` after installation.
- The final runtime image reports UID `100`, Python `3.12.16`, and no importable `pip` package.
- The final candidate starts as non-root and returns `200` for `/health/live` and `/health/ready`.
- The runtime image has no test-only dependency installation; the test image remains separate and also removes `pip` after its dev installation.
- The actual final image site-packages were copied to a temporary audit directory and scanned with `pip-audit`: `No known vulnerabilities found`. The local `nexusai-backend` package remained explicitly skipped because it is not a PyPI package.
- CI-parity audit after an ephemeral pip upgrade to `26.3`: `No known vulnerabilities found`; only the local package skip remained.
- Image history scan found no high-confidence Stripe/OpenAI key or private-key patterns.
- Remaining production gate: run the organization-approved registry/image scanner and verify provenance/SBOM policy before publication. No such remote scan is claimed here.

## 4. Migration 0008 rehearsal

Environment: `nexusai-migration-acceptance-20261207`, PostgreSQL `16-alpine`, `tmpfs` data only, no Docker volume and no owner service replacement.

1. Applied migrations through `0007_ai_provider_cost`.
2. Inserted synthetic user, wallet, welcome/purchase ledger entries, product, character, conversation, message, paid/fulfilled order and active subscription.
3. Applied `0008_advanced_ai_platform`.
4. Verified version `0008_advanced_ai_platform`, seven advanced tables, one user, one wallet, two ledger entries, one conversation, one message, one order and one subscription.
5. Verified wallet balance `120` equals the ledger sum `120`; order remained `paid`/`fulfilled`; subscription remained `active`.
6. Downgraded to `0007_ai_provider_cost`; verified advanced table count `0`, advanced user-column count `0`, and all pre-existing synthetic counts remained present.
7. Upgraded again to head and verified success.

`RESTORE_VERDICT=PASS` for this isolated rehearsal. No migration or SQL was executed against the owner database, and no historical migration was edited.

## 5. Browser acceptance evidence

Runtime used the final backend image `nexusai-backend:advanced-ai-acceptance-final`, frontend `http://127.0.0.1:5179`, API `http://127.0.0.1:8119`, isolated PostgreSQL, `NEXUSAI_AI_PROVIDER=mock`, `NEXUSAI_STRIPE_ENABLED=false`, `NEXUSAI_PUBLIC_RELEASE_ENABLED=false` and `VITE_DATA_MODE=api`.

Command:

```powershell
$env:NEXUSAI_E2E_MODE='isolated'
$env:NEXUSAI_STRIPE_ENABLED='false'
$env:NEXUSAI_FRONTEND_URL='http://127.0.0.1:5179'
$env:NEXUSAI_API_URL='http://127.0.0.1:8119/api/v1'
bun run test:e2e:advanced
```

Result: `PASS` — `advanced-api-browser`, `83` API-mode requests observed.

| Journey | Result | Proof |
| --- | --- | --- |
| Registration, consent and session | `PASS` | Real browser registration against FastAPI; redirected to wallet. |
| Welcome balance | `PASS` | Initial balance `20`. |
| Discovery and character | `PASS` | Atlas discovery/profile and conversation start. |
| MockAI generation and SSE completion | `PASS` | Assistant message persisted; API mode; no frontend mock fallback. |
| Financial reservation | `PASS` | Wallet moved from `20` to `18`; transactions were exactly `+20` and `-2`; sum `18`. |
| Persistent history | `PASS` | Chat page reload retained one user and one assistant message. |
| Memory update/delete | `PASS` | Memory created, edited to importance `4`, deleted, and absent from list. |
| Affinity | `PASS` | Successful interaction produced server-side affinity `1`. |
| Memory disable | `PASS` | Clear/toggle returned `memoryEnabled=false`. |
| Community workflow | `PASS` | Character moved `draft → pending_review`; it remained absent from public catalogue. |
| Report/block | `PASS` | Report and block were accepted; block was then removed. |
| Export/anonymization | `PASS` | Export contained the conversation and no deleted memory; account deletion returned subsequent `401`. |
| French/English translations | `PASS` | Browser switched `fr → en → fr`; document language updated. |
| Desktop/mobile layout | `PASS` | No horizontal overflow at `390px` and `1440px` on pricing route. |

The existing API browser journeys also passed: registration/wallet/logout and generation/history routes. The older demo-account browser scripts are MockAPI-specific and were not misrepresented as API-mode evidence.

## 6. Requirements-to-test traceability

| Requirement group | Status | Evidence | Limitation |
| --- | --- | --- | --- |
| F01–F02 authentication/session | `PASS local` | Backend auth tests; API browser registration, reload and logout coverage. | Email verification, password recovery and external identity providers are not implemented/accepted. |
| F03 catalogue | `PASS local` | Product seed/catalogue tests; browser pricing/catalogue load. | No commercial catalogue mutation acceptance. |
| F04–F05 Stripe Checkout, Billing and Portal | `PARTIAL` | Server-authoritative routes, fake-gateway and lifecycle tests from prior phases. | No owner Sandbox Checkout, renewal or Customer Portal session was created in this acceptance. |
| F06 wallet/ledger | `PASS local` | Full backend suite and browser `20 - 2 = 18` ledger invariant. | No real Stripe settlement in this phase. |
| F07–F08 characters/chat/history | `PASS local` | Backend suite; API browser discovery, SSE generation and reload. | Billed conversation deletion remains intentionally restricted to preserve financial history. |
| F09 memory/summary/affinity | `PASS local` | Expanded owner-scoped edit/delete/disable tests and browser evidence. | Vector memory is deferred; MockAI quality is not real-model quality. |
| F10 reservation/refund | `PASS automated` | Existing timeout/refund/idempotency/concurrency tests plus debit browser proof. | No real provider timeout or billable OpenAI request. |
| F11 PWA/responsive/offline | `PARTIAL` | PWA build, responsive browser widths and existing frontend tests. | Physical install, Android/iOS acceptance and full API-mode offline cache audit remain open. |
| F12 reports/blocks/admin | `PASS local` | Backend RBAC/workflow tests and browser report/block proof. | External moderation service and operational moderation staffing are absent. |
| F13 export/delete | `PASS local` | Backend deletion/ledger preservation tests and browser export/anonymization. | Legal retention policy and GDPR certification are not established. |
| F14 OAuth/community publication | `PARTIAL` | Private creator workflow, ownership and public-catalogue exclusion tests. | OAuth is absent; public release is fail-closed because age assurance is not approved. |
| R01–R02 balance/ledger invariants | `PASS local` | Full PostgreSQL suite, concurrency tests and browser transaction sum. | Production backup/reconciliation operations remain owner gates. |
| R03–R04 payment correlation/idempotent credit | `PARTIAL` | Stripe fake-gateway and webhook suites. | No real Sandbox payment or renewal evidence in this report. |
| R05–R07 AI reservation/refund/recovery | `PASS automated` | Full backend tests, idempotency and bounded refund/recovery tests. | Distributed worker/lease behavior needs production topology validation. |
| R08 Stripe refund/review | `PARTIAL` | Internal bounded refund tests and review states. | No real Stripe refund/dispute operation. |
| S01–S06 application security | `PASS local` | Auth/CSRF/RBAC/ownership/rate-limit/provider safety tests and secret scan. | TLS/CSP/reverse-proxy and distributed rate-limit deployment are not validated here. |
| S07 image/dependency security | `PASS candidate` | Digest-pinned base, non-root UID 100, pip removal, final image pip-audit and CI-parity audit. | Registry provenance/SBOM/organization image scanner still required. |
| S08 privacy/cache/logging | `PASS local / partial production` | Privacy tests, export/anonymization, PWA build and sanitized logs. | Production log access, retention and cache inspection require deployment validation. |
| T10–T13 AI/ownership/CSRF | `PASS local` | Backend PostgreSQL tests and API browser journey. | No external LLM acceptance. |
| T14–T15 PWA/offline/cache | `PARTIAL` | Build and responsive/browser checks. | No device installation or full service-worker inspection in this run. |
| T16–T17 refunds/privacy/moderation | `PASS automated/local browser` | Existing financial tests plus browser report/block/export/delete. | No external payment refund. |
| T18 restart/backup/CI/scan | `PARTIAL` | Migration rehearsal, image start/health, local CI parity and scans. | No owner backup restore or remote CI result claimed. |

### Tests executed

- Backend full suite on disposable PostgreSQL: `143 passed`.
- Targeted advanced backend suite: `9 passed`.
- Ruff: `All checks passed!`.
- Candidate backend and test images: built with `pip==26.2`, non-root `UID 100`, and no runtime `pip`.
- Frontend Bun audit: `No vulnerabilities found`, `747 packages` checked.
- Frontend lint: `0 errors`, `10` existing Fast Refresh warnings.
- Frontend typecheck: `PASS`.
- Frontend Vitest: `42 passed` across `6` files.
- Frontend production build/PWA generation: `PASS`.
- Isolated browser journey: `PASS`, final image/API mode, `83` API requests.
- Alembic check: `No new upgrade operations detected.`
- Compose config: `PASS`.
- Secret pattern scan: no tracked non-document matches; no changed-file matches; no values displayed.
- `git diff --check`: `PASS` before final commit.

## 7. Financial, Stripe and privacy boundaries

Automated financial regression remains protected: server-side product values, CSRF, ownership, idempotency, wallet row locking, ledger uniqueness, webhook inbox and Stripe-disabled test fixtures remain in place. The browser proof validates only the local MockAI debit and wallet ledger.

Not validated here:

- Real OpenAI generation, token usage, model response quality or provider billing.
- Stripe Sandbox Checkout, signed delivery, Customer Portal, monthly renewal, failed renewal, refund, dispute or live-mode rejection against the owner account.
- Public community publication, age/identity assurance or external moderation.
- OAuth, email verification, password recovery, legal retention notice, DPA, GDPR/PCI certification or production incident response.

An age checkbox is a self-declaration and is not age verification. The local export/anonymization flow is an implementation baseline, not a claim of full GDPR compliance.

## 8. Local commits and working tree

Existing local commits before this acceptance:

- `ace287e` — `feat(ai): add memory and community safety`
- `61de712` — `docs(ai): record advanced platform readiness`

Acceptance commits:

- `582b385` — `test: harden advanced AI acceptance runtime`
- `0316d1a` — `docs(audit): finalize advanced AI acceptance`
- `cf737d8` — `docs(audit): record acceptance commit ids`
- `cbb043c` — `fix(ai): harden memory context and build tooling`

The targeted correction commit changes only the memory context path, its regression tests, the Docker build-time `pip` pin and CI parity. No frontend file or authoritative specification was modified. No remote operation is performed.

## 9. Owner validation gates

Before any merge or public release, the owner must independently validate:

1. Review the complete diff against `origin/main` and every local commit.
2. Run the repository CI workflow on the proposed branch and resolve any environment-specific failure.
3. Approve the pinned base image, organization image scan, SBOM and provenance policy.
4. Perform real OpenAI Sandbox acceptance with the owner’s masked launcher and budget controls.
5. Perform Stripe Sandbox Starter, Premium renewal and Customer Portal checks using only fictitious payment details.
6. Verify webhook signatures, inbox/worker replay safety, ledger invariants and no duplicate credits.
7. Approve age assurance, moderation, privacy retention, support and incident procedures before public release.

Recommended owner push command, not executed by Codex:

```powershell
git push -u origin feat/advanced-ai-platform
```

Recommended pull request title:

`feat: accept advanced AI memory, community safety, and privacy foundations`

Recommended pull request description:

```text
Adds bounded owner-scoped AI memory, summaries, affinity/narrative state,
private community-character workflows, reports/blocks, privacy export and
account anonymization. Adds isolated migration rehearsal evidence, API-mode
browser acceptance, regression coverage and digest-pinned non-root backend
images with pip removed from runtime layers.

Stripe remains disabled and no real OpenAI request was made. Public community
release remains fail-closed because age assurance and external moderation are
not approved. Real provider, Customer Portal, renewal, refund, legal/privacy
and production deployment gates remain owner-controlled.
```

## 10. Targeted pre-merge correction review

### Confirmed defects

- `_update_summary()` could assemble six 240-character fragments into a 1,491-character value and raise `memory_too_large` during finalization. This could roll back a successful generation after its provider call and leave the financial request incomplete.
- `update_personalization()` loaded every message before selecting six, creating unnecessary memory pressure as conversations grew.
- Memory edit/delete invalidated neither persisted summaries nor the source message's derived context. Historical messages therefore could reintroduce a deleted or edited preference into the provider context.
- Docker construction used the digest-pinned base image but did not pin the build-time `pip` version. Runtime `pip` removal alone did not make the build tooling reproducible.

### Corrections implemented

- Added deterministic tail-bounded summarization at 1,000 characters while retaining total message-count and latest-message coverage metadata.
- Added bounded recent-message queries and source-message filtering for active, edited and deleted memories. Memory controls invalidate derived summaries without deleting conversation history.
- Added regression coverage for long conversations, exact wallet/affinity settlement, memory edit/delete/clear/disable context, source exclusion and history preservation.
- Pinned build-time `pip` to `26.2` in both Dockerfiles and CI, then removed it from both runtime images.

### Correction validation

- Targeted regression suite: `9 passed`.
- Full backend suite: `143 passed` on the disposable PostgreSQL target.
- Ruff: `All checks passed!`; Alembic: `No new upgrade operations detected.`
- Both candidate images built successfully; each runs as `app`/UID 100 and reports no importable runtime `pip`.
- Secret scan and `git diff --check`: passed. No real OpenAI or Stripe request was made.

### Remaining limitations

- Remote CI, registry provenance/SBOM, production deployment topology and external privacy/legal gates remain owner-controlled.
- Frontend source was not changed by this correction; the previously accepted `42` frontend tests remain the applicable baseline.
- Real OpenAI, Stripe Sandbox, Customer Portal, renewal and public-release acceptance remain unperformed.

## 11. Phase 5 roadmap — not started

1. Owner-approved real OpenAI Sandbox validation with measured usage, budget and two-attempt cap.
2. Stripe Sandbox Checkout, Premium renewal/Test Clock, Customer Portal and refund evidence.
3. Distributed worker/lease and recovery validation under the intended deployment topology.
4. Age assurance, moderation operations, privacy retention/GDPR/legal review and OAuth decision.
5. Production image provenance/SBOM, TLS/reverse proxy, observability, backup restore and incident drills.

**Final recommendation: CONDITIONAL GO for local branch review and owner-controlled push; NO-GO for merge, real provider claims, public community release and production deployment.**
