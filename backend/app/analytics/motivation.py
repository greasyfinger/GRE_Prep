"""Dashboard motivation cards with honest provenance.

The product requires "one sourced or clearly generated motivation card". We
never blur first-party status, sourced facts, and generated pedagogy:

- ``progress``: a factual, first-party status line derived from the plan/metrics
  (e.g. streak, ahead/behind). Non-punitive by construction.
- ``sourced``: built from a curated fact (an attributed etymology) and carries
  full attribution so the UI can cite it. No new claims are invented.
- ``generated``: reserved for model-authored pedagogy; the tutor owns wording
  and it is always labeled generated. This module only *offers* generated cards
  when the tutor is available; the core dashboard works without them.

This module produces the first two deterministically (no model, no network),
so the dashboard always has a truthful card even offline.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.metrics import MetricsReport
from app.analytics.study_plan import PlanPace, PlanStatus
from app.catalog.models import Etymology, Word


@dataclass(frozen=True)
class MotivationCard:
    kind: str  # sourced | generated | progress
    headline: str
    body: str
    source_name: str | None = None
    license: str | None = None
    license_url: str | None = None
    canonical_url: str | None = None
    generated: bool = False
    model_name: str | None = None


def progress_card(plan: PlanStatus, metrics: MetricsReport) -> MotivationCard:
    """A factual, non-punitive first-party status card.

    Phrasing mirrors the plan's own non-punitive messaging and adds a concrete,
    verifiable number (introduced count / accuracy) so it is informative rather
    than cheerleading.
    """
    acc = metrics.overall_accuracy.accuracy
    if plan.pace is PlanPace.complete:
        headline = "Catalog complete"
        body = (
            f"You've introduced all {plan.total_words} words. "
            "Keep reviewing to hold them in memory."
        )
    elif plan.pace is PlanPace.ahead:
        headline = "Ahead of your plan"
        body = plan.status_detail
    elif plan.pace is PlanPace.behind:
        headline = "A short session gets you back on pace"
        body = plan.status_detail
    elif plan.pace is PlanPace.not_started:
        headline = "Ready when you are"
        body = plan.status_detail
    else:
        headline = "On pace"
        body = plan.status_detail

    if acc is not None and metrics.total_reviews > 0:
        body += f" Recent accuracy: {round(acc * 100)}% over {metrics.total_reviews} reviews."
    return MotivationCard(kind="progress", headline=headline, body=body)


def sourced_etymology_card(session: Session) -> MotivationCard | None:
    """A sourced 'word origin' card built from one attributed etymology.

    Returns ``None`` when the catalog has no etymology yet (e.g. before
    enrichment), so the caller falls back to the progress card. Deterministic:
    picks the lowest word id with an etymology so repeated calls are stable.
    """
    row = session.execute(
        select(Etymology, Word)
        .join(Word, Word.id == Etymology.word_id)
        .where(Word.is_active.is_(True))
        .order_by(Word.id)
        .limit(1)
    ).first()
    if row is None:
        return None
    etymology, word = row
    text = etymology.text.strip()
    # Keep the card short; the full text lives on the word detail page.
    if len(text) > 240:
        text = text[:237].rstrip() + "..."
    return MotivationCard(
        kind="sourced",
        headline=f"Word origin: {word.word}",
        body=text,
        source_name=etymology.source_name,
        license=etymology.license,
        license_url=etymology.license_url,
        canonical_url=etymology.canonical_url,
    )


def build_motivation(
    session: Session, plan: PlanStatus, metrics: MetricsReport
) -> list[MotivationCard]:
    """Return the dashboard motivation cards (always at least the progress one).

    Order: the factual progress card first, then a sourced word-origin card when
    one is available. Both are provenance-labeled; neither invents claims.
    """
    cards = [progress_card(plan, metrics)]
    sourced = sourced_etymology_card(session)
    if sourced is not None:
        cards.append(sourced)
    return cards


def catalog_has_etymology(session: Session) -> bool:
    return (session.scalar(select(func.count()).select_from(Etymology)) or 0) > 0
