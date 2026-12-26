"""Administrative commands: python -m app.cli <command>."""

import argparse
import asyncio
import getpass
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app import models  # noqa: F401  Registers every table.
from app.core.config import get_settings
from app.core.maintenance import owner_session
from app.core.permissions import DEFAULT_ROLES, SUPERADMIN
from app.core.security import hash_password
from app.demo.seed import seed_demo
from app.modules.identity.models import Organization, Role, User


async def sync_roles() -> None:
    """Make the roles table match the catalogue in code."""
    async with owner_session() as db:
        for key, (name, permissions) in DEFAULT_ROLES.items():
            values = {"name": name, "permissions": sorted(permissions)}
            await db.execute(
                insert(Role)
                .values(key=key, **values)
                .on_conflict_do_update(index_elements=["key"], set_=values)
            )
        await db.commit()


async def bootstrap() -> None:
    """Idempotent. Runs on every deployment, after the migrations."""
    await sync_roles()
    if not get_settings().demo_mode:
        return
    async with owner_session() as db:
        exists = await db.scalar(select(Organization.id).where(Organization.is_demo).limit(1))
    if exists is None:
        await seed_demo()


async def reset_demo() -> None:
    if not get_settings().demo_mode:
        raise SystemExit("Refusing to reset: DEMO_MODE is not enabled.")
    await seed_demo()


async def create_organization(name: str, slug: str, lng: float, lat: float) -> None:
    async with owner_session() as db:
        db.add(Organization(name=name, slug=slug, center_lng=lng, center_lat=lat))
        await db.commit()


async def create_superadmin(email: str, name: str) -> None:
    password = getpass.getpass("Password (12 characters or more): ")
    if len(password) < 12:
        raise SystemExit("The password is too short.")
    async with owner_session() as db:
        role = (await db.scalars(select(Role).where(Role.key == SUPERADMIN))).one()
        db.add(
            User(
                role=role,
                email=email.lower(),
                full_name=name,
                password_hash=hash_password(password),
            )
        )
        await db.commit()


def export_openapi(path: Path) -> None:
    from app.main import app

    document = json.dumps(app.openapi(), indent=1, ensure_ascii=False)
    path.write_text(document + "\n", encoding="utf-8", newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("bootstrap")
    commands.add_parser("reset-demo")
    commands.add_parser("export-openapi").add_argument("path", type=Path)
    organization = commands.add_parser("create-organization")
    organization.add_argument("name")
    organization.add_argument("slug")
    organization.add_argument("--lng", type=float, required=True)
    organization.add_argument("--lat", type=float, required=True)
    superadmin = commands.add_parser("create-superadmin")
    superadmin.add_argument("email")
    superadmin.add_argument("name")
    args = parser.parse_args()
    match args.command:
        case "bootstrap":
            asyncio.run(bootstrap())
        case "reset-demo":
            asyncio.run(reset_demo())
        case "export-openapi":
            export_openapi(args.path)
        case "create-organization":
            asyncio.run(create_organization(args.name, args.slug, args.lng, args.lat))
        case "create-superadmin":
            asyncio.run(create_superadmin(args.email, args.name))


if __name__ == "__main__":
    main()
