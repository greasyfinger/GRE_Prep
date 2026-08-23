/**
 * AUTO-GENERATED from contracts/openapi.json by scripts/gen-api-types.mjs.
 * Do not edit by hand. Run `npm run gen:api` to regenerate.
 */

export interface paths {
    "/api/v1/analytics/metrics": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Progress & confidence metrics */
        get: operations["metrics_api_v1_analytics_metrics_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/analytics/motivation": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Dashboard motivation cards */
        get: operations["motivation_api_v1_analytics_motivation_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/analytics/plan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Study-plan drift status */
        get: operations["plan_status_api_v1_analytics_plan_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/analytics/plan/settings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Configured study plan */
        get: operations["get_plan_settings_api_v1_analytics_plan_settings_get"];
        /** Update study plan */
        put: operations["put_plan_settings_api_v1_analytics_plan_settings_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/catalog/piles": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Pile counts */
        get: operations["pile_counts_api_v1_catalog_piles_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/catalog/piles/{pile}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Pile listing */
        get: operations["pile_list_api_v1_catalog_piles__pile__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/catalog/words/{slug}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Word detail */
        get: operations["get_word_api_v1_catalog_words__slug__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Liveness probe */
        get: operations["health_api_v1_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/ready": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Readiness probe
         * @description Report whether dependencies (the database) are reachable.
         *
         *     On a database failure this returns a structured ``503`` problem response
         *     (``database`` unreachable) rather than letting the error surface as an
         *     unhandled ``500`` — a readiness probe must fail cleanly and on-contract.
         */
        get: operations["ready_api_v1_ready_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/study/attempts/{attempt_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Human-override the judge grade for an attempt */
        patch: operations["override_attempt_api_v1_study_attempts__attempt_id__patch"];
        trace?: never;
    };
    "/api/v1/study/moves": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Manually move a word's pile */
        post: operations["manual_move_api_v1_study_moves_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/study/queue": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Daily study queue */
        get: operations["get_queue_api_v1_study_queue_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/study/reveal/{slug}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Reveal a word's answer */
        get: operations["reveal_api_v1_study_reveal__slug__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/study/reviews": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Submit a review */
        post: operations["submit_review_api_v1_study_reviews_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/study/sessions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Create a study session */
        post: operations["create_session_api_v1_study_sessions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/study/skip": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Skip (no answer) a review */
        post: operations["skip_review_api_v1_study_skip_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/tutor/{slug}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Ask the tutor about a word */
        post: operations["ask_tutor_api_v1_tutor__slug__post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/version": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Version metadata */
        get: operations["version_api_v1_version_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** AccuracyOut */
        AccuracyOut: {
            /** Accuracy */
            accuracy?: number | null;
            /** Correct */
            correct: number;
            /** Total */
            total: number;
        };
        /**
         * AttemptOverrideRequest
         * @description A human correction of the judge grade for one attempt.
         */
        AttemptOverrideRequest: {
            grade: components["schemas"]["Rating"];
        };
        /** AttemptOverrideResponse */
        AttemptOverrideResponse: {
            /** Attempt Id */
            attempt_id: number;
            /** Effective Grade */
            effective_grade: number;
            scheduler_state?: components["schemas"]["SchedulerStateOut"] | null;
        };
        /** ConfusionPairOut */
        ConfusionPairOut: {
            /** Count */
            count: number;
            /** Other Slug */
            other_slug: string;
            /** Other Word Id */
            other_word_id: number;
            /** Slug */
            slug: string;
            /** Word Id */
            word_id: number;
        };
        /** DailyActivityOut */
        DailyActivityOut: {
            /** Correct */
            correct: number;
            /**
             * Day
             * Format: date
             */
            day: string;
            /** Introduced */
            introduced: number;
            /** Reviews */
            reviews: number;
        };
        /** DefinitionOut */
        DefinitionOut: {
            /** Definition */
            definition: string;
            /** License */
            license: string;
            /** Part Of Speech */
            part_of_speech: string;
            /** Source Name */
            source_name: string;
            /** Synonyms */
            synonyms?: string[];
        };
        /**
         * EtymologyOut
         * @description A sourced etymology with full attribution (CC BY-SA from Wiktionary).
         */
        EtymologyOut: {
            /** Canonical Url */
            canonical_url: string;
            /** Lemma */
            lemma?: string | null;
            /** License */
            license: string;
            /** License Url */
            license_url: string;
            /** Part Of Speech */
            part_of_speech?: string | null;
            /** Source Name */
            source_name: string;
            /** Text */
            text: string;
        };
        /** ExampleOut */
        ExampleOut: {
            /** License */
            license: string;
            /** Source Name */
            source_name: string;
            /** Text */
            text: string;
        };
        /** GroupCompletionOut */
        GroupCompletionOut: {
            /** Done */
            done: number;
            /** Group Number */
            group_number: number;
            /** Introduced */
            introduced: number;
            /** Introduced Fraction */
            introduced_fraction: number;
            /** Total */
            total: number;
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /** HealthResponse */
        HealthResponse: {
            /** Status */
            status: string;
        };
        /**
         * JudgeVerdictOut
         * @description The judge's grade of the learner's understanding (generated, labeled).
         */
        JudgeVerdictOut: {
            /** Confidence */
            confidence: number;
            /** Correction */
            correction: string;
            /** Grade */
            grade: string;
            /** Matched Points */
            matched_points?: string[];
            /** Missed Points */
            missed_points?: string[];
        };
        /**
         * ManualMoveRequest
         * @description A learner-initiated pile move applied through FSRS.
         *
         *     ``promote`` (Revision -> Done) applies Good; ``demote`` (Done -> Revision)
         *     applies Again. Only valid for an already-introduced word.
         */
        ManualMoveRequest: {
            /** Direction */
            direction: string;
            /** Idempotency Key */
            idempotency_key: string;
            /** Word Id */
            word_id: number;
        };
        /**
         * MetricsOut
         * @description Progress and confidence analytics report (read-only).
         */
        MetricsOut: {
            /** Active Words */
            active_words: number;
            /** Confidence Distribution */
            confidence_distribution: {
                [key: string]: number;
            };
            /** Confusion Pairs */
            confusion_pairs?: components["schemas"]["ConfusionPairOut"][];
            /** Daily Activity */
            daily_activity?: components["schemas"]["DailyActivityOut"][];
            /**
             * Generated At
             * Format: date-time
             */
            generated_at: string;
            /** Group Completion */
            group_completion?: components["schemas"]["GroupCompletionOut"][];
            /** Introduced Words */
            introduced_words: number;
            overall_accuracy: components["schemas"]["AccuracyOut"];
            recent_accuracy: components["schemas"]["AccuracyOut"];
            /** Recent Window */
            recent_window: number;
            /** Retention Estimate */
            retention_estimate?: number | null;
            /** Total Reviews */
            total_reviews: number;
            /** Weak Words */
            weak_words?: components["schemas"]["WeakWordOut"][];
        };
        /**
         * MotivationCardOut
         * @description A dashboard motivation card.
         *
         *     ``kind`` distinguishes provenance so the UI can label it honestly:
         *     ``sourced`` carries an attribution (from a curated fact) and ``generated``
         *     is model-authored pedagogy. ``progress`` is a factual, first-party status
         *     line derived from the plan (neither sourced nor generated prose).
         */
        MotivationCardOut: {
            /** Body */
            body: string;
            /** Canonical Url */
            canonical_url?: string | null;
            /**
             * Generated
             * @default false
             */
            generated: boolean;
            /** Headline */
            headline: string;
            /** Kind */
            kind: string;
            /** License */
            license?: string | null;
            /** License Url */
            license_url?: string | null;
            /** Model Name */
            model_name?: string | null;
            /** Source Name */
            source_name?: string | null;
        };
        /**
         * Pile
         * @enum {string}
         */
        Pile: "not_done" | "revision" | "done";
        /** PileCountsOut */
        PileCountsOut: {
            /** Done */
            done: number;
            /** Not Done */
            not_done: number;
            /** Overdue */
            overdue: number;
            /** Revision */
            revision: number;
            /** Total */
            total: number;
        };
        /** PileListOut */
        PileListOut: {
            /** Items */
            items: components["schemas"]["WordSummary"][];
            pile: components["schemas"]["Pile"];
            /** Total */
            total: number;
        };
        /**
         * PlanStatusOut
         * @description Study-plan schedule-drift status (analytics; read-only).
         */
        PlanStatusOut: {
            /** Ahead By Words */
            ahead_by_words: number;
            /** Daily Target */
            daily_target: number;
            /** Days Since Activity */
            days_since_activity?: number | null;
            /** Drift Study Days */
            drift_study_days: number;
            /** Elapsed Study Days */
            elapsed_study_days: number;
            /** Expected Words */
            expected_words: number;
            /** Inactive */
            inactive: boolean;
            /** Introduced Words */
            introduced_words: number;
            /** Meets Target */
            meets_target?: boolean | null;
            /** Pace */
            pace: string;
            /** Projected Completion Date */
            projected_completion_date?: string | null;
            /** Remaining Words */
            remaining_words: number;
            /** Required Daily Pace */
            required_daily_pace?: number | null;
            /**
             * Start Date
             * Format: date
             */
            start_date: string;
            /** Status Detail */
            status_detail: string;
            /** Status Label */
            status_label: string;
            /** Target Date */
            target_date?: string | null;
            /**
             * Today
             * Format: date
             */
            today: string;
            /** Total Words */
            total_words: number;
        };
        /** PronunciationOut */
        PronunciationOut: {
            /** Audio Url */
            audio_url?: string | null;
            /** Ipa */
            ipa?: string | null;
            /** License */
            license: string;
            /** License Url */
            license_url: string;
            /** Source Name */
            source_name: string;
        };
        /** QueueItemOut */
        QueueItemOut: {
            /** Due */
            due?: string | null;
            reason: components["schemas"]["QueueReason"];
            /** Slug */
            slug: string;
            /** Word Id */
            word_id: number;
        };
        /** QueueOut */
        QueueOut: {
            /** Items */
            items: components["schemas"]["QueueItemOut"][];
        };
        /**
         * QueueReason
         * @enum {string}
         */
        QueueReason: "learning" | "overdue" | "due_today" | "new";
        /**
         * Rating
         * @description FSRS grade (1..4). Produced by the judge or a human override — never learner self-rating.
         * @enum {integer}
         */
        Rating: 1 | 2 | 3 | 4;
        /** ReadinessResponse */
        ReadinessResponse: {
            /** Database */
            database: string;
            /** Status */
            status: string;
        };
        /**
         * RelationOut
         * @description A sourced lexical relation with attribution (CC BY from OEWN).
         */
        RelationOut: {
            /** Canonical Url */
            canonical_url: string;
            /** Kind */
            kind: string;
            /** License */
            license: string;
            /** License Url */
            license_url: string;
            /** Source Name */
            source_name: string;
            /** Target Lemma */
            target_lemma: string;
            /** Target Slug */
            target_slug?: string | null;
        };
        /**
         * RevealOut
         * @description The revealed answer for a word during learn/review.
         */
        RevealOut: {
            scheduler_state?: components["schemas"]["SchedulerStateOut"] | null;
            word: components["schemas"]["WordDetail"];
        };
        /** ReviewEventOut */
        ReviewEventOut: {
            /** Id */
            id: number;
            /** Is Correct */
            is_correct: boolean | null;
            /** Mode */
            mode: string;
            /** Rating */
            rating: number;
            /**
             * Reviewed At
             * Format: date-time
             */
            reviewed_at: string;
            /** State After */
            state_after: string | null;
            /** Word Id */
            word_id: number;
        };
        /**
         * ReviewSkipRequest
         * @description Submit no answer during review (a self-declared blank).
         *
         *     Applies the lowest FSRS rating (Again) without consulting the judge, so it
         *     works offline. Only valid for an already-introduced word.
         */
        ReviewSkipRequest: {
            /** Idempotency Key */
            idempotency_key: string;
            /** Session Id */
            session_id?: number | null;
            /** Word Id */
            word_id: number;
        };
        /** ReviewSubmitRequest */
        ReviewSubmitRequest: {
            /** Idempotency Key */
            idempotency_key: string;
            /**
             * Mode
             * @default recall
             */
            mode: string;
            /** Session Id */
            session_id?: number | null;
            /** Understanding Text */
            understanding_text: string;
            /** Word Id */
            word_id: number;
        };
        /**
         * ReviewSubmitResponse
         * @description The outcome of a judge-driven review.
         *
         *     ``graded`` is False when the judge was unavailable: ``verdict``/``event`` are
         *     null and the schedule was left unchanged (the attempt is still recorded).
         */
        ReviewSubmitResponse: {
            /** Attempt Id */
            attempt_id: number;
            /** Created */
            created: boolean;
            event?: components["schemas"]["ReviewEventOut"] | null;
            /** Graded */
            graded: boolean;
            scheduler_state?: components["schemas"]["SchedulerStateOut"] | null;
            verdict?: components["schemas"]["JudgeVerdictOut"] | null;
        };
        /** SchedulerStateOut */
        SchedulerStateOut: {
            /** Algorithm */
            algorithm: string;
            /** Algorithm Version */
            algorithm_version: string;
            /** Due */
            due?: string | null;
            /** Lapses */
            lapses: number;
            /** Reps */
            reps: number;
            /** State */
            state: string;
        };
        /** SessionCreateRequest */
        SessionCreateRequest: {
            /** Kind */
            kind: string;
        };
        /** SessionOut */
        SessionOut: {
            /** Id */
            id: number;
            /** Kind */
            kind: string;
            /**
             * Started At
             * Format: date-time
             */
            started_at: string;
        };
        /**
         * StudyPlanOut
         * @description The configured study plan (settings), for the plan editor.
         */
        StudyPlanOut: {
            /** Daily New Limit */
            daily_new_limit: number;
            /** Daily Target */
            daily_target: number;
            /** Start Date */
            start_date?: string | null;
            /** Study Days */
            study_days: number[];
            /** Target Date */
            target_date?: string | null;
            /** Timezone */
            timezone: string;
            /** Total Words */
            total_words: number;
        };
        /**
         * StudyPlanUpdate
         * @description Partial update of the study plan. Only provided fields change.
         */
        StudyPlanUpdate: {
            /**
             * Clear Target Date
             * @default false
             */
            clear_target_date: boolean;
            /** Daily New Limit */
            daily_new_limit?: number | null;
            /** Daily Target */
            daily_target?: number | null;
            /** Plan Start Date */
            plan_start_date?: string | null;
            /** Study Days */
            study_days?: number[] | null;
            /** Target Date */
            target_date?: string | null;
            /** Target Total Words */
            target_total_words?: number | null;
            /** Timezone */
            timezone?: string | null;
        };
        /**
         * TutorRequest
         * @description A request for one tutor action on a word.
         */
        TutorRequest: {
            /** Action */
            action: string;
            /**
             * Instruction
             * @default
             */
            instruction: string;
        };
        /**
         * TutorResponseOut
         * @description Tutor result envelope. ``available`` is False for any graceful fallback.
         *
         *     ``response`` (when present) is a validated generated artifact whose
         *     ``content_type`` is always ``generated``.
         */
        TutorResponseOut: {
            /** Action */
            action: string;
            /** Available */
            available: boolean;
            /**
             * Cached
             * @default false
             */
            cached: boolean;
            /** Error */
            error?: string | null;
            /** Response */
            response?: {
                [key: string]: unknown;
            } | null;
        };
        /** ValidationError */
        ValidationError: {
            /** Context */
            ctx?: Record<string, never>;
            /** Input */
            input?: unknown;
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
        };
        /** VersionResponse */
        VersionResponse: {
            /** Environment */
            environment: string;
            /** Name */
            name: string;
            /** Version */
            version: string;
        };
        /** WeakWordOut */
        WeakWordOut: {
            /** Attempts */
            attempts: number;
            /** Error Rate */
            error_rate: number;
            /** Incorrect */
            incorrect: number;
            /** Lapses */
            lapses: number;
            /** Retrievability */
            retrievability?: number | null;
            /** Slug */
            slug: string;
            /** Word */
            word: string;
            /** Word Id */
            word_id: number;
        };
        /** WordDetail */
        WordDetail: {
            /** Definitions */
            definitions?: components["schemas"]["DefinitionOut"][];
            /** Etymologies */
            etymologies?: components["schemas"]["EtymologyOut"][];
            /** Examples */
            examples?: components["schemas"]["ExampleOut"][];
            /** Group Number */
            group_number: number;
            /** Id */
            id: number;
            /** Is Active */
            is_active: boolean;
            /** Normalized */
            normalized: string;
            /** Pronunciation Url */
            pronunciation_url?: string | null;
            /** Pronunciations */
            pronunciations?: components["schemas"]["PronunciationOut"][];
            /** Relations */
            relations?: components["schemas"]["RelationOut"][];
            /** Slug */
            slug: string;
            /** Word */
            word: string;
        };
        /** WordSummary */
        WordSummary: {
            /** Group Number */
            group_number: number;
            /** Id */
            id: number;
            /** Is Active */
            is_active: boolean;
            /** Slug */
            slug: string;
            /** Word */
            word: string;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    metrics_api_v1_analytics_metrics_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MetricsOut"];
                };
            };
        };
    };
    motivation_api_v1_analytics_motivation_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MotivationCardOut"][];
                };
            };
        };
    };
    plan_status_api_v1_analytics_plan_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlanStatusOut"];
                };
            };
        };
    };
    get_plan_settings_api_v1_analytics_plan_settings_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StudyPlanOut"];
                };
            };
        };
    };
    put_plan_settings_api_v1_analytics_plan_settings_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["StudyPlanUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StudyPlanOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    pile_counts_api_v1_catalog_piles_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PileCountsOut"];
                };
            };
        };
    };
    pile_list_api_v1_catalog_piles__pile__get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                pile: components["schemas"]["Pile"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PileListOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_word_api_v1_catalog_words__slug__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                slug: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WordDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    health_api_v1_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HealthResponse"];
                };
            };
        };
    };
    ready_api_v1_ready_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReadinessResponse"];
                };
            };
        };
    };
    override_attempt_api_v1_study_attempts__attempt_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                attempt_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AttemptOverrideRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AttemptOverrideResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    manual_move_api_v1_study_moves_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ManualMoveRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReviewSubmitResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_queue_api_v1_study_queue_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["QueueOut"];
                };
            };
        };
    };
    reveal_api_v1_study_reveal__slug__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                slug: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RevealOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    submit_review_api_v1_study_reviews_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReviewSubmitRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReviewSubmitResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_session_api_v1_study_sessions_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SessionCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SessionOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    skip_review_api_v1_study_skip_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReviewSkipRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReviewSubmitResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ask_tutor_api_v1_tutor__slug__post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                slug: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TutorRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TutorResponseOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    version_api_v1_version_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VersionResponse"];
                };
            };
        };
    };
}
