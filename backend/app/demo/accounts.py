"""Fictional accounts published by the demo. They never exist outside DEMO_MODE."""

from dataclasses import dataclass

from app.core.permissions import DEFAULT_ROLES

# Public on purpose: it only opens accounts holding synthetic data.
DEMO_PASSWORD = "Demo-Civitas-2026"  # noqa: S105


@dataclass(frozen=True)
class DemoAccount:
    email: str
    full_name: str
    role: str
    summary: str

    @property
    def role_name(self) -> str:
        return DEFAULT_ROLES[self.role][0]


DEMO_ACCOUNTS = (
    DemoAccount(
        "operador@demo.civitas.example",
        "Marcela Riquelme Demo",
        "operator",
        "Registra incidentes y les envía unidades",
    ),
    DemoAccount(
        "supervisor@demo.civitas.example",
        "Hernán Cifuentes Demo",
        "supervisor",
        "Coordina incidentes, turnos y recursos",
    ),
    DemoAccount(
        "director@demo.civitas.example",
        "Paula Arancibia Demo",
        "security_director",
        "Ve toda la operación, las cuentas y la auditoría",
    ),
    DemoAccount(
        "agente@demo.civitas.example",
        "Iván Sepúlveda Demo",
        "agent",
        "Atiende los incidentes de su unidad en terreno",
    ),
    DemoAccount(
        "analista@demo.civitas.example",
        "Rocío Bahamondes Demo",
        "analyst",
        "Consulta y exporta incidentes y estadísticas",
    ),
    DemoAccount(
        "auditor@demo.civitas.example",
        "Tomás Villagra Demo",
        "auditor",
        "Revisa incidentes, cuentas y auditoría sin modificar",
    ),
    DemoAccount(
        "admin@demo.civitas.example",
        "Elena Marambio Demo",
        "municipal_admin",
        "Configura cuentas y categorías, con acceso completo",
    ),
)
