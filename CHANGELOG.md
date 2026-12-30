# Changelog

This project follows [Semantic Versioning](https://semver.org) and the [Keep a Changelog](https://keepachangelog.com) format.

## [0.8.0] - 2026-12-29

### Added

- Notifications by email, for the kinds each person chooses. They start off, and carry a link instead of the address and notes of the incident
- Emails wait and are retried when the mail server is down
- `python -m app.cli send-test-email` checks the mail settings

### Changed

- `PUT /notifications/preferences` also needs the list `email`

### Upgrading

- Run the migrations. Docker Compose does it on start.
- To send email, set `SMTP_HOST`, `MAIL_FROM` and the rest of the mail settings in `.env`. Without them everything works as before.

## [0.7.0] - 2026-12-29

### Added

- Municipalities screen for superadministrators: create one with its first administrator and the usual categories, change it, deactivate it and enter it
- Each municipal administrator can change the name, the time zone and the opening view of the map
- A deactivated municipality keeps its records, and its accounts cannot sign in

### Fixed

- Signing out left the last screen, with its data, in view until the page was reloaded
- A superadministrator could not list or enter municipalities while none was selected, as on a new installation

### Removed

- The `create-organization` command. The screen replaces it

### Upgrading

- Run the migrations. Docker Compose does it on start.

## [0.6.0] - 2026-12-29

### Added

- The statistics of any period as a PDF, with the same figures and charts as the screen
- A PDF sheet of each incident: data, response times, units, closure and full history. It needs the `incidents.export` permission
- Both downloads are recorded in the audit log

### Upgrading

- The backend has a new dependency, ReportLab. Rebuild the images, or reinstall `backend`.

## [0.5.0] - 2026-12-29

### Added

- Territory editor: draw, adjust, archive and recover sectors on the map, and add, move and delete places. What is drawn over a neighbouring sector is trimmed
- `territory.manage` permission, for the municipal administrator and the security director

### Changed

- `GET /geo/sectors` also returns archived sectors, marked with `is_active`. New incidents ignore them

### Upgrading

- Run the migrations, then `python -m app.cli bootstrap` to give the roles their new permission. Docker Compose does both on start.

## [0.4.0] - 2026-12-29

### Added

- Phone layout: modules in a bottom bar, and the queue and the map of the operations center take turns on the screen
- Activity and alerts name the incident and its address instead of its code only
- Sign-in page of the demo with what each role can do
- Readable action names in the audit log, and filters for requests and staff
- Page titles per module

### Changed

- The operations map opens on the whole municipality
- The light map uses muted colours, so that priorities stand out
- The incident and community lists hide their secondary columns when space is short
- Demo incidents reach every sector, and units patrol the sector they start in

### Fixed

- Opening an incident on the map from the incident list did not move the map to it
- Closed incidents were not marked on the map
- Closing an incident released its units without recording it in the history
- Clicking a unit always described it as available
- The permission table left out the community module
- Copying a code failed without a message where the browser has no clipboard access
- The notification list ran off the screen on phones
- Low contrast in the busiest hour of the statistics grid, dark theme

### Upgrading

- Demo installations: run `python -m app.cli reset-demo`.

## [0.3.0] - 2026-12-26

### Changed

- The demo runs over the real streets of Santiago Centro and Providencia, with invented people and events. Incidents sit at crossings, never at house numbers
- The light map shows parks, buildings and road classes. The dark map uses the colours of the interface

### Fixed

- Stray scrollbars around the tabs of the incident queue in narrow windows

### Removed

- The invented towns and `GET /geo/base-map`

### Upgrading

- Demo installations: run `python -m app.cli reset-demo`.

## [0.2.0] - 2026-12-26

### Added

- Community module: requests with referral, follow-up and satisfaction, commitments, meetings and activities, neighbourhood organizations, municipal departments and recurring infrastructure problems
- `community.read` and `community.manage` permissions

### Changed

- Demo towns have invented streets, drawn by the code, instead of real cartography. Simulated units drive along them

### Upgrading

- Run the migrations, then `python -m app.cli bootstrap` to give the roles their new permissions. Docker Compose does both on start.

## [0.1.0] - 2026-12-26

### Added

- Operations center with live queue, map, alerts and activity
- Incidents with history, notes, attachments, filters and CSV export
- Dispatch with candidates by distance, reassignment and progress
- Map with clustering, sectors, places, historical density, search and measuring
- Resources with logbook, and a weekly shift calendar with conflict detection
- Statistics with comparison between periods
- Accounts, eight roles, revocable sessions, audit log and notifications
- Demo mode with fictional data and a simulator
- Docker Compose setup and continuous integration
