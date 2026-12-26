# Deployment

The Compose file is a starting point for one server. Before real data goes in:

1. Copy `.env.example` to `.env`. Set `ENVIRONMENT=production`, `DEMO_MODE=false` and two long random passwords made of letters and digits, because they become part of a URL.
2. Put a TLS proxy in front, set `ALLOWED_ORIGINS` to the public address and `COOKIE_SECURE=true`. In production the API refuses to start with an insecure cookie or placeholder passwords.
3. Nginx reports the address of whoever connects to it. Behind another proxy, configure `set_real_ip_from` in `frontend/nginx.conf.template`, or the audit log and the login limit will see only the proxy.
4. Create the first organization and administrator:

   ```sh
   docker compose run --rm migrate python -m app.cli create-organization "Municipalidad" municipalidad --lng -70.65 --lat -33.45
   docker compose run --rm migrate python -m app.cli create-superadmin admin@municipalidad.example "Name"
   ```

   Municipal departments and neighbourhood organizations are created on the Community screen. Sectors and places are loaded with SQL for now. An editor is on the roadmap.
5. Back up the `db` and `attachments` volumes, and test a restore.
6. The browser asks OpenFreeMap for map tiles, which reveals the area being viewed. To avoid it, serve your own and set `VITE_MAP_STYLE_LIGHT`, `VITE_MAP_STYLE_DARK` and `MAP_TILES_ORIGIN`.

The API accepts 600 requests per minute from one IP address. Offices often share a single public address, so raise `REQUESTS_PER_MINUTE` if people see "Demasiadas solicitudes" during normal work.

Database passwords only apply when the volume is first created. To change them later, use `ALTER ROLE`.

Personal data in incidents is subject to Chilean law. Review retention (`AUDIT_RETENTION_DAYS`) and access with your legal team.
