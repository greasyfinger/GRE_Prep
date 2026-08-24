"""Analytics API: study-plan status, metrics, plan settings, motivation cards.

All read endpoints are derived views over owned state; the only writer is the
plan settings ``PUT``, which updates configuration (never learner progress).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.analytics.calendar import UnknownTimezoneError
from app.analytics.metrics import MetricsReport, MetricsService
from app.analytics.motivation import build_motivation
from app.analytics.service import AnalyticsService
from app.analytics.study_plan import PlanStatus, parse_study_days
from app.api.deps import get_clock
from app.api.errors import ProblemException
from app.api.v1.schemas import (
    AccuracyOut,
    ConfusionPairOut,
    DailyActivityOut,
    GroupCompletionOut,
    MetricsOut,
    MotivationCardOut,
    PlanStatusOut,
    StudyPlanOut,
    StudyPlanUpdate,
    WeakWordOut,
)
from app.db.session import get_session
from app.learning.clock import Clock
from app.learning.settings_service import get_or_create_settings, update_plan

router = APIRouter(prefix="/analytics", tags=["analytics"])


def _plan_status_out(status: PlanStatus) -> PlanStatusOut:
    return PlanStatusOut(
        today=status.today,
        start_date=status.start_date,
        target_date=status.target_date,
        total_words=status.total_words,
        daily_target=status.daily_target,
        introduced_words=status.introduced_words,
        elapsed_study_days=status.elapsed_study_days,
        expected_words=status.expected_words,
        remaining_words=status.remaining_words,
        ahead_by_words=status.ahead_by_words,
        drift_study_days=status.drift_study_days,
        days_since_activity=status.days_since_activity,
        inactive=status.inactive,
        projected_completion_date=status.projected_completion_date,
        required_daily_pace=status.required_daily_pace,
        meets_target=status.meets_target,
        pace=str(status.pace),
        status_label=status.status_label,
        status_detail=status.status_detail,
    )


def _metrics_out(report: MetricsReport) -> MetricsOut:
    return MetricsOut(
        generated_at=report.generated_at,
        active_words=report.active_words,
        introduced_words=report.introduced_words,
        total_reviews=report.total_reviews,
        overall_accuracy=AccuracyOut(
            total=report.overall_accuracy.total,
            correct=report.overall_accuracy.correct,
            accuracy=report.overall_accuracy.accuracy,
        ),
        recent_accuracy=AccuracyOut(
            total=report.recent_accuracy.total,
            correct=report.recent_accuracy.correct,
            accuracy=report.recent_accuracy.accuracy,
        ),
        recent_window=report.recent_window,
        retention_estimate=report.retention_estimate,
        confidence_distribution={str(k): v for k, v in report.confidence_distribution.items()},
        weak_words=[
            WeakWordOut(
                word_id=w.word_id,
                slug=w.slug,
                word=w.word,
                attempts=w.attempts,
                incorrect=w.incorrect,
                lapses=w.lapses,
                error_rate=w.error_rate,
                retrievability=w.retrievability,
            )
            for w in report.weak_words
        ],
        confusion_pairs=[
            ConfusionPairOut(
                word_id=p.word_id,
                slug=p.slug,
                other_word_id=p.other_word_id,
                other_slug=p.other_slug,
                count=p.count,
            )
            for p in report.confusion_pairs
        ],
        daily_activity=[
            DailyActivityOut(
                day=a.day, reviews=a.reviews, correct=a.correct, introduced=a.introduced
            )
            for a in report.daily_activity
        ],
        group_completion=[
            GroupCompletionOut(
                group_number=g.group_number,
                total=g.total,
                introduced=g.introduced,
                done=g.done,
                backlog=g.backlog,
                introduced_fraction=g.introduced_fraction,
            )
            for g in report.group_completion
        ],
    )


@router.get("/plan", response_model=PlanStatusOut, summary="Study-plan drift status")
def plan_status(
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> PlanStatusOut:
    status = AnalyticsService(session, clock=clock).plan_status()
    return _plan_status_out(status)


@router.get("/plan/settings", response_model=StudyPlanOut, summary="Configured study plan")
def get_plan_settings(
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> StudyPlanOut:
    settings = get_or_create_settings(session)
    plan = AnalyticsService(session, clock=clock).build_plan()
    study_days = parse_study_days(settings.study_days)
    return StudyPlanOut(
        timezone=settings.timezone,
        study_days=sorted(study_days) if study_days else [],
        daily_target=plan.daily_target,
        daily_new_limit=settings.daily_new_limit,
        total_words=plan.total_words,
        start_date=plan.start_date,
        target_date=plan.target_date,
        leaderboard_username=settings.leaderboard_username,
    )


@router.put("/plan/settings", response_model=StudyPlanOut, summary="Update study plan")
def put_plan_settings(
    body: StudyPlanUpdate,
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> StudyPlanOut:
    study_days = None
    if body.study_days is not None:
        for d in body.study_days:
            if d < 1 or d > 7:
                raise ProblemException(
                    status_code=422,
                    title="Unprocessable entity",
                    detail=f"study_days must be ISO weekdays 1-7, got {d}",
                    type_="invalid-study-days",
                )
        study_days = set(body.study_days)

    try:
        update_plan(
            session,
            timezone=body.timezone,
            study_days=study_days,
            daily_target=body.daily_target,
            daily_new_limit=body.daily_new_limit,
            plan_start_date=body.plan_start_date,
            target_date=body.target_date,
            target_total_words=body.target_total_words,
            leaderboard_username=body.leaderboard_username,
            clear_target_date=body.clear_target_date,
        )
        session.flush()
        # Re-derive to validate (e.g. timezone) and return the effective plan.
        plan = AnalyticsService(session, clock=clock).build_plan()
    except UnknownTimezoneError as exc:
        raise ProblemException(
            status_code=422,
            title="Unprocessable entity",
            detail=str(exc),
            type_="invalid-timezone",
        ) from exc
    except ValueError as exc:
        raise ProblemException(
            status_code=422, title="Unprocessable entity", detail=str(exc)
        ) from exc

    settings = get_or_create_settings(session)
    parsed = parse_study_days(settings.study_days)
    return StudyPlanOut(
        timezone=settings.timezone,
        study_days=sorted(parsed) if parsed else [],
        daily_target=plan.daily_target,
        daily_new_limit=settings.daily_new_limit,
        total_words=plan.total_words,
        start_date=plan.start_date,
        target_date=plan.target_date,
        leaderboard_username=settings.leaderboard_username,
    )


@router.get("/metrics", response_model=MetricsOut, summary="Progress & confidence metrics")
def metrics(
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> MetricsOut:
    report = MetricsService(session, clock=clock).report()
    return _metrics_out(report)


@router.get(
    "/motivation",
    response_model=list[MotivationCardOut],
    summary="Dashboard motivation cards",
)
def motivation(
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> list[MotivationCardOut]:
    analytics = AnalyticsService(session, clock=clock)
    plan = analytics.plan_status()
    report = MetricsService(session, clock=clock).report()
    cards = build_motivation(session, plan, report)
    return [
        MotivationCardOut(
            kind=c.kind,
            headline=c.headline,
            body=c.body,
            source_name=c.source_name,
            license=c.license,
            license_url=c.license_url,
            canonical_url=c.canonical_url,
            generated=c.generated,
            model_name=c.model_name,
        )
        for c in cards
    ]
