from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import httpx

from core.providers.base import Ticket, TicketCategory, TicketComment, TicketDetail

API_URL = "https://api.monday.com/v2"


class MondayProvider:
    def __init__(self, settings: dict[str, str]) -> None:
        self._token = settings["api_token"]
        self._user_id = settings["my_user_id"]

    def _headers(self) -> dict[str, str]:
        return {"Authorization": self._token, "Content-Type": "application/json"}

    def _extract_person_ids(self, item: dict[str, Any]) -> list[str]:
        for col in item.get("column_values", []):
            if col.get("id") == "person" and col.get("value"):
                try:
                    data = json.loads(col["value"])
                    return [str(p["id"]) for p in data.get("personsAndTeams", [])]
                except (json.JSONDecodeError, KeyError):
                    pass
        return []

    def _categorize(self, item: dict[str, Any]) -> TicketCategory:
        person_ids = self._extract_person_ids(item)
        if self._user_id in person_ids:
            return TicketCategory.MINE
        subscriber_ids = {str(s.get("id")) for s in item.get("subscribers", [])}
        if self._user_id in subscriber_ids:
            return TicketCategory.WATCHED
        return TicketCategory.WAITING

    async def _fetch_items(self, board_ids: list[str]) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        async with httpx.AsyncClient() as client:
            for board_id in board_ids:
                query = f"""{{
                    boards(ids: [{board_id}]) {{
                        items_page(limit: 100) {{
                            items {{
                                id name
                                column_values {{ id value }}
                                subscribers {{ id }}
                                board {{ id }}
                                updates {{ creator {{ name }} body created_at }}
                            }}
                        }}
                    }}
                }}"""
                resp = await client.post(
                    API_URL, headers=self._headers(), json={"query": query}
                )
                resp.raise_for_status()
                data = resp.json()
                boards = data.get("data", {}).get("boards", [])
                for board in boards:
                    board_items = board.get("items_page", {}).get("items", [])
                    items.extend(board_items)
        return items

    async def _fetch_item(self, item_id: str) -> dict[str, Any]:
        async with httpx.AsyncClient() as client:
            query = f"""{{
                items(ids: [{item_id}]) {{
                    id name
                    column_values {{ id value }}
                    subscribers {{ id }}
                    board {{ id }}
                    updates {{ creator {{ name }} body created_at }}
                }}
            }}"""
            resp = await client.post(
                API_URL, headers=self._headers(), json={"query": query}
            )
            resp.raise_for_status()
            data = resp.json()
            items = data.get("data", {}).get("items", [])
            return items[0] if items else {}

    async def _create_update(self, item_id: str, body: str) -> None:
        async with httpx.AsyncClient() as client:
            query = f'mutation {{ create_update(item_id: {item_id}, body: "{body}") {{ id }} }}'
            resp = await client.post(
                API_URL, headers=self._headers(), json={"query": query}
            )
            resp.raise_for_status()

    async def poll(self, board_ids: list[str]) -> list[Ticket]:
        items = await self._fetch_items(board_ids)
        tickets: list[Ticket] = []
        for item in items:
            category = self._categorize(item)
            person_ids = self._extract_person_ids(item)
            board_id = item.get("board", {}).get("id", "")
            tickets.append(Ticket(
                id=item["id"],
                name=item["name"],
                category=category,
                project_id=str(board_id),
                assignee=person_ids[0] if person_ids else None,
                url=f"https://monday.com/boards/{board_id}/pulses/{item['id']}",
            ))
        return tickets

    async def read_ticket(self, ticket_id: str) -> TicketDetail:
        item = await self._fetch_item(ticket_id)
        comments: list[TicketComment] = []
        for update in item.get("updates", []):
            created_at_str = update.get("created_at", "")
            try:
                created_at = datetime.fromisoformat(created_at_str.replace("Z", "+00:00"))
            except (ValueError, AttributeError):
                created_at = datetime.now(timezone.utc)
            comments.append(TicketComment(
                author=update.get("creator", {}).get("name", "Unknown"),
                text=update.get("body", ""),
                created_at=created_at,
                is_bot=False,
            ))
        category = self._categorize(item)
        person_ids = self._extract_person_ids(item)
        board_id = item.get("board", {}).get("id", "")
        return TicketDetail(
            id=item.get("id", ticket_id),
            name=item.get("name", ""),
            category=category,
            project_id=str(board_id),
            assignee=person_ids[0] if person_ids else None,
            url=f"https://monday.com/boards/{board_id}/pulses/{item.get('id', '')}",
            description="",
            comments=comments,
        )

    async def post_comment(self, ticket_id: str, message: str) -> None:
        await self._create_update(ticket_id, message)

    async def get_assignee(self, ticket_id: str) -> str | None:
        item = await self._fetch_item(ticket_id)
        person_ids = self._extract_person_ids(item)
        return person_ids[0] if person_ids else None
