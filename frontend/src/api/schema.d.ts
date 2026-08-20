/**
 * AUTO-GENERATED from contracts/openapi.json by scripts/gen-api-types.mjs.
 * Do not edit by hand. Run `npm run gen:api` to regenerate.
 */

export interface paths {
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
        /** Readiness probe */
        get: operations["ready_api_v1_ready_get"];
        put?: never;
        post?: never;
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
         * @description Learner self-rating, matching FSRS grades.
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
        /** ReviewSubmitRequest */
        ReviewSubmitRequest: {
            /** Idempotency Key */
            idempotency_key: string;
            /**
             * Mode
             * @default recall
             */
            mode: string;
            rating: components["schemas"]["Rating"];
            /** Session Id */
            session_id?: number | null;
            /** Word Id */
            word_id: number;
        };
        /** ReviewSubmitResponse */
        ReviewSubmitResponse: {
            /** Created */
            created: boolean;
            event: components["schemas"]["ReviewEventOut"];
            scheduler_state: components["schemas"]["SchedulerStateOut"];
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
