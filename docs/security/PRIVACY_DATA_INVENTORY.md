# Privacy Data Inventory

| Data | Store | Purpose | Deletion/anonymization |
| --- | --- | --- | --- |
| Account email, age declaration, terms flag | `users` | Authentication and eligibility | Replaced with an invalid anonymized address; account access revoked |
| Sessions and CSRF hashes | `sessions` | Authentication | Revoked on account deletion |
| Messages and summaries | `messages`, `conversation_summaries` | Conversation continuity | Message content and summaries removed on deletion |
| Structured memories | `memories` | User-controlled personalization | Clear, delete or account deletion removes/deactivates |
| Affinity/narrative state | `affinities`, `affinity_events`, `narrative_states` | Relationship UX | Removed on account deletion |
| Character reports/blocks | `character_reports`, `character_blocks` | Safety moderation | Reporter identity nullified; blocks removed |
| Wallet/ledger/orders | `wallets`, `wallet_entries`, `orders` | Financial audit | Preserved; export excludes secrets |
| AI request audit | `ai_requests` | Cost and financial integrity | Preserved for audit; no provider secret stored |

The export endpoint omits password hashes, provider credentials, Stripe secrets and system prompts. Exported conversation text remains user data and is delivered only to the authenticated account.
