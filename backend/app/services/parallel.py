"""PARALLEL service: file submission, static analysis, job lifecycle."""
from __future__ import annotations

import hashlib
import math
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.config import settings
from app.core.exceptions import NotFoundError, ValidationError
from app.models.parallel import AnalysisJob, AnalysisReport, SubmittedFile
from app.schemas.parallel import AnalysisJobCreate


# ── File storage ───────────────────────────────────────────────────────────────

def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _md5(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def _entropy(data: bytes) -> float:
    if not data:
        return 0.0
    freq: dict[int, int] = {}
    for b in data:
        freq[b] = freq.get(b, 0) + 1
    total = len(data)
    return -sum((c / total) * math.log2(c / total) for c in freq.values())


def _extract_strings(data: bytes, min_length: int = 6) -> list[str]:
    pattern = rb"[\x20-\x7e]{" + str(min_length).encode() + rb",}"
    return [m.decode("ascii", errors="ignore") for m in re.findall(pattern, data)][:200]


def _extract_urls(strings: list[str]) -> list[str]:
    url_re = re.compile(r"https?://[^\s\"'<>]{6,}")
    return list({m for s in strings for m in url_re.findall(s)})[:50]


def _extract_ips(strings: list[str]) -> list[str]:
    ip_re = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
    return list({m for s in strings for m in ip_re.findall(s)})[:50]


def _extract_emails(strings: list[str]) -> list[str]:
    email_re = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
    return list({m for s in strings for m in email_re.findall(s)})[:50]


def _guess_file_type(data: bytes, extension: str | None) -> str:
    magic = {
        b"MZ": "PE Executable (Windows)",
        b"\x7fELF": "ELF Executable (Linux)",
        b"%PDF": "PDF Document",
        b"PK\x03\x04": "ZIP Archive",
        b"\x1f\x8b": "GZIP Archive",
        b"\xff\xd8\xff": "JPEG Image",
        b"\x89PNG": "PNG Image",
        b"GIF8": "GIF Image",
        b"\xd0\xcf\x11\xe0": "Microsoft Office (OLE)",
    }
    for sig, label in magic.items():
        if data[:len(sig)] == sig:
            return label
    if extension:
        ext_map = {
            "py": "Python Script", "js": "JavaScript",
            "sh": "Shell Script", "bat": "Windows Batch Script",
            "ps1": "PowerShell Script", "txt": "Plain Text",
            "csv": "CSV Data", "xml": "XML Document",
            "json": "JSON Document", "html": "HTML Document",
        }
        return ext_map.get(extension.lower().lstrip("."), f"Unknown ({extension})")
    return "Unknown"


def _verdict(entropy: float, strings: list[str], file_type: str) -> tuple[str, float]:
    score = 0.0
    indicators = []

    if entropy > 7.0:
        score += 0.4
        indicators.append("high_entropy")
    if any(s in file_type for s in ["Executable", "Script", "PowerShell"]):
        score += 0.2
    suspicious_strings = ["cmd.exe", "powershell", "base64", "eval(", "exec(", "shellcode",
                           "CreateRemoteThread", "VirtualAlloc", "wget ", "curl "]
    for ss in suspicious_strings:
        if any(ss.lower() in s.lower() for s in strings):
            score += 0.15
            break

    if score >= 0.7:
        return "malicious", min(score, 1.0)
    elif score >= 0.4:
        return "suspicious", score
    else:
        return "clean", score


# ── Service ────────────────────────────────────────────────────────────────────

async def submit_file(
    db: AsyncSession,
    org_id: str,
    filename: str,
    content: bytes,
    actor_id: str,
    actor_type: str,
    app_id: str | None = None,
    investigation_id: str | None = None,
    incident_id: str | None = None,
    upload_ip: str | None = None,
) -> SubmittedFile:
    # Validate size
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(content) > max_bytes:
        raise ValidationError(f"File exceeds maximum size of {settings.MAX_UPLOAD_SIZE_MB} MB.")

    extension = Path(filename).suffix.lstrip(".").lower()
    if extension and extension not in settings.allowed_extensions_set:
        raise ValidationError(f"File type '.{extension}' is not permitted for analysis.")

    sha = _sha256(content)
    md = _md5(content)

    upload_dir = Path(settings.UPLOAD_DIR) / "files" / org_id
    upload_dir.mkdir(parents=True, exist_ok=True)
    stored = str(upload_dir / sha)
    if not os.path.exists(stored):
        with open(stored, "wb") as f:
            f.write(content)

    file_obj = SubmittedFile(
        organisation_id=org_id,
        application_id=app_id,
        original_filename=filename,
        stored_filename=stored,
        file_size=len(content),
        sha256=sha,
        md5=md,
        file_extension=extension or None,
        upload_ip=upload_ip,
        investigation_id=investigation_id,
        incident_id=incident_id,
    )
    db.add(file_obj)
    await db.flush()

    await audit(db, "parallel.file_submitted", actor_type=actor_type, actor_id=actor_id,
                organisation_id=org_id, target_type="submitted_file", target_id=file_obj.id,
                context={"filename": filename, "sha256": sha, "size": len(content)},
                ip_address=upload_ip)
    return file_obj


async def create_analysis_job(
    db: AsyncSession,
    org_id: str,
    data: AnalysisJobCreate,
    actor_id: str,
    actor_type: str,
) -> AnalysisJob:
    result = await db.execute(
        select(SubmittedFile).where(
            SubmittedFile.id == data.file_id, SubmittedFile.organisation_id == org_id
        )
    )
    if not result.scalar_one_or_none():
        raise NotFoundError("File not found.")

    if data.analysis_type == "dynamic":
        # Dynamic analysis requires a Virtax sandbox VM.
        # Without a live Virtax cluster this job is queued but cannot execute.
        from app.modules.nerve.provider import get_provider
        infra = get_provider()
        provider = "virtax_sandbox" if not infra.is_simulated else "mock_sandbox"
        is_simulated = infra.is_simulated
    else:
        provider = "static_engine"
        is_simulated = False

    job = AnalysisJob(
        organisation_id=org_id,
        file_id=data.file_id,
        analysis_type=data.analysis_type,
        status="pending",
        provider=provider,
        is_simulated=is_simulated,
    )
    db.add(job)
    await db.flush()

    # Run static analysis immediately (async workers handle dynamic)
    if data.analysis_type in ("static", "combined"):
        await _run_static_analysis(db, org_id, job)

    await audit(db, "parallel.job_created", actor_type=actor_type, actor_id=actor_id,
                organisation_id=org_id, target_type="analysis_job", target_id=job.id,
                context={"file_id": data.file_id, "analysis_type": data.analysis_type})
    return job


async def _run_static_analysis(
    db: AsyncSession, org_id: str, job: AnalysisJob
) -> None:
    job.status = "running"
    job.started_at = datetime.now(timezone.utc)
    await db.flush()

    result = await db.execute(
        select(SubmittedFile).where(SubmittedFile.id == job.file_id)
    )
    file_obj = result.scalar_one_or_none()
    if not file_obj:
        job.status = "failed"
        job.error = "File record not found."
        await db.flush()
        return

    try:
        with open(file_obj.stored_filename, "rb") as f:
            content = f.read()
    except Exception as e:
        job.status = "failed"
        job.error = str(e)
        await db.flush()
        return

    strings = _extract_strings(content)
    urls = _extract_urls(strings)
    ips = _extract_ips(strings)
    emails = _extract_emails(strings)
    entropy = _entropy(content)
    file_type = _guess_file_type(content, file_obj.file_extension)
    is_packed = entropy > 7.2
    verdict_str, risk_score = _verdict(entropy, strings, file_type)

    indicators = []
    if entropy > 7.0:
        indicators.append({"type": "high_entropy", "value": round(entropy, 3)})
    for url in urls[:10]:
        indicators.append({"type": "embedded_url", "value": url})
    for ip in ips[:10]:
        indicators.append({"type": "embedded_ip", "value": ip})

    report = AnalysisReport(
        organisation_id=org_id,
        job_id=job.id,
        file_id=job.file_id,
        analysis_type=job.analysis_type,
        is_simulated=False,
        file_type=file_type,
        strings_extracted=strings[:100],
        imports=[],
        exports=[],
        embedded_urls=urls,
        embedded_ips=ips,
        embedded_emails=emails,
        entropy=round(entropy, 4),
        is_packed=is_packed,
        pe_info={},
        verdict=verdict_str,
        risk_score=round(risk_score, 3),
        indicators=indicators,
        mitre_techniques=[],
        summary=(
            f"Static analysis of {file_type} ({file_obj.file_size} bytes). "
            f"Entropy: {entropy:.2f}. Verdict: {verdict_str.upper()}."
        ),
        raw_results={"strings_count": len(strings), "entropy": entropy},
    )
    db.add(report)
    await db.flush()

    job.status = "completed"
    job.completed_at = datetime.now(timezone.utc)
    job.report_id = report.id
    await db.flush()

    # Publish real-time update
    from app.core.events import publish
    await publish(org_id, "analysis_job.completed", {
        "job_id": job.id,
        "file_id": job.file_id,
        "status": "completed",
        "verdict": report.verdict,
        "risk_score": report.risk_score,
        "report_id": report.id,
    })


async def get_job(db: AsyncSession, org_id: str, job_id: str) -> AnalysisJob:
    result = await db.execute(
        select(AnalysisJob).where(
            AnalysisJob.id == job_id, AnalysisJob.organisation_id == org_id
        )
    )
    j = result.scalar_one_or_none()
    if not j:
        raise NotFoundError("Analysis job not found.")
    return j


async def list_jobs(
    db: AsyncSession, org_id: str, offset: int = 0, limit: int = 20,
    status: str | None = None,
) -> tuple[list[AnalysisJob], int]:
    q = select(AnalysisJob).where(AnalysisJob.organisation_id == org_id)
    if status:
        q = q.where(AnalysisJob.status == status)
    q = q.order_by(AnalysisJob.created_at.desc())
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    result = await db.execute(q.offset(offset).limit(limit))
    return list(result.scalars().all()), total


async def get_report(db: AsyncSession, org_id: str, report_id: str) -> AnalysisReport:
    result = await db.execute(
        select(AnalysisReport).where(
            AnalysisReport.id == report_id, AnalysisReport.organisation_id == org_id
        )
    )
    r = result.scalar_one_or_none()
    if not r:
        raise NotFoundError("Analysis report not found.")
    return r


async def get_file(db: AsyncSession, org_id: str, file_id: str) -> SubmittedFile:
    result = await db.execute(
        select(SubmittedFile).where(
            SubmittedFile.id == file_id, SubmittedFile.organisation_id == org_id
        )
    )
    f = result.scalar_one_or_none()
    if not f:
        raise NotFoundError("File not found.")
    return f
