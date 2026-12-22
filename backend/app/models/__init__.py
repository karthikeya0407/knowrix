"""All database tables. Importing this package registers every table on Base.metadata."""

from app.models.audit import AuditEvent
from app.models.base import Base
from app.models.chat import Citation, Conversation, Message, MessageRole
from app.models.documents import (
    BlockKind,
    Chunk,
    Document,
    DocumentBlock,
    DocumentStatus,
    DocumentVersion,
    Embedding,
    JobStatus,
    JobType,
    ProcessingJob,
)
from app.models.evaluation import (
    EvaluationDataset,
    EvaluationMode,
    EvaluationResult,
    EvaluationRun,
    EvaluationRunStatus,
)
from app.models.tokens import RefreshToken
from app.models.users import Role, User

__all__ = [
    "AuditEvent",
    "Base",
    "BlockKind",
    "Chunk",
    "Citation",
    "Conversation",
    "Document",
    "DocumentBlock",
    "DocumentStatus",
    "DocumentVersion",
    "Embedding",
    "EvaluationDataset",
    "EvaluationMode",
    "EvaluationResult",
    "EvaluationRun",
    "EvaluationRunStatus",
    "JobStatus",
    "JobType",
    "Message",
    "MessageRole",
    "ProcessingJob",
    "RefreshToken",
    "Role",
    "User",
]
