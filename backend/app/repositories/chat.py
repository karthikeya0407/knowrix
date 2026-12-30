"""Database access for conversations, their messages and the citations behind answers.
Conversations are private: every query is limited to the owner (TD-083)."""

import uuid
from collections.abc import Sequence

from sqlalchemy import func, insert, select

from app.models import Citation, Conversation, Message, MessageRole
from app.repositories.base import Repository


class ConversationRepository(Repository[Conversation]):
    model = Conversation

    async def get_owned(self, conversation_id: uuid.UUID, owner_id: uuid.UUID):
        """The conversation if it belongs to `owner_id`, else None (no hint that it exists)."""
        return await self.session.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id, Conversation.owner_id == owner_id
            )
        )

    async def list_owned(self, owner_id: uuid.UUID, limit: int, offset: int) -> list[Conversation]:
        """One page of the owner's conversations, most recently active first."""
        query = (
            select(Conversation)
            .where(Conversation.owner_id == owner_id)
            .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(await self.session.scalars(query))

    async def count_owned(self, owner_id: uuid.UUID) -> int:
        query = (
            select(func.count()).select_from(Conversation).where(Conversation.owner_id == owner_id)
        )
        return await self.session.scalar(query) or 0


class MessageRepository(Repository[Message]):
    model = Message

    async def spent_since(self, owner_id: uuid.UUID, since) -> float:
        """What the owner's answers have cost since `since` (US dollars)."""
        query = (
            select(func.coalesce(func.sum(Message.cost_usd), 0))
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(Conversation.owner_id == owner_id, Message.created_at >= since)
        )
        return float(await self.session.scalar(query) or 0)

    async def spent_by_everyone_since(self, since) -> float:
        """What every user's answers together have cost since `since` (US dollars)."""
        query = select(func.coalesce(func.sum(Message.cost_usd), 0)).where(
            Message.created_at >= since
        )
        return float(await self.session.scalar(query) or 0)

    async def list_for_conversation(
        self, conversation_id: uuid.UUID, limit: int, offset: int
    ) -> list[Message]:
        """Messages in the order they were written."""
        query = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at, Message.id)
            .limit(limit)
            .offset(offset)
        )
        return list(await self.session.scalars(query))

    async def count_for_conversation(self, conversation_id: uuid.UUID) -> int:
        query = (
            select(func.count())
            .select_from(Message)
            .where(Message.conversation_id == conversation_id)
        )
        return await self.session.scalar(query) or 0

    async def recent_exchanges(
        self, conversation_id: uuid.UUID, turns: int
    ) -> list[tuple[str, str]]:
        """The last `turns` (question, answer) pairs, oldest first. Answers that were refused
        or empty are left out, with their question."""
        if turns <= 0:
            return []
        query = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(turns * 2)
        )
        latest = list(reversed(list(await self.session.scalars(query))))
        exchanges: list[tuple[str, str]] = []
        for question, answer in zip(latest, latest[1:], strict=False):
            if (
                question.role == MessageRole.USER
                and answer.role == MessageRole.ASSISTANT
                and answer.content.strip()
            ):
                exchanges.append((question.content, answer.content))
        return exchanges[-turns:]

    async def citations_for(self, message_ids: Sequence[uuid.UUID]) -> list[Citation]:
        if not message_ids:
            return []
        query = (
            select(Citation)
            .where(Citation.message_id.in_(list(message_ids)))
            .order_by(Citation.message_id, Citation.rank)
        )
        return list(await self.session.scalars(query))


class CitationRepository(Repository[Citation]):
    model = Citation

    async def add_many(self, rows: Sequence[dict]) -> None:
        if rows:
            await self.session.execute(insert(Citation), list(rows))
