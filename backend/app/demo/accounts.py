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

    @property
    def role_name(self) -> str:
        return DEFAULT_ROLES[self.role][0]


DEMO_ACCOUNTS = (
    DemoAccount("operador@demo.civitas.example", "Marcela Riquelme Demo", "operator"),
    DemoAccount("supervisor@demo.civitas.example", "Hernán Cifuentes Demo", "supervisor"),
    DemoAccount("director@demo.civitas.example", "Paula Arancibia Demo", "security_director"),
    DemoAccount("agente@demo.civitas.example", "Iván Sepúlveda Demo", "agent"),
    DemoAccount("analista@demo.civitas.example", "Rocío Bahamondes Demo", "analyst"),
    DemoAccount("auditor@demo.civitas.example", "Tomás Villagra Demo", "auditor"),
    DemoAccount("admin@demo.civitas.example", "Elena Marambio Demo", "municipal_admin"),
)
