"""INTELLIGENCE service: AI-orchestrated report generation."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.config import settings
from app.core.exceptions import NotFoundError, ValidationError
from app.models.intelligence import AIReport
from app.schemas.intelligence import ReportGenerateRequest


# ── Provider abstraction ───────────────────────────────────────────────────────

SYSTEM_PROMPT = (
    "You are PHANTOM's threat intelligence analyst. Produce a structured incident "
    "analysis grounded ONLY in the evidence provided. Do not invent observations. "
    "Distinguish observed facts from inferences. If evidence is insufficient, say so. "
    "Never attribute human identity from an IP address. "
    "Return JSON with keys: executive_summary, incident_overview, observed_activity, "
    "relevant_indicators, possible_techniques, mitre_mappings, evidence_references, "
    "confidence (0-1 float), alternative_explanations, unknowns, recommended_actions."
)


class BaseAIProvider:
    name: str = "base"
    is_rule_based: bool = True

    def generate_report(self, evidence: dict[str, Any]) -> dict[str, Any]:
        return RuleBasedProvider().generate_report(evidence)


class RuleBasedProvider(BaseAIProvider):
    name = "rule_based"
    is_rule_based = True

    def generate_report(self, evidence: dict[str, Any]) -> dict[str, Any]:
        events = evidence.get("events", [])
        incidents = evidence.get("incidents", [])
        indicators = evidence.get("indicators", [])
        findings = evidence.get("findings", [])
        source_ips = sorted({e.get("source_ip") for e in events if e.get("source_ip")})

        observed_activity = [
            {
                "description": f"Event '{e.get('event_type', 'unknown')}' from {e.get('source_ip', 'unknown')}",
                "severity": e.get("severity", "info"),
                "evidence_ref": e.get("id"),
            }
            for e in events[:20]
        ]

        relevant_indicators = [
            {"type": "ip", "value": ip, "source": "observed security events"}
            for ip in source_ips
        ] + [
            {"type": i.get("indicator_type"), "value": i.get("value"), "source": "TRACE indicator store"}
            for i in indicators[:20]
        ]

        techniques = []
        for e in events:
            et = e.get("event_type", "")
            if et == "authentication_failure":
                techniques.append({"technique_id": "T1110", "name": "Brute Force",
                                   "evidence_ref": e.get("id")})
            elif et == "http_request" and "/admin" in str(e.get("destination", "")):
                techniques.append({"technique_id": "T1087", "name": "Account Discovery",
                                   "evidence_ref": e.get("id")})
        seen = set()
        deduped = []
        for t in techniques:
            if t["technique_id"] not in seen:
                seen.add(t["technique_id"])
                deduped.append(t)
        techniques = deduped

        incident = incidents[0] if incidents else None
        confidence = 0.0
        if observed_activity:
            confidence = min(0.9, 0.3 + 0.1 * len(observed_activity))
        if relevant_indicators:
            confidence = min(0.9, confidence + 0.1)

        unknowns = [
            "Human attribution is unknown — insufficient independent evidence.",
            "Approximate geolocation does not identify a person.",
        ]
        if not indicators:
            unknowns.append("No enriched network indicators available for this incident.")

        recommendations = [
            {"action": "rate_limit", "title": "Apply rate limiting to authentication endpoints",
             "risk": "low"},
            {"action": "monitor", "title": "Continue monitoring source IPs for repeated activity",
             "risk": "low"},
        ]
        if source_ips:
            recommendations.append({
                "action": "block_ip",
                "title": f"Consider blocking or challenging {', '.join(source_ips[:3])}",
                "risk": "medium",
                "parameters": {"ips": source_ips[:3]},
            })

        return {
            "executive_summary": (
                f"[RULE-BASED ANALYSIS] "
                + (f"Incident '{incident['title']}' shows {len(observed_activity)} observed "
                   f"activities from {len(source_ips)} distinct source connections."
                   if incident else
                   f"{len(observed_activity)} observed activities from "
                   f"{len(source_ips)} distinct source connections.")
                + " Human attribution remains unknown; insufficient corroborated evidence."
            ),
            "incident_overview": (
                f"Incident severity: {incident.get('severity', 'n/a')}. Status: "
                f"{incident.get('status', 'n/a')}."
                if incident else "No specific incident linked."
            ),
            "observed_activity": observed_activity,
            "relevant_indicators": relevant_indicators,
            "possible_techniques": techniques,
            "mitre_mappings": techniques,
            "evidence_references": [e.get("id") for e in events[:20] if e.get("id")],
            "confidence": round(confidence, 2),
            "alternative_explanations": [
                "Source IP may be shared infrastructure (VPN, proxy, carrier-grade NAT).",
                "Activity may be automated scanning rather than targeted intrusion.",
            ],
            "unknowns": unknowns,
            "recommended_actions": recommendations,
        }


class OpenAIProvider(BaseAIProvider):
    """Calls the OpenAI Chat Completions API (also compatible with OpenRouter)."""
    name = "openai"
    is_rule_based = False

    def __init__(self, api_key: str, model: str, base_url: str | None = None):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url or "https://api.openai.com/v1"

    def generate_report(self, evidence: dict[str, Any]) -> dict[str, Any]:
        try:
            import openai as oai
        except ImportError:
            raise RuntimeError(
                "openai package is not installed. Run: pip install openai>=1.35.0"
            )

        skeleton = RuleBasedProvider().generate_report(evidence)
        user_prompt = (
            "EVIDENCE:\n" + json.dumps(evidence, default=str)[:60000]
        )

        client = oai.OpenAI(api_key=self.api_key, base_url=self.base_url)
        try:
            resp = client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                response_format={"type": "json_object"},
                timeout=60,
            )
            content = resp.choices[0].message.content
            parsed = json.loads(content)
            return {**skeleton, **parsed}
        except oai.AuthenticationError as exc:
            raise RuntimeError(f"OpenAI authentication failed: {exc}") from exc
        except oai.RateLimitError as exc:
            raise RuntimeError(f"OpenAI rate limit exceeded: {exc}") from exc
        except Exception as exc:
            raise RuntimeError(f"OpenAI provider call failed: {exc}") from exc


class OpenRouterProvider(BaseAIProvider):
    """Calls the OpenRouter API using the OpenAI-compatible endpoint."""
    name = "openrouter"
    is_rule_based = False

    def __init__(self, api_key: str, model: str, base_url: str | None = None):
        self.api_key = api_key
        self.model = model
        # OpenRouter's OpenAI-compatible base URL
        self.base_url = base_url or "https://openrouter.ai/api/v1"

    def generate_report(self, evidence: dict[str, Any]) -> dict[str, Any]:
        try:
            import openai as oai
        except ImportError:
            raise RuntimeError(
                "openai package is not installed. Run: pip install openai>=1.35.0"
            )

        skeleton = RuleBasedProvider().generate_report(evidence)
        user_prompt = "EVIDENCE:\n" + json.dumps(evidence, default=str)[:60000]

        client = oai.OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
        )
        try:
            resp = client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                response_format={"type": "json_object"},
                timeout=90,
            )
            content = resp.choices[0].message.content
            parsed = json.loads(content)
            return {**skeleton, **parsed}
        except oai.AuthenticationError as exc:
            raise RuntimeError(f"OpenRouter authentication failed: {exc}") from exc
        except oai.RateLimitError as exc:
            raise RuntimeError(f"OpenRouter rate limit exceeded: {exc}") from exc
        except Exception as exc:
            raise RuntimeError(f"OpenRouter provider call failed: {exc}") from exc


class ClaudeProvider(BaseAIProvider):
    """Calls the Anthropic Claude API."""
    name = "claude"
    is_rule_based = False

    def __init__(self, api_key: str, model: str, base_url: str | None = None):
        self.api_key = api_key
        self.model = model or "claude-3-5-sonnet-20241022"
        self.base_url = base_url  # optional override for Anthropic-compatible proxies

    def generate_report(self, evidence: dict[str, Any]) -> dict[str, Any]:
        try:
            import anthropic
        except ImportError:
            raise RuntimeError(
                "anthropic package is not installed. Run: pip install anthropic>=0.30.0"
            )

        skeleton = RuleBasedProvider().generate_report(evidence)
        user_prompt = (
            "EVIDENCE:\n" + json.dumps(evidence, default=str)[:60000]
            + "\n\nReturn your analysis as a valid JSON object only."
        )

        kwargs: dict[str, Any] = {"api_key": self.api_key}
        if self.base_url:
            kwargs["base_url"] = self.base_url

        client = anthropic.Anthropic(**kwargs)
        try:
            msg = client.messages.create(
                model=self.model,
                max_tokens=4096,
                system=SYSTEM_PROMPT + " You MUST return only valid JSON.",
                messages=[{"role": "user", "content": user_prompt}],
                timeout=90,
            )
            # Extract the text block
            raw = msg.content[0].text if msg.content else ""
            # Claude may return JSON wrapped in markdown fences
            raw = raw.strip()
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            parsed = json.loads(raw.strip())
            return {**skeleton, **parsed}
        except anthropic.AuthenticationError as exc:
            raise RuntimeError(f"Anthropic authentication failed: {exc}") from exc
        except anthropic.RateLimitError as exc:
            raise RuntimeError(f"Anthropic rate limit exceeded: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Claude returned non-JSON response: {exc}") from exc
        except Exception as exc:
            raise RuntimeError(f"Claude provider call failed: {exc}") from exc


def get_ai_provider() -> BaseAIProvider:
    """Select the AI provider based on AI_PROVIDER setting."""
    provider = settings.AI_PROVIDER.lower()
    api_key = settings.AI_API_KEY
    model = settings.AI_MODEL
    base_url = settings.AI_BASE_URL or None

    if provider == "openai" and api_key:
        return OpenAIProvider(api_key, model, base_url)
    if provider == "openrouter" and api_key:
        return OpenRouterProvider(api_key, model, base_url)
    if provider == "claude" and api_key:
        return ClaudeProvider(api_key, model, base_url)
    return RuleBasedProvider()


# ── Report generation ──────────────────────────────────────────────────────────

async def generate_report(
    db: AsyncSession,
    org_id: str,
    data: ReportGenerateRequest,
    actor_id: str,
    actor_type: str,
    ip: str | None = None,
) -> AIReport:
    evidence: dict[str, Any] = {"events": [], "incidents": [], "indicators": [], "findings": []}

    # Gather evidence from linked investigation or incident
    if data.investigation_id:
        from app.models.detective import (
            Investigation, InvestigationFinding, CallbackEvent,
        )
        result = await db.execute(
            select(Investigation).where(
                Investigation.id == data.investigation_id,
                Investigation.organisation_id == org_id,
            )
        )
        inv = result.scalar_one_or_none()
        if not inv:
            raise NotFoundError("Investigation not found.")
        if inv.incident_id:
            data.incident_id = inv.incident_id

        result = await db.execute(
            select(InvestigationFinding).where(
                InvestigationFinding.investigation_id == inv.id
            )
        )
        evidence["findings"] = [
            {"id": f.id, "title": f.title, "type": f.finding_type,
             "description": f.description, "confidence": f.confidence}
            for f in result.scalars().all()
        ]

        result = await db.execute(
            select(CallbackEvent).where(CallbackEvent.investigation_id == inv.id)
        )
        evidence["callbacks"] = [
            {"id": c.id, "observed_source_ip": c.observed_source_ip}
            for c in result.scalars().all()
        ]

    if data.incident_id:
        from app.models.sentinel import Incident, SecurityEvent
        result = await db.execute(
            select(Incident).where(
                Incident.id == data.incident_id, Incident.organisation_id == org_id
            )
        )
        inc = result.scalar_one_or_none()
        if not inc:
            raise NotFoundError("Incident not found.")
        evidence["incidents"] = [{
            "id": inc.id, "title": inc.title, "severity": inc.severity,
            "status": inc.status, "source_ips": inc.source_ips,
        }]
        result = await db.execute(
            select(SecurityEvent).where(
                SecurityEvent.incident_id == inc.id,
                SecurityEvent.organisation_id == org_id,
            )
        )
        evidence["events"] = [
            {"id": e.id, "event_type": e.event_type, "source_ip": e.source_ip,
             "destination": e.destination, "severity": e.severity,
             "risk_score": e.risk_score}
            for e in result.scalars().all()
        ]

        # Indicators from source IPs
        from app.models.trace import ThreatIndicator
        ips = inc.source_ips or []
        if ips:
            result = await db.execute(
                select(ThreatIndicator).where(
                    ThreatIndicator.organisation_id == org_id,
                    ThreatIndicator.indicator_type == "ip",
                    ThreatIndicator.value.in_(ips),
                )
            )
            evidence["indicators"] = [
                {"indicator_type": i.indicator_type, "value": i.value,
                 "risk_score": i.risk_score}
                for i in result.scalars().all()
            ]

    if not evidence["events"] and not evidence["findings"] and not evidence.get("callbacks"):
        raise ValidationError(
            "No evidence available to generate a report. Link an incident or investigation "
            "containing events or findings first."
        )

    provider = get_ai_provider()
    try:
        report_data = provider.generate_report(evidence)
        generation_error = None
    except Exception as exc:
        report_data = RuleBasedProvider().generate_report(evidence)
        generation_error = str(exc)

    report = AIReport(
        organisation_id=org_id,
        investigation_id=data.investigation_id,
        incident_id=data.incident_id,
        report_type=data.report_type,
        provider=provider.name,
        model=settings.AI_MODEL if provider.name == "openai" else None,
        is_rule_based=provider.is_rule_based,
        executive_summary=report_data.get("executive_summary"),
        incident_overview=report_data.get("incident_overview"),
        observed_activity=report_data.get("observed_activity", []),
        relevant_indicators=report_data.get("relevant_indicators", []),
        possible_techniques=report_data.get("possible_techniques", []),
        mitre_mappings=report_data.get("mitre_mappings", []),
        evidence_references=report_data.get("evidence_references", []),
        confidence=report_data.get("confidence", 0.0),
        alternative_explanations=report_data.get("alternative_explanations", []),
        unknowns=report_data.get("unknowns", []),
        recommended_actions=report_data.get("recommended_actions", []),
        full_report={"evidence_summary_counts": {k: len(v) for k, v in evidence.items()}},
        generation_error=generation_error,
    )
    db.add(report)
    await db.flush()

    await audit(db, "intelligence.report_generated", actor_type=actor_type, actor_id=actor_id,
                organisation_id=org_id, target_type="ai_report", target_id=report.id,
                context={"provider": provider.name, "report_type": data.report_type},
                ip_address=ip)
    return report


async def list_reports(
    db: AsyncSession, org_id: str, offset: int = 0, limit: int = 20,
) -> tuple[list[AIReport], int]:
    q = select(AIReport).where(AIReport.organisation_id == org_id)
    q = q.order_by(AIReport.created_at.desc())
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    result = await db.execute(q.offset(offset).limit(limit))
    return list(result.scalars().all()), total


async def get_report(db: AsyncSession, org_id: str, report_id: str) -> AIReport:
    result = await db.execute(
        select(AIReport).where(
            AIReport.id == report_id, AIReport.organisation_id == org_id
        )
    )
    r = result.scalar_one_or_none()
    if not r:
        raise NotFoundError("Report not found.")
    return r
