"""Deep Agents FilesystemBackend workspace, AGENTS.md memory, and SKILL.md sync."""

from __future__ import annotations

import os
import shutil
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Any

from backend.domain import ROOT

SKILLS_SRC = ROOT / "agent" / "skills"

DEFAULT_MEMORY_MD = """# RebookGuard Personal Travel Memory

> 이 파일은 Deep Agents(`MemoryMiddleware`)가 매 판단 시 자동으로 읽고,
> 사용자가 제안을 거절하며 남긴 자연어 사유를 스스로 학습해 업데이트하는 장기 메모리입니다.

## 기본 여행 성향
- 무료 취소 기간과 최종 결제 총액(세금·현장 필수비 포함)이 명확할 때만 갈아타기를 제안한다.
- 불필요한 중복 알림이나 조건 미달 특가는 조용히 침묵(`SILENCE`)한다.

## 거절 이력에서 학습한 개인 금기 사항
- (아직 거절 사유로 학습된 추가 금기 규칙이 없습니다. 제안 거절 시 사유를 입력하면 에이전트가 여기에 자동 기록합니다.)
"""


def workspace_root(custom_root: Path | None = None) -> Path:
    if custom_root is not None:
        root = Path(custom_root)
    else:
        env = os.getenv("REBOOK_WORKSPACE", "").strip()
        if env:
            root = Path(env)
        elif os.getenv("REBOOK_JUDGE") == "1":
            root = ROOT / "local" / "judge_workspace"
        else:
            root = ROOT / "local" / "agent_workspace"
    ensure_workspace(root)
    return root


_workspace_lock = Lock()


def ensure_workspace(root: Path) -> Path:
    with _workspace_lock:
        return _initialize_workspace(root)


def _initialize_workspace(root: Path) -> Path:
    for rel in ("memory", "skills", "trips", "inbox", "briefings", "drafts"):
        (root / rel).mkdir(parents=True, exist_ok=True)
    mem_path = root / "memory" / "AGENTS.md"
    if not mem_path.is_file():
        mem_path.write_text(DEFAULT_MEMORY_MD, encoding="utf-8")
    if SKILLS_SRC.is_dir():
        for skill_dir in SKILLS_SRC.iterdir():
            if skill_dir.is_dir():
                dst = root / "skills" / skill_dir.name
                dst.mkdir(parents=True, exist_ok=True)
                for src_file in skill_dir.glob("*"):
                    if src_file.is_file():
                        target = dst / src_file.name
                        if not target.exists() or target.read_bytes() != src_file.read_bytes():
                            shutil.copy2(src_file, target)
    return root


def memory_path(custom_root: Path | None = None) -> Path:
    return workspace_root(custom_root) / "memory" / "AGENTS.md"


def read_memory(custom_root: Path | None = None) -> str:
    return memory_path(custom_root).read_text(encoding="utf-8")


def write_memory(content: str, custom_root: Path | None = None) -> str:
    cleaned = content.strip() + "\n"
    memory_path(custom_root).write_text(cleaned, encoding="utf-8")
    return cleaned


def reset_memory(custom_root: Path | None = None) -> str:
    return write_memory(DEFAULT_MEMORY_MD, custom_root)


def append_memory_rule(rule: str, *, source: str = "사용자 거절 피드백", custom_root: Path | None = None) -> str:
    """Append a learned preference/deal-breaker rule cleanly to AGENTS.md."""
    rule = rule.strip()
    if not rule:
        return read_memory(custom_root)
    current = read_memory(custom_root)
    placeholder = "- (아직 거절 사유로 학습된 추가 금기 규칙이 없습니다. 제안 거절 시 사유를 입력하면 에이전트가 여기에 자동 기록합니다.)"
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    bullet = f"- [{stamp} · {source}] {rule}"
    if rule in current:
        return current
    if placeholder in current:
        updated = current.replace(placeholder, bullet)
    else:
        updated = current.rstrip() + "\n" + bullet + "\n"
    return write_memory(updated, custom_root)


def learned_rules(custom_root: Path | None = None) -> list[str]:
    """Return learned user deal-breaker rules stored in AGENTS.md."""
    text = read_memory(custom_root)
    marker = "## 거절 이력에서 학습한 개인 금기 사항"
    if marker not in text:
        return []
    section = text.split(marker, 1)[1]
    rules: list[str] = []
    for line in section.splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            break
        if stripped.startswith("- ") and "아직 거절 사유로 학습된" not in stripped:
            rules.append(stripped[2:].strip())
    return rules


def sync_review_files(
    booking: dict[str, Any],
    offer: dict[str, Any],
    event_id: str = "latest",
    custom_root: Path | None = None,
) -> dict[str, str]:
    """Materialize booking and incoming offer into workspace markdown files for Deep Agents."""
    root = workspace_root(custom_root)
    bid = str(booking.get("id", "booking")).replace("/", "_")
    eid = str(event_id or "latest").replace("/", "_")
    trip_file = root / "trips" / f"{bid}.md"
    inbox_file = root / "inbox" / f"{eid}.md"

    trip_file.write_text(
        f"# Confirmed Booking: {booking.get('title')} ({bid})\n"
        f"- Platform: {booking.get('platform')}\n"
        f"- Room: {booking.get('room')}\n"
        f"- Dates: {booking.get('start')} ~ {booking.get('end')} ({booking.get('guests')} guests)\n"
        f"- Total (KRW): {booking.get('total')}\n"
        f"- Free cancel until: {booking.get('until')} (penalty after: {booking.get('penalty')})\n\n"
        f"## Source Document\n{booking.get('source', '')}\n",
        encoding="utf-8",
    )
    inbox_file.write_text(
        f"# Incoming Offer Event: {eid}\n"
        f"- Title: {offer.get('title')}\n"
        f"- Platform: {offer.get('platform')}\n"
        f"- Room: {offer.get('room')}\n"
        f"- Dates: {offer.get('start')} ~ {offer.get('end')} ({offer.get('guests')} guests)\n"
        f"- Listed Total (KRW): {offer.get('total')}\n\n"
        f"## Raw Source\n{offer.get('source', '')}\n",
        encoding="utf-8",
    )
    return {
        "tripPath": f"/trips/{bid}.md",
        "inboxPath": f"/inbox/{eid}.md",
        "memoryPath": "/memory/AGENTS.md",
        "skillPath": "/skills/ota-terms-audit/SKILL.md",
    }


def save_briefing(event_id: str, title: str, body: str, custom_root: Path | None = None) -> str:
    root = workspace_root(custom_root)
    eid = str(event_id or "latest").replace("/", "_")
    path = root / "briefings" / f"{eid}.md"
    path.write_text(f"# {title}\n\n{body.strip()}\n", encoding="utf-8")
    return f"/briefings/{eid}.md"


def make_backend(custom_root: Path | None = None):
    from deepagents.backends import FilesystemBackend

    root = workspace_root(custom_root)
    return FilesystemBackend(root_dir=root, virtual_mode=True)
