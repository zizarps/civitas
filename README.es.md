# CIVITAS

[![CI](https://github.com/zizarps/civitas/actions/workflows/ci.yml/badge.svg)](https://github.com/zizarps/civitas/actions/workflows/ci.yml)

Plataforma de código abierto para gestionar la seguridad pública municipal y las operaciones comunitarias, construida con FastAPI, React y PostGIS.

[English version](README.md)

![Centro de operaciones: cola, mapa con densidad histórica y actividad en vivo](docs/images/operations-density.png)

Los equipos municipales de seguridad en Chile reciben llamadas, envían patrullas y planifican turnos. CIVITAS reúne ese trabajo: un operador registra un incidente, elige una unidad y la sigue en un mapa en vivo, y cada paso queda en el historial. La interfaz está en español. El código y la documentación técnica están en inglés.

## Qué hace

- **Centro de operaciones.** Cola por prioridad, mapa en vivo, alertas de incidentes que esperan demasiado y actividad reciente.
- **Incidentes.** Registro sobre el mapa, filtros, búsqueda, observaciones, archivos, historial completo, exportación CSV y una ficha en PDF de cada uno.
- **Despacho.** Unidades disponibles ordenadas por distancia. Siempre decide una persona.
- **Mapa.** Sectores, unidades, lugares, densidad histórica, medición de distancias y búsqueda sobre los datos propios.
- **Recursos.** Vehículos, motos y patrullas a pie, con estado, kilometraje y bitácora.
- **Turnos.** Calendario semanal con dotación por turno. La propia base de datos rechaza los traslapes.
- **Comunidad.** Solicitudes vecinales con derivación a departamentos municipales, compromisos con fecha límite, reuniones, satisfacción y problemas de infraestructura que se repiten.
- **Estadísticas.** Comparación entre periodos, medianas de tiempos de respuesta y carga por día y hora. Cualquier periodo se descarga como informe PDF.
- **Administración.** Municipios, cuentas, ocho roles, categorías, sectores y lugares dibujados en el mapa, sesiones abiertas y auditoría.
- **Notificaciones.** En vivo, con bandeja, y por correo para quien lo pida. Cada persona elige qué recibe.

No perfila personas, no reconoce rostros ni predice delitos de individuos. No se aceptarán contribuciones que agreguen esas funciones.

## Probar la demostración

Necesitas Docker con Compose.

```sh
git clone https://github.com/zizarps/civitas.git
cd civitas
docker compose up --build
```

Abre <http://localhost:8080> y elige un rol en la página de ingreso. El mapa muestra calles reales de Santiago y Providencia. Las personas, unidades e incidentes son inventados, y nada proviene de esas municipalidades. Un simulador hace de patrullas. El mapa necesita conexión a internet.

Antes de usarla con datos reales, lee la [guía de despliegue](docs/deployment.md) (en inglés).

## Cómo está construida

El diagrama está en el [README en inglés](README.md#how-it-is-built). Las decisiones principales:

- Las municipalidades se separan dos veces: con filtros explícitos y con seguridad por filas en PostgreSQL.
- Los permisos se verifican en el servidor. La interfaz solo oculta lo que fallaría.
- Las sesiones viven en el servidor y se pueden revocar. El navegador guarda una cookie HttpOnly.
- Los eventos salen después de confirmar la transacción y llevan identificadores, así que ninguna pantalla muestra un cambio que se revirtió.
- La auditoría y el historial de incidentes solo admiten agregar registros.

Más detalle en [ARCHITECTURE.md](docs/ARCHITECTURE.md). La API se documenta en `/api/docs` mientras está en marcha.

## Desarrollo

La guía para trabajar sin contenedores está en [docs/development.md](docs/development.md).

## Estado

Versión 0.8.0. Lo que viene está en la [hoja de ruta](ROADMAP.md).

[Contribuir](CONTRIBUTING.md) · [Seguridad](SECURITY.md) · [Cambios](CHANGELOG.md) · [Licencia MIT](LICENSE)

Datos del mapa © colaboradores de OpenStreetMap, teselas de OpenFreeMap. Las redes de calles de `backend/app/demo/streets` y el dibujo de `frontend/public/streets.svg` derivan de OpenStreetMap y se distribuyen bajo la [ODbL](https://opendatacommons.org/licenses/odbl/1-0/), no bajo la licencia MIT.
