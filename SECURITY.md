# Security

## Report a vulnerability

Do not open a public issue. Use **Report a vulnerability** in the Security tab of the repository. Include the steps to reproduce it and what it allows. We aim to answer within a week.

Only the latest version receives fixes.

## What is in place

- Argon2id password hashes, login limits by account and address, revocable server-side sessions
- `HttpOnly`, `SameSite=Strict` cookie and origin check on every write
- Permissions checked on the server, and tenant isolation also enforced by row-level security
- Append-only audit log and incident history for the API's database role
- Attachments checked by content, stored outside the web root and served as downloads
- Content Security Policy without inline scripts

The demo accounts and their password are public on purpose. They exist only with `DEMO_MODE=true`, which also locks accounts and categories. Never enable it with real data.
