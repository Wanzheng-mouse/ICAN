"""Router package for the ICAN API (M4, 2026-07-26).

Each module defines an ``APIRouter`` instance; ``app/main.py`` imports them and
calls ``app.include_router(...)``. Keeping them here (rather than a single flat
file) keeps per-domain route code isolated and reviewable.
"""

from app.routers import (
    audit,
    auth,
    blueprints,
    business,
    dashboard,
    evolutions,
    evolution_system,
    generation,
    health,
    notifications,
    orchestration,
    projects,
    reports,
    requirements,
    resource,
    scenarios,
    search,
    simulations,
    templates,
    ws,
)

__all__ = [
    "audit",
    "auth",
    "blueprints",
    "business",
    "dashboard",
    "evolution_system",
    "evolutions",
    "generation",
    "health",
    "notifications",
    "orchestration",
    "projects",
    "reports",
    "requirements",
    "resource",
    "scenarios",
    "search",
    "simulations",
    "templates",
    "ws",
]
