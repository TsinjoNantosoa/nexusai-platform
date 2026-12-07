# Moderation Workflow

1. Creator saves a draft. Local moderation rejects clearly disallowed text.
2. Creator submits the draft; status changes to `pending_review` and an audit event is recorded.
3. An admin reviews pending characters and reports without receiving private message content.
4. Admin chooses `published`, `rejected`, `suspended` or `archived`. The decision note and actor are audited.
5. Public publication is blocked unless the server-side release flag and approved age-assurance policy are enabled.
6. A user may report or block a published character. Duplicate reports are not created.

The current operational recommendation is to keep `public_release_enabled=false`, use MockAI for isolated development, and review reports before any public release.
