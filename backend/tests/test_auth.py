import re

from app.main import app
from tests.conftest import PASSWORD, Tenant, new_client, sign_in

PUBLIC = {"/api/v1/meta", "/api/v1/health", "/api/v1/auth/login"}


async def test_every_route_requires_a_session():
    async with new_client() as client:
        checked = 0
        for route in api_routes():
            if route[1] in PUBLIC:
                continue
            path = re.sub(r"{\w+}", "0198c0de-0000-7000-8000-000000000000", route[1])
            response = await client.request(route[0], path.removeprefix("/api/v1"), json={})
            assert response.status_code == 401, f"{route} answered {response.status_code}"
            checked += 1
    assert checked > 40


def api_routes() -> list[tuple[str, str]]:
    schema = app.openapi()
    return [
        (method.upper(), path)
        for path, operations in schema["paths"].items()
        for method in operations
    ]


async def test_wrong_password_and_unknown_account_look_the_same(town: Tenant):
    async with new_client() as client:
        wrong = await client.post(
            "/auth/login", json={"email": town.emails["operator"], "password": "not-the-password"}
        )
        unknown = await client.post(
            "/auth/login", json={"email": "nobody@test.example", "password": "not-the-password"}
        )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


async def test_login_is_rate_limited(town: Tenant):
    async with new_client() as client:
        codes = [
            (
                await client.post(
                    "/auth/login", json={"email": town.emails["auditor"], "password": "wrong"}
                )
            ).status_code
            for _ in range(20)
        ]
    assert codes[0] == 401
    assert codes[-1] == 429


async def test_session_cookie_is_not_readable_by_scripts(town: Tenant):
    async with new_client() as client:
        response = await client.post(
            "/auth/login", json={"email": town.emails["operator"], "password": PASSWORD}
        )
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie


async def test_logout_revokes_the_token(town: Tenant):
    client = await sign_in(town.emails["operator"])
    token = client.cookies["civitas_session"]
    assert (await client.post("/auth/logout")).status_code == 204
    async with new_client(cookies={"civitas_session": token}) as stolen:
        assert (await stolen.get("/auth/me")).status_code == 401


async def test_cross_site_write_is_rejected(town: Tenant):
    client = await town.as_("operator")
    response = await client.post("/auth/logout", headers={"Origin": "https://evil.example"})
    assert response.status_code == 403
    assert (await client.get("/auth/me")).status_code == 200


async def test_deactivated_account_loses_access_immediately(town: Tenant):
    operator, admin = await town.as_("operator"), await town.as_("municipal_admin")
    response = await admin.patch(f"/users/{town.users['operator']}", json={"is_active": False})
    assert response.status_code == 200
    assert (await operator.get("/auth/me")).status_code == 401
