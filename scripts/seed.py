"""Development seed script. Creates demonstration data clearly labelled as such."""
from __future__ import annotations

import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app.database.base import AsyncSessionLocal, engine
from app.models import *  # noqa: F401,F403
from app.database.base import Base
from app.core.security import hash_password, generate_api_key, hash_api_key
from app.models.core import (
    Organisation, User, OrganisationMembership, Application, APIKey, AuditLog,
)
from app.models.sentinel import DetectionRule, SecurityEvent, Incident
from app.models.ghost import DecoyProfile
from app.models.detective import Investigation
from app.services.sentinel import ensure_system_rules


DEMO_TAG = "[DEMO DATA]"


async def seed():
    print("Seeding demonstration data...")

    async with AsyncSessionLocal() as db:
        # User
        user = User(
            id="seed-user-0001",
            email="admin@phantom.demo",
            hashed_password=hash_password("PhantomDemo2026!"),
            full_name=f"{DEMO_TAG} Admin User",
            is_active=True,
            is_superuser=True,
        )
        db.add(user)

        # Organisation
        org = Organisation(
            id="seed-org-0001",
            name=f"{DEMO_TAG} Acme Security",
            slug="acme-security",
            description="Demonstration organisation — not real.",
            is_active=True,
        )
        db.add(org)

        membership = OrganisationMembership(
            id="seed-mem-0001",
            organisation_id=org.id,
            user_id=user.id,
            role="owner",
        )
        db.add(membership)

        # Application
        app_obj = Application(
            id="seed-app-0001",
            organisation_id=org.id,
            name=f"{DEMO_TAG} Acme Web API",
            description="Demo application representing the protected service.",
            environment="production",
        )
        db.add(app_obj)

        # API Key
        plaintext = generate_api_key()
        api_key = APIKey(
            id="seed-key-0001",
            organisation_id=org.id,
            application_id=app_obj.id,
            name=f"{DEMO_TAG} Demo API Key",
            key_hash=hash_api_key(plaintext),
            key_prefix=plaintext[:8],
            permissions=["*"],
            is_active=True,
        )
        db.add(api_key)

        await db.flush()

        # Detection rules
        await ensure_system_rules(db, org.id)

        # Seed security events
        for i, (etype, sev, ip) in enumerate([
            ("authentication_failure", "high", "198.51.100.42"),
            ("authentication_failure", "high", "198.51.100.42"),
            ("authentication_failure", "high", "198.51.100.42"),
            ("http_request", "medium", "203.0.113.17"),
            ("endpoint_enumeration", "high", "198.51.100.42"),
            ("suspicious_file_submission", "medium", "203.0.113.17"),
        ]):
            ev = SecurityEvent(
                organisation_id=org.id,
                application_id=app_obj.id,
                event_type=etype,
                source_ip=ip,
                destination="/admin" if "admin" in etype else "/api",
                severity=sev,
                risk_score=0.75,
                matched_rules=[],
                request_metadata={"demo": True},
                raw_payload={"demo": True},
                status="new",
            )
            db.add(ev)
        await db.flush()

        # Seed incident
        incident = Incident(
            id="seed-inc-0001",
            organisation_id=org.id,
            application_id=app_obj.id,
            title=f"{DEMO_TAG} Repeated Authentication Failures from 198.51.100.42",
            description="Demo incident — not a real security event.",
            severity="high",
            status="open",
            risk_score=0.8,
            source_event_ids=[],
            source_ips=["198.51.100.42"],
            indicators={"demo": True},
        )
        db.add(incident)

        # Decoy profile
        decoy_profile = DecoyProfile(
            id="seed-profile-0001",
            organisation_id=org.id,
            name=f"{DEMO_TAG} Web Application Decoy",
            description="Simulates a vulnerable web application. Demo only.",
            environment_type="web_app",
            os_image="ubuntu-24.04",
            exposed_services=[{"port": 80, "protocol": "http", "service": "nginx"}],
            session_limit=10,
            lifetime_minutes=120,
            egress_policy="blocked",
            cleanup_policy="terminate",
        )
        db.add(decoy_profile)

        # Investigation
        investigation = Investigation(
            id="seed-inv-0001",
            organisation_id=org.id,
            application_id=app_obj.id,
            incident_id=incident.id,
            title=f"{DEMO_TAG} Investigation: 198.51.100.42 Activity",
            description="Demo investigation — correlated from seed incident.",
            status="open",
            source_indicators=[{"type": "ip", "value": "198.51.100.42"}],
            attribution_level=2,
            confidence_scores={"network": 0.6, "session": 0.3, "identity": 0.0},
        )
        db.add(investigation)

        incident.investigation_id = investigation.id

        await db.commit()

    print(f"\n{'='*60}")
    print("SEED COMPLETE — DEMONSTRATION DATA ONLY")
    print(f"{'='*60}")
    print(f"Login email : admin@phantom.demo")
    print(f"Login pass  : PhantomDemo2026!")
    print(f"API Key     : {plaintext}  (store this — shown once)")
    print(f"Org ID      : seed-org-0001")
    print(f"App ID      : seed-app-0001")
    print(f"{'='*60}")
    print("All data is labelled [DEMO DATA] and is not real.")


if __name__ == "__main__":
    asyncio.run(seed())
