from __future__ import annotations

MAX_DESCRIPTION_LENGTH = 5000


def build_ticket_prompt(
    ticket_name: str,
    ticket_gid: str,
    ticket_url: str,
    priority: str | None = None,
    description: str | None = None,
    comments_summary: str | None = None,
    extra_instructions: str | None = None,
    dispute_context: str | None = None,
    reapproach_context: str | None = None,
) -> str:
    parts: list[str] = []
    parts.append("In a sub-agent, work on the following ticket:")
    parts.append("")
    parts.append(f"TICKET: {ticket_name}")
    parts.append(f"GID: {ticket_gid}")
    parts.append(f"URL: {ticket_url}")

    if priority:
        parts.append(f"PRIORITY: {priority}")

    if dispute_context:
        parts.append("")
        parts.append("DISPUTE CONTEXT:")
        parts.append(dispute_context)

    if reapproach_context:
        parts.append("")
        parts.append("RE-APPROACH CONTEXT:")
        parts.append(reapproach_context)

    if description:
        parts.append("")
        parts.append("DESCRIPTION:")
        if len(description) > MAX_DESCRIPTION_LENGTH:
            parts.append(description[:MAX_DESCRIPTION_LENGTH] + "\n[truncated]")
        else:
            parts.append(description)

    if comments_summary:
        parts.append("")
        parts.append("CONTEXT:")
        parts.append(comments_summary)

    parts.append("")
    parts.append("INSTRUCTIONS:")
    parts.append(
        "- Follow the claude-bootstrap pipeline: "
        "Spec → Tests → Fail → Implement → Pass → Review → Security → PR"
    )
    parts.append("- Post a ticket comment at every pipeline stage transition")
    parts.append("- When complete, post a final ticket comment with PR URL")
    parts.append("- End your session output with exactly: READY FOR NEW TASKS")
    parts.append(
        "- If you are blocked at any point, post your specific question "
        "as a ticket comment and still end with: READY FOR NEW TASKS"
    )

    if extra_instructions:
        parts.append(f"- {extra_instructions}")

    return "\n".join(parts)
