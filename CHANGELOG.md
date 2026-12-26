# Changelog

This project follows [Semantic Versioning](https://semver.org) and the [Keep a Changelog](https://keepachangelog.com) format.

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
