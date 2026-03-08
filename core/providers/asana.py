from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import httpx

from core.providers.base import Ticket, TicketCategory, TicketComment, TicketDetail

BASE_URL = "https://app.asana.com/api/1.0"


class AsanaProvider:
    def __init__(self, settings: dict[str, str]) -> None:
        self._token = settings["personal_access_token"]
        self._user_gid = settings["my_user_gid"]
        self._workspace_gid = settings.get("workspace_gid", "")

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token}"}

    async def _fetch_tasks(self, project_gids: list[str]) -> list[dict[str, Any]]:
        tasks: list[dict[str, Any]] = []
        async with httpx.AsyncClient() as client:
            for gid in project_gids:
                resp = await client.get(
                    f"{BASE_URL}/projects/{gid}/tasks",
                    headers=self._headers(),
                    params={
                        "opt_fields": "name,assignee,assignee.gid,followers,followers.gid,"
                        "permalink_url,memberships.project.gid",
                        "completed_since": "now",
                    },
                )
                if resp.status_code == 401:
                    raise PermissionError("401 Unauthorized")
                if resp.status_code == 404:
                    raise LookupError(f"404 Not Found: project {gid}")
                resp.raise_for_status()
                tasks.extend(resp.json().get("data", []))
        return tasks

    async def _fetch_task(self, task_gid: str) -> dict[str, Any]:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{BASE_URL}/tasks/{task_gid}",
                headers=self._headers(),
                params={"opt_fields": "name,assignee,assignee.gid,followers,followers.gid,"
                        "permalink_url,memberships.project.gid,notes"},
            )
            if resp.status_code == 401:
                raise PermissionError("401 Unauthorized")
            if resp.status_code == 404:
                raise LookupError(f"404 Not Found: task {task_gid}")
            resp.raise_for_status()
            return resp.json().get("data", {})

    async def _fetch_stories(self, task_gid: str) -> list[dict[str, Any]]:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{BASE_URL}/tasks/{task_gid}/stories",
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json().get("data", [])

    async def _post_story(self, task_gid: str, text: str) -> None:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{BASE_URL}/tasks/{task_gid}/stories",
                headers=self._headers(),
                json={"data": {"text": text}},
            )
            resp.raise_for_status()

    def _categorize(self, task: dict[str, Any]) -> TicketCategory:
        assignee = task.get("assignee")
        if assignee and assignee.get("gid") == self._user_gid:
            return TicketCategory.MINE
        followers = task.get("followers", [])
        follower_gids = {f.get("gid") for f in followers}
        if self._user_gid in follower_gids:
            return TicketCategory.WATCHED
        return TicketCategory.WAITING

    def _get_project_id(self, task: dict[str, Any]) -> str:
        memberships = task.get("memberships", [])
        if memberships:
            project = memberships[0].get("project", {})
            return project.get("gid", "")
        return ""

    async def poll(self, project_gids: list[str]) -> list[Ticket]:
        tasks = await self._fetch_tasks(project_gids)
        tickets: list[Ticket] = []
        for task in tasks:
            category = self._categorize(task)
            tickets.append(Ticket(
                id=task["gid"],
                name=task["name"],
                category=category,
                project_id=self._get_project_id(task),
                assignee=task.get("assignee", {}).get("gid") if task.get("assignee") else None,
                url=task.get("permalink_url", ""),
            ))
        return tickets

    async def read_ticket(self, ticket_id: str) -> TicketDetail:
        task = await self._fetch_task(ticket_id)
        stories = await self._fetch_stories(ticket_id)
        comments: list[TicketComment] = []
        for story in stories:
            if story.get("resource_subtype") == "comment_added":
                created_at_str = story.get("created_at", "")
                try:
                    created_at = datetime.fromisoformat(created_at_str.replace("Z", "+00:00"))
                except (ValueError, AttributeError):
                    created_at = datetime.now(timezone.utc)
                comments.append(TicketComment(
                    author=story.get("created_by", {}).get("name", "Unknown"),
                    text=story.get("text", ""),
                    created_at=created_at,
                    is_bot=False,
                ))
        category = self._categorize(task)
        return TicketDetail(
            id=task["gid"],
            name=task["name"],
            category=category,
            project_id=self._get_project_id(task),
            assignee=task.get("assignee", {}).get("gid") if task.get("assignee") else None,
            url=task.get("permalink_url", ""),
            description=task.get("notes", ""),
            comments=comments,
        )

    async def post_comment(self, ticket_id: str, message: str) -> None:
        await self._post_story(ticket_id, message)

    async def get_assignee(self, ticket_id: str) -> str | None:
        task = await self._fetch_task(ticket_id)
        assignee = task.get("assignee")
        if assignee:
            return assignee.get("gid")
        return None
