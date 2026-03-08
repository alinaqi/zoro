from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx

from core.providers.base import Ticket, TicketCategory, TicketComment, TicketDetail

BASE_URL = "https://api.github.com"


class GitHubProvider:
    def __init__(self, settings: dict[str, str]) -> None:
        self._token = settings["token"]
        self._username = settings["username"]

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/vnd.github+json",
        }

    @staticmethod
    def _parse_ticket_id(ticket_id: str) -> tuple[str, str, int]:
        repo_part, number_str = ticket_id.rsplit("#", 1)
        owner, repo = repo_part.split("/", 1)
        return owner, repo, int(number_str)

    @staticmethod
    def _make_ticket_id(repo_slug: str, number: int) -> str:
        return f"{repo_slug}#{number}"

    async def _fetch_issues(self, repo_slug: str) -> list[dict[str, Any]]:
        owner, repo = repo_slug.split("/", 1)
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{BASE_URL}/repos/{owner}/{repo}/issues",
                headers=self._headers(),
                params={"state": "open", "per_page": 100},
            )
            if resp.status_code == 401:
                raise PermissionError("401 Unauthorized")
            if resp.status_code == 404:
                raise LookupError(f"404 Not Found: repo {repo_slug}")
            resp.raise_for_status()
            # Filter out pull requests (they also appear in /issues)
            return [i for i in resp.json() if "pull_request" not in i]

    async def _get_subscribed_issues(self, repo_slug: str) -> set[int]:
        """Get issue numbers the user is subscribed to (non-assignee watching)."""
        owner, repo = repo_slug.split("/", 1)
        subscribed: set[int] = set()
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{BASE_URL}/repos/{owner}/{repo}/issues",
                headers=self._headers(),
                params={"state": "open", "per_page": 100, "filter": "subscribed"},
            )
            if resp.status_code == 200:
                for issue in resp.json():
                    if "pull_request" not in issue:
                        subscribed.add(issue["number"])
        return subscribed

    async def _fetch_issue(self, ticket_id: str) -> dict[str, Any]:
        owner, repo, number = self._parse_ticket_id(ticket_id)
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{BASE_URL}/repos/{owner}/{repo}/issues/{number}",
                headers=self._headers(),
            )
            if resp.status_code == 404:
                raise LookupError(f"404 Not Found: {ticket_id}")
            resp.raise_for_status()
            return resp.json()

    async def _fetch_comments(self, ticket_id: str) -> list[dict[str, Any]]:
        owner, repo, number = self._parse_ticket_id(ticket_id)
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{BASE_URL}/repos/{owner}/{repo}/issues/{number}/comments",
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()

    async def _post_issue_comment(self, owner: str, repo: str, number: int, body: str) -> None:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{BASE_URL}/repos/{owner}/{repo}/issues/{number}/comments",
                headers=self._headers(),
                json={"body": body},
            )
            resp.raise_for_status()

    def _categorize(self, issue: dict[str, Any], subscribed_numbers: set[int]) -> TicketCategory:
        assignee = issue.get("assignee")
        if assignee and assignee.get("login") == self._username:
            return TicketCategory.MINE
        if issue.get("number") in subscribed_numbers:
            return TicketCategory.WATCHED
        if assignee is None:
            return TicketCategory.WAITING
        return TicketCategory.WATCHED

    async def poll(self, repo_slugs: list[str]) -> list[Ticket]:
        tickets: list[Ticket] = []
        for slug in repo_slugs:
            issues = await self._fetch_issues(slug)
            subscribed = await self._get_subscribed_issues(slug)
            for issue in issues:
                category = self._categorize(issue, subscribed)
                tickets.append(Ticket(
                    id=self._make_ticket_id(slug, issue["number"]),
                    name=issue["title"],
                    category=category,
                    project_id=slug,
                    assignee=issue.get("assignee", {}).get("login") if issue.get("assignee") else None,
                    url=issue["html_url"],
                ))
        return tickets

    async def read_ticket(self, ticket_id: str) -> TicketDetail:
        issue = await self._fetch_issue(ticket_id)
        raw_comments = await self._fetch_comments(ticket_id)
        comments: list[TicketComment] = []
        for c in raw_comments:
            created_at_str = c.get("created_at", "")
            try:
                created_at = datetime.fromisoformat(created_at_str.replace("Z", "+00:00"))
            except (ValueError, AttributeError):
                created_at = datetime.now(timezone.utc)
            comments.append(TicketComment(
                author=c.get("user", {}).get("login", "Unknown"),
                text=c.get("body", ""),
                created_at=created_at,
                is_bot=c.get("user", {}).get("type", "") == "Bot",
            ))
        owner, repo, number = self._parse_ticket_id(ticket_id)
        repo_slug = f"{owner}/{repo}"
        return TicketDetail(
            id=ticket_id,
            name=issue.get("title", ""),
            category=TicketCategory.MINE,  # detail lookup doesn't need category
            project_id=repo_slug,
            assignee=issue.get("assignee", {}).get("login") if issue.get("assignee") else None,
            url=issue.get("html_url", ""),
            description=issue.get("body", "") or "",
            comments=comments,
        )

    async def post_comment(self, ticket_id: str, message: str) -> None:
        owner, repo, number = self._parse_ticket_id(ticket_id)
        await self._post_issue_comment(owner, repo, number, message)

    async def get_assignee(self, ticket_id: str) -> str | None:
        issue = await self._fetch_issue(ticket_id)
        assignee = issue.get("assignee")
        return assignee.get("login") if assignee else None
