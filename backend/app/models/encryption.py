from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, LargeBinary, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import ENCRYPTION_ALGORITHM
from app.models.base import Base, generate_uuid, utc_now


class EncryptionMetadata(Base):
    __tablename__ = "encryption_metadata"
    __table_args__ = (
        UniqueConstraint("file_id", "version_number", name="uq_encryption_file_version"),
    )

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=generate_uuid)
    file_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False),
        ForeignKey("files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    algorithm: Mapped[str] = mapped_column(String(32), nullable=False, default=ENCRYPTION_ALGORITHM)
    nonce: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    wrapped_encryption_key: Mapped[bytes] = mapped_column(LargeBinary(512), nullable=False)
    key_version: Mapped[str] = mapped_column(String(64), nullable=False, default="v1")
    format_version: Mapped[str] = mapped_column(String(32), nullable=False, default="TSAEAD1")
    chunk_size: Mapped[int] = mapped_column(Integer, nullable=False, default=1_048_576)
    total_chunks: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    authentication_tag: Mapped[bytes | None] = mapped_column(LargeBinary(64), nullable=True)
    plaintext_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    file = relationship("File", back_populates="encryption_metadata")
