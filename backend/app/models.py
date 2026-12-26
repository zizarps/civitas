"""Imports every model so that metadata is complete."""

from app.core.db import Base
from app.modules.audit import models as audit
from app.modules.community import models as community
from app.modules.dispatch import models as dispatch
from app.modules.geo import models as geo
from app.modules.identity import models as identity
from app.modules.incidents import models as incidents
from app.modules.notifications import models as notifications
from app.modules.resources import models as resources
from app.modules.shifts import models as shifts

__all__ = [
    "Base",
    "audit",
    "community",
    "dispatch",
    "geo",
    "identity",
    "incidents",
    "notifications",
    "resources",
    "shifts",
]
