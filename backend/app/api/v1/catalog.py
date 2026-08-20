"""Catalog and pile API routes."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_clock
from app.api.errors import ProblemException
from app.api.v1.schemas import (
    DefinitionOut,
    EtymologyOut,
    ExampleOut,
    PileCountsOut,
    PileListOut,
    PronunciationOut,
    RelationOut,
    WordDetail,
    WordSummary,
)
from app.catalog.models import Word
from app.db.session import get_session
from app.learning.clock import Clock
from app.learning.piles import Pile, PileService

router = APIRouter(prefix="/catalog", tags=["catalog"])


def _word_detail(word: Word) -> WordDetail:
    definitions = [
        DefinitionOut(
            part_of_speech=d.part_of_speech,
            definition=d.definition,
            synonyms=json.loads(d.synonyms) if d.synonyms else [],
            source_name=d.source_name,
            license=d.license,
        )
        for d in word.definitions
    ]
    examples = [
        ExampleOut(text=e.text, source_name=e.source_name, license=e.license) for e in word.examples
    ]
    etymologies = [
        EtymologyOut(
            lemma=e.lemma,
            text=e.text,
            source_name=e.source_name,
            license=e.license,
            license_url=e.license_url,
            canonical_url=e.canonical_url,
        )
        for e in word.etymologies
    ]
    pronunciations = [
        PronunciationOut(
            ipa=p.ipa,
            audio_url=p.audio_url,
            source_name=p.source_name,
            license=p.license,
            license_url=p.license_url,
        )
        for p in word.pronunciations
    ]
    relations = [
        RelationOut(
            kind=r.kind,
            target_lemma=r.target_lemma,
            target_slug=r.target_word.slug if r.target_word is not None else None,
            source_name=r.source_name,
            license=r.license,
            license_url=r.license_url,
            canonical_url=r.canonical_url,
        )
        for r in word.relations
    ]
    return WordDetail(
        id=word.id,
        slug=word.slug,
        word=word.word,
        normalized=word.normalized,
        group_number=word.group_number,
        is_active=word.is_active,
        pronunciation_url=word.pronunciation_url,
        definitions=definitions,
        examples=examples,
        etymologies=etymologies,
        pronunciations=pronunciations,
        relations=relations,
    )


@router.get("/words/{slug}", response_model=WordDetail, summary="Word detail")
def get_word(slug: str, session: Session = Depends(get_session)) -> WordDetail:
    word = session.scalars(select(Word).where(Word.slug == slug)).one_or_none()
    if word is None:
        raise ProblemException(
            status_code=404, title="Not found", detail=f"No word with slug {slug!r}"
        )
    return _word_detail(word)


@router.get("/piles", response_model=PileCountsOut, summary="Pile counts")
def pile_counts(
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> PileCountsOut:
    counts = PileService(session, clock=clock).counts()
    return PileCountsOut(
        not_done=counts.not_done,
        revision=counts.revision,
        done=counts.done,
        overdue=counts.overdue,
        total=counts.total,
    )


@router.get("/piles/{pile}", response_model=PileListOut, summary="Pile listing")
def pile_list(
    pile: Pile,
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> PileListOut:
    service = PileService(session, clock=clock)
    counts = service.counts()
    total = {
        Pile.not_done: counts.not_done,
        Pile.revision: counts.revision,
        Pile.done: counts.done,
    }[pile]
    words = service.list_pile(pile, limit=limit, offset=offset)
    return PileListOut(
        pile=pile,
        total=total,
        items=[WordSummary.model_validate(w) for w in words],
    )
