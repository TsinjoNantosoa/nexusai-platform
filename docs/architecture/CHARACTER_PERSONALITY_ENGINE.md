# Character Personality Engine

## Built-in characters

Atlas, Luna, Nova and Echo remain server-seeded characters. Their catalogue identity and server-side prompts are authoritative; the browser only receives presentation metadata.

## Community characters

Community personality, background and greeting fields are stored with the character and included by the backend when a conversation is created or generated. User-authored fields pass local moderation and are marked untrusted. They cannot select a provider, alter billing, bypass age policy or replace system safety instructions.

## Runtime behavior

The AI service loads the character from PostgreSQL, verifies publication/block state and constructs the provider request server-side. Client input can select a character slug but cannot submit a system prompt or model override.

## Release boundary

Public community publication is fail-closed by `public_release_enabled=false`. The existing `age_confirmed` account field is a self-declaration, not identity or age verification. Public release therefore remains disabled until the owner approves and implements an age-assurance policy.
