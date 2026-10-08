"""Generador de eventos de timeline sintéticos para la vista de ejemplo."""

import random
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

USERS = ["alice", "bob", "svc_backup", "Administrator"]
TEMP_EXTS = ["tmp", "log", "dat", "zip", "ps1", "dll", "exe"]
SYSTEM_FILES = [
    r"C:\Windows\System32\kernel32.dll",
    r"C:\Windows\System32\ntdll.dll",
    r"C:\Windows\System32\svchost.exe",
    r"C:\Windows\System32\drivers\etc\hosts",
    r"C:\Windows\System32\config\SOFTWARE",
]
EXECUTABLES = ["CHROME.EXE", "OUTLOOK.EXE", "POWERSHELL.EXE", "CMD.EXE", "EXPLORER.EXE", "RUNDLL32.EXE"]
EVTX_EVENTS = [
    ("Security", 4624, "logon"),
    ("Security", 4625, "logon_failed"),
    ("Security", 4688, "process_created"),
    ("Security", 4720, "user_created"),
    ("System", 7045, "service_installed"),
    ("Microsoft-Windows-PowerShell/Operational", 4104, "script_block"),
]
REGISTRY_KEYS = [
    r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Run",
    r"HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\RecentDocs",
    r"HKLM\SYSTEM\CurrentControlSet\Services",
    r"HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\UserAssist",
]

# Pequeña "historia" sospechosa para que las búsquedas tengan algo que encontrar.
SUSPICIOUS_BINARY = r"C:\Users\Public\update.exe"


def _sha256(rng: random.Random) -> str:
    return f"{rng.getrandbits(256):064x}"


def _event(rng: random.Random, ts: datetime) -> dict[str, Any]:
    roll = rng.random()
    if roll < 0.6:
        user = rng.choice(USERS)
        if rng.random() < 0.3:
            artifact = rng.choice(SYSTEM_FILES)
        else:
            name = f"{rng.getrandbits(32):08x}.{rng.choice(TEMP_EXTS)}"
            artifact = rf"C:\Users\{user}\AppData\Local\Temp\{name}"
        return {
            "source": "MFT",
            "action": rng.choice(["created", "modified", "accessed", "mft_changed", "deleted"]),
            "artifact": artifact,
            "size": rng.randint(128, 50_000_000),
            "sha256": _sha256(rng),
            "timestamp": ts,
        }
    if roll < 0.8:
        channel, event_id, action = rng.choice(EVTX_EVENTS)
        return {
            "source": "EVTX",
            "action": action,
            "artifact": f"{channel}/{event_id} user={rng.choice(USERS)} "
            f"src=10.0.{rng.randint(0, 20)}.{rng.randint(1, 254)}",
            "size": None,
            "sha256": None,
            "timestamp": ts,
        }
    if roll < 0.9:
        exe = rng.choice(EXECUTABLES)
        return {
            "source": "Prefetch",
            "action": "executed",
            "artifact": rf"C:\Windows\Prefetch\{exe}-{rng.getrandbits(32):08X}.pf",
            "size": rng.randint(5_000, 200_000),
            "sha256": None,
            "timestamp": ts,
        }
    return {
        "source": "Registry",
        "action": rng.choice(["key_created", "value_set", "key_deleted"]),
        "artifact": rng.choice(REGISTRY_KEYS),
        "size": None,
        "sha256": None,
        "timestamp": ts,
    }


def _suspicious_story(rng: random.Random, start: datetime) -> list[dict[str, Any]]:
    sha = _sha256(rng)
    t = start
    steps: list[dict[str, Any]] = []
    for source, action, artifact, size, digest in [
        ("EVTX", "logon", "Security/4624 user=svc_backup src=10.0.13.37", None, None),
        ("MFT", "created", SUSPICIOUS_BINARY, 482_304, sha),
        ("Prefetch", "executed", r"C:\Windows\Prefetch\UPDATE.EXE-1A2B3C4D.pf", 18_432, None),
        ("Registry", "value_set", r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Run", None, None),
        ("EVTX", "service_installed", "System/7045 user=svc_backup src=10.0.13.37", None, None),
    ]:
        t += timedelta(seconds=rng.randint(5, 90))
        steps.append(
            {"source": source, "action": action, "artifact": artifact, "size": size, "sha256": digest, "timestamp": t}
        )
    return steps


def generate_timeline(job_id: uuid.UUID, count: int, days: int = 7) -> Iterator[dict[str, Any]]:
    """Genera `count` eventos (más una secuencia sospechosa) en los últimos `days` días, en UTC.

    Es determinista por job: el mismo `job_id` produce los mismos datos.
    """
    rng = random.Random(job_id.int)
    end = datetime.now(UTC)
    window = days * 86_400
    for _ in range(count):
        yield _event(rng, end - timedelta(seconds=rng.uniform(0, window)))
    yield from _suspicious_story(rng, end - timedelta(seconds=rng.uniform(window / 4, window / 2)))
