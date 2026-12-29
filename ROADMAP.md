# Roadmap

Each phase ends with something that runs and is tested.

| Phase | State |
| --- | --- |
| 1. Infrastructure | Done |
| 2. Accounts, roles, sessions, audit | Done |
| 3. Incidents and operations center | Done |
| 4. Map | Done |
| 5. Resources, dispatch, shifts | Done. Missing: positions from real devices |
| 6. Community, statistics, reports | Done |
| 7. Security, performance, tests | In progress |
| 8. Documentation and public demo | Documentation done. No hosted demo yet |

## Next

- Email notifications
- Position intake from GPS devices, with a documented protocol
- Names of incident states configurable by municipality
- Screens to create and configure organizations
- Two-factor authentication
- Transactional outbox for events
- Locked backend dependencies
- Remove the audit exception for CVE-2026-137940 when Pillow publishes a fix

## Out of scope

Profiling of people, facial recognition and crime prediction about individuals.
