# Community Character Platform

## Workflow

Creators can create private drafts, edit owned drafts, submit them for review and archive them. A submitted character is not visible in the public catalogue until moderation succeeds.

## Ownership

All creator management queries include `owner_id`. A creator cannot read, edit, submit or archive another creator's character by changing a slug. Admin routes require the existing admin dependency and CSRF for mutations.

## Discovery and reporting

The public catalogue exposes only records with `published=true`, `visibility=public` and `workflow_status=published`. Reports are unique per reporter and character, retained for moderation, and anonymized when the reporter deletes their account. Users can block characters; blocked characters cannot be used for new conversations.

## Moderation and release

Local moderation rejects disallowed creator text before persistence. Admin decisions are audited. Public release is additionally gated by `public_release_enabled`, which is false by default because the current age gate is only self-declared.
