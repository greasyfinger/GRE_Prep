"""Catalog ORM models: sources, imports, and curated factual records.

Ownership & deletion rules (``docs/ARCHITECTURE.md`` -> Data ownership):

- A :class:`Source` owns :class:`Word` rows. Words are never hard-deleted by a
  reimport; they go inactive (``is_active = False``).
- A :class:`CatalogImport` is an immutable snapshot. Deleting an import must NOT
  cascade into words or, transitively, learner state: factual rows reference
  ``import_id`` with ``ON DELETE SET NULL`` so they survive import deletion.
- Definition/Example/Etymology/LexicalRelation are children of a Word and are
  removed with their word (``ON DELETE CASCADE``), which only happens on
  explicit catalog maintenance, never on import deletion.
"""

from __future__ import annotations

import datetime as dt
import enum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import ProvenanceMixin, TimestampMixin, UtcDateTime, utcnow


class Source(Base, TimestampMixin):
    """A catalog or enrichment data source (e.g. the vocabulary catalog)."""

    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(50), nullable=False)  # catalog | etymology | lexical
    license: Mapped[str] = mapped_column(String(100), nullable=False)
    license_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    homepage_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    imports: Mapped[list[CatalogImport]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )
    words: Mapped[list[Word]] = relationship(back_populates="source")


class CatalogImport(Base, TimestampMixin):
    """An immutable snapshot of one import run of a source.

    Deleting an import is allowed for housekeeping and must leave the imported
    factual data intact (rows keep their content, only losing the import link).
    """

    __tablename__ = "catalog_imports"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    source_version: Mapped[str] = mapped_column(String(100), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    normalizer_version: Mapped[str] = mapped_column(String(100), nullable=False)
    retrieved_at: Mapped[dt.datetime] = mapped_column(UtcDateTime(), nullable=False)
    started_at: Mapped[dt.datetime] = mapped_column(UtcDateTime(), default=utcnow, nullable=False)
    completed_at: Mapped[dt.datetime | None] = mapped_column(UtcDateTime(), nullable=True)
    word_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="completed", nullable=False)

    source: Mapped[Source] = relationship(back_populates="imports")

    __table_args__ = (UniqueConstraint("source_id", "content_hash", name="uq_import_source_hash"),)


class Word(Base, TimestampMixin):
    """A vocabulary entry. Owned by a source; addressable by unique slug.

    The normalized form is intentionally NOT unique so the same word can appear
    in multiple groups (documented duplicate case). ``slug`` is the stable
    unique key.
    """

    __tablename__ = "words"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    # Import that last populated this row. SET NULL on import deletion so the
    # word (and any learner state referencing it) survives.
    import_id: Mapped[int | None] = mapped_column(
        ForeignKey("catalog_imports.id", ondelete="SET NULL"), nullable=True
    )
    slug: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    word: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    group_number: Mapped[int] = mapped_column(Integer, nullable=False)
    pronunciation_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    source: Mapped[Source] = relationship(back_populates="words")
    definitions: Mapped[list[Definition]] = relationship(
        back_populates="word",
        cascade="all, delete-orphan",
        order_by="Definition.position",
    )
    examples: Mapped[list[Example]] = relationship(
        back_populates="word", cascade="all, delete-orphan"
    )
    etymologies: Mapped[list[Etymology]] = relationship(
        back_populates="word", cascade="all, delete-orphan"
    )
    pronunciations: Mapped[list[Pronunciation]] = relationship(
        back_populates="word", cascade="all, delete-orphan"
    )
    relations: Mapped[list[LexicalRelation]] = relationship(
        back_populates="word",
        cascade="all, delete-orphan",
        foreign_keys="LexicalRelation.word_id",
    )

    __table_args__ = (
        CheckConstraint("group_number >= 1", name="ck_word_group_positive"),
        Index("ix_word_group", "group_number"),
        Index("ix_word_active", "is_active"),
    )


class Definition(Base, ProvenanceMixin, TimestampMixin):
    """One sense of a word (part of speech + gloss), with provenance."""

    __tablename__ = "definitions"

    id: Mapped[int] = mapped_column(primary_key=True)
    word_id: Mapped[int] = mapped_column(
        ForeignKey("words.id", ondelete="CASCADE"), nullable=False, index=True
    )
    import_id: Mapped[int | None] = mapped_column(
        ForeignKey("catalog_imports.id", ondelete="SET NULL"), nullable=True
    )
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    part_of_speech: Mapped[str] = mapped_column(String(50), nullable=False)
    definition: Mapped[str] = mapped_column(Text, nullable=False)
    synonyms: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON-encoded list

    word: Mapped[Word] = relationship(back_populates="definitions")


class Example(Base, ProvenanceMixin, TimestampMixin):
    """An example sentence attached to a word (optionally a definition)."""

    __tablename__ = "examples"

    id: Mapped[int] = mapped_column(primary_key=True)
    word_id: Mapped[int] = mapped_column(
        ForeignKey("words.id", ondelete="CASCADE"), nullable=False, index=True
    )
    definition_id: Mapped[int | None] = mapped_column(
        ForeignKey("definitions.id", ondelete="SET NULL"), nullable=True
    )
    import_id: Mapped[int | None] = mapped_column(
        ForeignKey("catalog_imports.id", ondelete="SET NULL"), nullable=True
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)

    word: Mapped[Word] = relationship(back_populates="examples")


class Etymology(Base, ProvenanceMixin, TimestampMixin):
    """Etymology text for a word (populated by M2 enrichment)."""

    __tablename__ = "etymologies"

    id: Mapped[int] = mapped_column(primary_key=True)
    word_id: Mapped[int] = mapped_column(
        ForeignKey("words.id", ondelete="CASCADE"), nullable=False, index=True
    )
    import_id: Mapped[int | None] = mapped_column(
        ForeignKey("catalog_imports.id", ondelete="SET NULL"), nullable=True
    )
    lemma: Mapped[str | None] = mapped_column(String(200), nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)

    word: Mapped[Word] = relationship(back_populates="etymologies")


class Pronunciation(Base, ProvenanceMixin, TimestampMixin):
    """A pronunciation (IPA and/or audio) for a word (populated by M2).

    Distinct from ``Word.pronunciation_url`` (a catalog-provided audio link):
    this carries sourced IPA + audio from enrichment with full provenance so it
    can be attributed in the UI.
    """

    __tablename__ = "pronunciations"

    id: Mapped[int] = mapped_column(primary_key=True)
    word_id: Mapped[int] = mapped_column(
        ForeignKey("words.id", ondelete="CASCADE"), nullable=False, index=True
    )
    import_id: Mapped[int | None] = mapped_column(
        ForeignKey("catalog_imports.id", ondelete="SET NULL"), nullable=True
    )
    ipa: Mapped[str | None] = mapped_column(String(200), nullable=True)
    audio_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    tags: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON-encoded list

    word: Mapped[Word] = relationship(back_populates="pronunciations")

    __table_args__ = (
        UniqueConstraint("word_id", "ipa", "audio_url", name="uq_pronunciation_unique"),
    )


class RelationKind(enum.StrEnum):
    synonym = "synonym"
    antonym = "antonym"
    hypernym = "hypernym"
    hyponym = "hyponym"
    related = "related"


class LexicalRelation(Base, ProvenanceMixin, TimestampMixin):
    """A lexical relation from a word to a target lemma (populated by M2).

    The target is stored as normalized text plus an optional resolved word id,
    so relations to words outside the catalog are still representable.
    """

    __tablename__ = "lexical_relations"

    id: Mapped[int] = mapped_column(primary_key=True)
    word_id: Mapped[int] = mapped_column(
        ForeignKey("words.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_word_id: Mapped[int | None] = mapped_column(
        ForeignKey("words.id", ondelete="SET NULL"), nullable=True
    )
    import_id: Mapped[int | None] = mapped_column(
        ForeignKey("catalog_imports.id", ondelete="SET NULL"), nullable=True
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    target_lemma: Mapped[str] = mapped_column(String(200), nullable=False)

    word: Mapped[Word] = relationship(back_populates="relations", foreign_keys=[word_id])
    target_word: Mapped[Word | None] = relationship(foreign_keys=[target_word_id])

    __table_args__ = (
        UniqueConstraint("word_id", "kind", "target_lemma", name="uq_relation_unique"),
    )
