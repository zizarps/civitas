# Deployment

The Compose file is a starting point for one server. Before real data goes in:

1. Copy `.env.example` to `.env`. Set `ENVIRONMENT=production`, `DEMO_MODE=false` and two long random passwords made of letters and digits, because they become part of a URL.
2. Put a TLS proxy in front, set `ALLOWED_ORIGINS` to the public address and `COOKIE_SECURE=true`. In production the API refuses to start with an insecure cookie or placeholder passwords.
3. Nginx reports the address of whoever connects to it. Behind another proxy, configure `set_real_ip_from` in `frontend/nginx.conf.template`, or the audit log and the login limit will see only the proxy.
4. Create the superadministrator. The command asks for a password:

   ```sh
   docker compose run --rm migrate python -m app.cli create-superadmin admin@municipalidad.example "Name"
   ```

   Sign in with that account to create the first municipality and its administrator. That person adds the other accounts, the sectors and the places under Administration, and the municipal departments on the Community screen.
5. To send notifications by email, set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` and `MAIL_FROM`. The connection is encrypted unless `SMTP_SECURITY` says otherwise. The links use the first of `ALLOWED_ORIGINS`. Check it with:

   ```sh
   docker compose exec worker python -m app.cli send-test-email you@municipalidad.example
   ```

   Emails are off until each person turns them on under Notifications.
6. Back up the `db` and `attachments` volumes, and test a restore.
7. The browser asks OpenFreeMap for map tiles, which reveals the area being viewed. To avoid it, serve your own and set `VITE_MAP_STYLE_LIGHT`, `VITE_MAP_STYLE_DARK` and `MAP_TILES_ORIGIN`.

The API accepts 600 requests per minute from one IP address. Offices often share a single public address, so raise `REQUESTS_PER_MINUTE` if people see "Demasiadas solicitudes" during normal work.

Database passwords only apply when the volume is first created. To change them later, use `ALTER ROLE`.

Personal data in incidents is subject to Chilean law. Review retention (`AUDIT_RETENTION_DAYS`) and access with your legal team.
