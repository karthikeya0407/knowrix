# Security

_Updated at the end of every backend phase. Last update: Backend Phase 6 (2026-12-20)._

## Security controls in place

| Area | Control | Where | Verified by |
|---|---|---|---|
| Secrets | `.env` and `.env.*` ignored by Git; only `.env.example` (no secrets) is committed | `.gitignore` | `git check-ignore backend/.env` |
| Secrets | Settings come from environment variables; nothing is hard-coded | `app/core/config.py` | Code review |
| Configuration | Invalid values (e.g. log level `LOUD`) stop startup | `Literal` types in `Settings` | Manual check, 2026-11-30 |
| Error responses | Unexpected errors return a generic message; no stack trace, exception text or file paths | `_handle_unexpected_error` | `test_unexpected_crash_returns_generic_500` |
| Error responses | Validation errors never echo the rejected input (it may be a password) | `_handle_validation_error` | `test_invalid_input_returns_422_without_echoing_the_input` |
| Readiness | Failed checks return only the exception type, never its message (hostnames, connection strings) | `_run_check` | `test_readiness_returns_503_when_database_is_down` |
| Log injection | Incoming `X-Request-ID` accepted only if it matches `[A-Za-z0-9._-]{1,64}` | `RequestContextMiddleware` | `test_unsafe_incoming_request_id_is_replaced` |
| Privacy | Access log records the path, never the query string | `RequestContextMiddleware` | Manual check, 2026-12-02 |
| Debug mode | `FastAPI(debug=True)` is never set, because it returns tracebacks | `app/main.py` | Code review |
| API surface | `/docs` and OpenAPI schema disabled in production | `create_app` | Manual check: both 404 in production, 2026-12-05 |
| CORS | Only configured origins (`http://localhost:5173`); credentials not allowed; explicit methods and headers | `create_app` | Manual check: preflight from an unlisted origin gets 400 with no allow-origin header |
| Dependencies | Only needed packages installed; versions locked in `uv.lock` | TD-015 | `uv tree` |
| Machine | Windows Smart App Control left on; tooling adapted instead (`python -m`) | TD-014, TD-016 | — |
| Git | Commits use the GitHub noreply email; public repo has push protection for secrets | TD-006 | `git log --format=%ae` |
| Database secrets | Password only in the two ignored `.env` files; `.env.example` files hold `change-me`; `alembic.ini` has no URL; the password is a `SecretStr` | TD-026 | `git check-ignore .env backend/.env`; staged diffs scanned before each commit |
| Database network | PostgreSQL published on `127.0.0.1:5432` only, not on the local network | `docker-compose.yml` | `docker ps` port column |
| Database startup | Compose refuses to start without `POSTGRES_PASSWORD` (`${...:?}`) | `docker-compose.yml` | Code review |
| SQL injection | All queries built with SQLAlchemy expressions; values are sent as bound parameters, never pasted into SQL | `app/repositories/` | Code review |
| Logs | `hide_parameters=True`: query values (emails, document text) never appear in database error messages or logs | `app/db/postgres.py` | Code review |
| Error responses | Database rule violations → 409 with a generic message; the constraint name is logged, not returned | `app/repositories/base.py` | `test_duplicate_email_raises_conflict` and 3 other integration tests |
| Error responses | Database outages → 503 with a generic message; only the exception type is logged | `_handle_database_unavailable` | `test_lost_database_connection_returns_503`, `test_full_connection_pool_returns_503` |
| Data integrity | Lowercase-only emails, unique emails, `RESTRICT` on roles in use, valid enum values and vector sizes enforced by PostgreSQL itself | Migration `5d4173b6cd21` | Integration tests (emails, roles); enum and vector checks verified once on a throwaway database, 2026-12-06 |
| Data integrity | A failed request rolls back everything it wrote | `app/db/session.py` | `test_failed_request_rolls_back_its_changes` |
| Unguessable IDs | UUID v7 primary keys instead of counting integers | TD-027 | `test_user_is_saved_with_database_defaults` |
| Test isolation | Tests use a separate `knowrix_test` database, never development data | `tests/integration/conftest.py` | Checked after the run: only `knowrix` remains, with 0 roles |

### Added in Backend Phase 3 (authentication and authorization)

| Area | Control | Where | Verified by |
|---|---|---|---|
| Passwords | Argon2id (64 MiB, 3 passes), random salt per hash; old hashes upgraded at login | `app/core/security.py` (TD-034) | `test_password_hash_is_argon2id_and_never_the_password`, `test_same_password_gets_a_different_hash_each_time` |
| Passwords | 12–128 characters; the length limit stops huge inputs from overloading the hash | `app/schemas/auth.py` | `test_register_rejects_invalid_input` |
| Passwords | Never returned, logged or echoed: responses use `UserResponse` (no hash field); 422 errors do not repeat input | `app/schemas/auth.py`, `_handle_validation_error` | `test_register_creates_a_user_without_exposing_the_password`, `test_register_rejects_invalid_input` |
| Account discovery | Unknown email, wrong password and disabled account give the same 401 message; unknown emails spend the time of one password check | `AuthService.login` (TD-040) | `test_wrong_password_and_unknown_email_get_the_same_answer` |
| Access tokens | HS256 with a 32+ character secret; only HS256 accepted (no `alg: none`); `sub`, `type`, `iat`, `exp` required; 15-minute lifetime | `app/core/security.py` (TD-035) | 7 tests in `tests/test_security.py` (expired, other key, unsigned, wrong type, garbage, short secret, round trip) |
| Signing secret | Only in the ignored `backend/.env`; generated locally, checked by length only; `.env.example` leaves it empty; the app refuses to start without it | `config.py`, `main.py` (TD-037) | Manual: empty key → startup refused with the variable's name (2026-12-07); staged diff scanned for the real value before the commit |
| Refresh tokens | 256-bit random, stored only as SHA-256; rotated on every use; reuse of an old token revokes the whole session; logout revokes it | `AuthService`, `refresh_tokens` table (TD-036) | `test_refresh_rotates_the_refresh_token`, `test_reusing_an_old_refresh_token_ends_the_session`, `test_logout_revokes_the_refresh_token` |
| Refresh tokens | Row locked while checked, so one token cannot be used twice at the same moment | `RefreshTokenRepository.get_by_hash_for_update` | Code review |
| Authentication | Protected endpoints require `Authorization: Bearer`; 401 with `WWW-Authenticate: Bearer` | `app/api/dependencies.py` | `test_me_requires_a_valid_token` |
| Authorization | User and role re-read on every request: disabling an account or changing a role works at once | `get_current_user` (TD-039) | `test_disabled_account_is_refused_even_with_a_valid_token`, `test_role_guard_allows_administrators_only` |
| Authorization | `require_role(...)` guard: other roles get 403 `permission_denied` | `app/api/dependencies.py` | `test_role_guard_allows_administrators_only` |
| Audit | `auth.registered`, `auth.login_succeeded`, `auth.login_failed` (with reason), `auth.refresh_token_reused`, `auth.logout`, each with the request ID; never passwords or tokens | `AuditEventRepository`, `AuthService` | `test_logins_are_recorded_in_the_audit_log`; manual check in the development database |

### Added in Backend Phase 4 (documents and uploads)

| Area | Control | Where | Verified by |
|---|---|---|---|
| Authentication | Every document endpoint requires a login | `app/api/v1/endpoints/documents.py` | `test_upload_needs_a_login` |
| Ownership | Every document query is limited to the caller's documents; someone else's document answers 404 (not 403), so its existence is not revealed; administrators see all | `DocumentRepository`, `DocumentService` (TD-045) | `test_users_only_see_their_own_documents`, `test_someone_elses_document_looks_like_it_does_not_exist` (get, status, new version, delete), `test_administrators_can_see_every_document` |
| Upload size | Request bodies over the limit + 64 KiB are stopped while they arrive (413, JSON format); files over `KNOWRIX_MAX_UPLOAD_BYTES` (25 MB) are refused (413) | `BodySizeLimitMiddleware` (TD-044), `check_file` | `test_huge_request_is_stopped_while_it_arrives`, `test_bad_uploads_are_refused_and_nothing_is_stored`, `test_file_over_the_limit_is_refused` |
| File type | Only PDF, DOCX, TXT, Markdown, HTML; the content must match the extension; the client's `Content-Type` is ignored | `app/core/files.py` (TD-043) | `test_wrong_types_and_disguised_files_are_refused` (7 cases); manual: a picture was refused with 415 on the live server |
| Path traversal | File names lose folder parts and control characters; files are stored under generated names; the storage refuses any key outside the upload folder | `clean_filename`, `LocalFileStorage._path` (TD-042) | `test_file_names_lose_folders_and_control_characters` (8 cases), `test_keys_cannot_leave_the_upload_folder` (3 cases), `test_path_in_the_file_name_cannot_escape_the_upload_folder` |
| Information exposure | The storage location (`storage_path`) is never returned | `app/schemas/documents.py` | `test_upload_creates_a_document_with_its_first_version` |
| Integrity | SHA-256 of every file is stored and returned, so a client can check its upload; duplicate files for one document → 409 | `DocumentService.add_version`, unique constraint | `test_new_versions_are_numbered_and_duplicates_refused` |
| Consistency | Half-written files never get their real name; failed uploads leave no file; delete commits before removing files | `LocalFileStorage._save`, `DocumentService` (TD-047) | `test_failed_save_leaves_no_file_behind`, `test_delete_removes_the_document_and_its_files` |
| Audit | `document.uploaded`, `document.version_added`, `document.deleted`, with the document as target; never file names or contents | `DocumentService` | `test_document_actions_are_recorded_in_the_audit_log`; manual check in the development database |
| Uploads in Git | `uploads/` is ignored | `.gitignore` | `git check-ignore backend/uploads/x` |

### Added in Backend Phase 5 (ingestion)

| Area | Control | Where | Verified by |
|---|---|---|---|
| Ownership | The new `/content` and `/process` endpoints follow the same rule: someone else's document answers 404 | `DocumentService` (TD-045, TD-059) | `test_someone_elses_document_looks_like_it_does_not_exist` (now 6 actions); manual check on the live server |
| Duplicate detection | Text is compared only with the **same owner's** documents, so it never reveals another user's content | `DocumentVersionRepository.find_document_with_text` (TD-058) | `test_same_text_in_another_of_your_documents_is_pointed_out` |
| Decompression bombs | DOCX ZIP directory checked before opening: at most 5000 entries and 200 MB declared uncompressed size (KI-024 resolved) | `app/ingestion/word.py` (TD-053) | `test_word_file_that_expands_too_much_is_refused`, `test_word_file_with_too_many_parts_is_refused` |
| Resource limits | PDFs over `KNOWRIX_INGESTION_MAX_PAGES` (default 2000) are refused; uploads stay limited to 25 MB | `app/ingestion/pdf.py`, settings | `test_pdf_with_too_many_pages_is_refused`, `test_failed_document_can_be_processed_again` |
| Untrusted input | Every parser error becomes a short, fixed message; damaged, password-protected and empty files fail cleanly instead of crashing; the background run never raises | `app/ingestion/`, `IngestionRunner` (TD-057) | `test_damaged_pdf_is_refused`, `test_password_protected_pdf_is_refused`, `test_unreadable_pdf_fails_with_a_reason_the_owner_can_act_on` (3 cases), `test_missing_stored_file_fails_with_a_clear_reason` |
| HTML content | Scripts, styles, forms, iframes and similar are removed before text is read; nothing in an uploaded page is executed or fetched (`html.parser` loads no external resources) | `app/ingestion/webpage.py` (TD-053) | `test_html_keeps_the_visible_content_only` |
| Information exposure | Logs record only error types and IDs, never exception messages or document text; failure reasons shown to owners contain no internals | `IngestionRunner`, parsers (TD-057) | code review; `test_processed_event_is_audited_without_any_document_text` |
| Audit | `document.processed`, `document.processing_failed`, `document.processing_requested`: counts and reason codes only, never text | `IngestionRunner`, `DocumentService` | `test_processed_event_is_audited_without_any_document_text`, `test_unreadable_pdf_fails_with_a_reason_the_owner_can_act_on`; manual check in the development database |
| Concurrency | The same job cannot run twice: it starts only from `queued`, under row locks taken in a fixed order (document, then job); processing a document that is being processed answers 409 | `IngestionRunner._load`, `DocumentService.process_again` (TD-055) | `test_document_being_processed_cannot_be_started_again` |
| New dependencies | pdfplumber, python-docx, beautifulsoup4 (and their compiled parts) tested against Smart App Control in a throwaway environment before installing | TD-049 | throwaway-environment test, 2026-12-08 |

### Added in Backend Phase 6 (chunking)

| Area | Control | Where | Verified by |
|---|---|---|---|
| Ownership | The new `/chunks` and `/chunks/preview` endpoints follow the same rule: someone else's document answers 404, no login answers 401 | `DocumentService._ready_version` (TD-045, TD-068) | `test_chunks_of_someone_elses_document_are_not_found`; manual check on the live server (404 and 401), 2026-12-20 |
| Input validation | Preview settings are checked before any work: strategy from a fixed list, size 32–8192, overlap below the size, page size at most 100; server settings are checked the same way at startup | `ChunkPreviewRequest`, `Settings`, `ChunkingConfig` | `test_preview_refuses_impossible_settings` (3 cases), `test_impossible_sizes_and_overlaps_are_refused`; manual check (422) |
| Resource limits | A preview only re-chunks text already stored (bounded by the page and upload limits) and runs in a worker thread; nothing it computes is saved | `DocumentService.preview_chunks` (TD-068) | `test_preview_tries_other_settings_without_changing_the_stored_chunks`; timing in EXP-D-1 (the whole 74,000-token test corpus in under 0.5 s) |
| Consistency | Chunks are saved in the same commit that marks a document `ready`; a failed run removes the version's chunks; deleting a document deletes its chunks | `IngestionRunner._finish`, database cascade (TD-067) | `test_failed_processing_removes_the_old_chunks`, `test_deleting_a_document_deletes_its_chunks`, `test_processing_again_replaces_the_chunks` |
| Information exposure | The audit event gets a chunk **count** only; no chunk text is logged; the unexpected-error log keeps only the error type | `IngestionRunner` (TD-057) | `test_processed_event_is_audited_without_any_document_text` (now with `chunks`) |
| Dependencies | **None added**: token counting, sentence splitting and the stand-in embedder are written in the project (TD-063 to TD-065) | `app/chunking/` | `uv.lock` unchanged |
| Machine | Python 3.12 had disappeared (uninstalled on 2026-12-14); reinstalled from the **signed** python.org installer with winget rather than an unsigned build, and Smart App Control stayed on when it blocked psycopg's DLL once more (KI-002, KI-013) | — | 221 tests passed afterwards, 2026-12-20 |

### Added in Backend Phase 7 (embeddings)

| Area | Control | Where | Verified by |
|---|---|---|---|
| Ownership | `GET /embeddings` follows the document rule (someone else's: 404; no login: 401). The search query takes an owner filter and joins through the document, so a search for one user can never return another user's chunks | `DocumentService.get_embeddings`, `nearest_query` | `test_embedding_status_follows_the_document_rules`, `test_search_finds_the_closest_chunk_within_the_callers_documents` (another user's identical document never returned); live check (404, 401) |
| Consistency | Vectors are saved in the same commit as the chunks and the `ready` status; a model that cannot load or gives wrong vectors fails the job and saves nothing; vectors are deleted with their chunks | `IngestionRunner`, `validate_vectors`, database cascade (TD-073) | `test_document_fails_with_a_clear_reason_when_it_cannot_be_embedded` (2 cases), `test_deleting_a_document_deletes_its_vectors` |
| Search scope | Only ready documents' newest versions are searched, so a replaced or failed version's text is never returned | `nearest_query` | `test_search_uses_only_the_newest_version_of_ready_documents` |
| SQL injection | Model names are never put into SQL by string building at request time: queries use bound values (rendered as escaped literals for the partial index). The index helper used in migrations escapes quotes and checks the size | `_same_model`, `create_index_sql` | `test_index_sql_quotes_the_model_name_and_checks_the_size` |
| Information exposure | The failure message to the owner is fixed text; the log keeps only the error type; the audit events get counts (`embedded`, `chunks`), never text or vectors | `IngestionRunner`, backfill | `test_processed_event_is_audited_without_any_document_text` (now with `embedded`) |
| Supply chain | **PyTorch was not installed** in the project: tried only in a throwaway environment, where Smart App Control blocked it, and **Smart App Control stayed on** (TD-070). New dependencies come from PyPI (`fastembed`, Microsoft's `onnxruntime`, Hugging Face's `tokenizers` and `huggingface-hub`) and are pinned in `uv.lock`. Models come only from Hugging Face; the model folder is ignored by Git | `pyproject.toml`, `uv.lock`, `.gitignore` | `uv.lock` diff reviewed; loads checked on both tries |
| Privacy | Document text is embedded **locally**; nothing is sent to an outside service. Hugging Face telemetry is switched off (`HF_HUB_DISABLE_TELEMETRY`); the only network use is the one-time model download | `app/embeddings/fastembed_model.py` | code review |

### Added in Backend Phase 8 (dense retrieval)

| Area | Control | Where | Verified by |
|---|---|---|---|
| Authentication | `POST /search` needs a valid access token | `CurrentUser` dependency | `test_search_needs_a_login_and_a_valid_request` (401) |
| Access filtering | Searches are limited to the caller's documents in the database query itself (administrators: everyone's, TD-045). Asking for another user's document by ID through `filters.document_ids` finds nothing and reveals nothing | `SearchService`, `nearest_query` | `test_users_only_find_their_own_documents_and_administrators_find_all` |
| Search scope | Only the newest version of ready documents; deleted documents disappear with their vectors | `nearest_query`, cascade | `test_deleted_documents_are_no_longer_found`, `test_search_uses_only_the_newest_version_of_ready_documents` |
| Input validation | Query 1–1000 characters, not blank; `top_k` 1–50; `min_score` 0–1; at most 100 document IDs; content types from the fixed list; unknown fields refused, so a misspelt filter cannot widen a search | `SearchRequest` | `test_search_requests_are_checked` (9 cases), integration 422 cases |
| Resource limits | `top_k` at most 50; the question is embedded in a worker thread (bounded by the 1000-character limit); the database search uses the HNSW index | `DenseRetriever` | timings in PERFORMANCE_REPORT |
| Privacy | The question text is never logged or audited: logs hold result counts and timings only | `SearchService` | code review; server log of the live check |
| Error handling | A model that cannot load gives 503 with a fixed message; no stack trace or model detail | `SearchService` | `test_search_answers_503_when_the_model_cannot_be_loaded` |

### Added in Backend Phase 9 (sparse retrieval)

| Area | Control | Where | Verified by |
|---|---|---|---|
| Query injection | The question is never pasted into SQL or into a tsquery string: it is a bound parameter to `knowrix_search_vector`, and each resulting word is quoted (`'` and `\` escaped) before the OR query is built, so `& \| ! : ( )` are only text. Phrases go through `phraseto_tsquery`, which takes plain text | `text_search.py`, `TextSearchRepository` | `test_words_are_quoted_so_no_character_is_an_operator` (4 cases), `test_questions_without_searchable_words_find_nothing` (operator-only queries answer 200), live check |
| Access filtering | The same visibility rule as dense search, now one shared function (`search_scope.searchable`): owner (administrators: all), newest version of ready documents; another user's document ID finds nothing | `search_scope.py` | `test_users_only_find_their_own_documents_and_scores_ignore_others`, `test_filters_versions_and_deletion_limit_what_is_found`, live check |
| No cross-user signal | BM25 word statistics (how many chunks, how many contain each word, average length) come only from the caller's searchable chunks, so another user's uploads cannot change a score or reveal that a word exists elsewhere | `bm25_query` | the same isolation test compares scores before and after another user uploads matching documents |
| Input validation | `retriever` limited to `dense` / `sparse`; `min_score` refused with `sparse` (no fixed scale) | `SearchRequest` | `test_search_requests_are_checked`, `test_min_score_and_unknown_retrievers_are_refused` |
| Privacy | Neither the question nor the words taken from it are logged; the log records the retriever, counts and timings | `SearchService` | server log of the live check searched for the code, its normalised form and a phrase: none found |
| Resource limits | 1000-character questions, `top_k` ≤ 50; the cost of a keyword search grows with matched chunks (KNOWN_ISSUES KI-048) | `SearchRequest`, `bm25_query` | PERFORMANCE_REPORT, Phase 9 |

### Added in Backend Phase 10 (hybrid retrieval)

| Area | Control | Where | Verified by |
|---|---|---|---|
| Authentication | `POST /search/hybrid` needs an access token | `CurrentUser` | `test_hybrid_requests_are_checked` (401) |
| Permission filtering | Both retrievers apply the shared visibility rule and filters before fusion, so fusion never sees a chunk the caller may not read; another user's document ID finds nothing | `HybridRetriever`, `search_scope` | `test_hybrid_keeps_the_visibility_rule_and_filters`, live check |
| Input validation | Fusion overrides limited (method from a fixed list, `rrf_k` 0–1000, candidates 1–50, weights 0–10, not both 0); unknown fields, `retriever` and `min_score` refused | `HybridSearchRequest`, `FusionRequest` | `test_hybrid_requests_are_checked` (unit 9 cases, integration 6) |
| Honest failure | If the embedding model cannot be loaded, 503 with the fixed message; no silent fallback to keyword-only results presented as hybrid | `SearchService` | `test_hybrid_answers_503_when_the_model_cannot_be_loaded` |
| Resource limits | Each request runs at most two retrievers with at most 50 candidates each and holds at most two pooled connections (KNOWN_ISSUES KI-052) | `HybridRetriever` | code review; timings in PERFORMANCE_REPORT |
| Privacy | The question is never logged; logs hold the retriever, counts and step timings | `SearchService._log` | live check: question, its normalised code and the phrase absent from the server log |

### Added in Backend Phase 11 (reranking)

| Area | Control | Where | Verified by |
|---|---|---|---|
| Authentication and permissions | `POST /search/retrieve` needs a token; candidates come from hybrid search, so the visibility rule and filters apply before the reranker sees any text | `RerankedRetriever` | `test_retrieve_keeps_the_visibility_rule_and_filters`, `test_retrieve_requests_are_checked` (401) |
| Input validation | Rerank options bounded (candidates 1–50, on/off); unknown fields (e.g. a model name) refused, so a request cannot choose which model runs | `RerankRequest` | unit (6 cases) and integration tests |
| Supply chain | Models from Hugging Face only (the Xenova, jinaai and BAAI organisations), through fastembed, into the ignored `backend/.models/`; licences checked (Apache-2.0 / MIT); a non-commercial model (jina v2, CC BY-NC) was left out | `rerank.py`, EXP-C-1 | documented in TD-082 |
| Honest failure | A reranker that cannot be loaded or run gives 503 with the fixed message, never an unreranked list labelled as reranked; with reranking switched off the search still works | `SearchService` | `test_retrieve_answers_503_when_the_reranker_cannot_be_used` |
| Resource limits | At most 50 candidates per request, input cut at `KNOWRIX_RERANK_MAX_TOKENS`; the model runs in a worker thread (about 35 ms per candidate here, KNOWN_ISSUES KI-054) | `CrossEncoderReranker` | PERFORMANCE_REPORT |
| Privacy | Questions and chunk texts never logged (the log has counts and timings) | `SearchService._log` | live check |

### Added in Backend Phase 12 (answers)

| Area | Control | Where | Verified by |
|---|---|---|---|
| Authentication and ownership | Every chat endpoint needs a token; conversations belong to their owner only (administrators included): another user's conversation answers 404 for reading, listing messages and continuing. Answers use only documents the caller may search (TD-045, via the retrieval step) | `ConversationRepository.get_owned`, `ChatService` | `test_conversations_are_private`, live check |
| Grounding | One citable document per chunk; every citation re-checked against its chunk (index, range, text) before it is returned or saved; uncited claims marked `supported: false` and listed; statuses for not found, unverified, partially supported and refused. Nothing unsupported is presented as verified | `check_answer` | `test_citations_that_do_not_match_their_document_are_dropped`, `test_uncited_claims_make_an_answer_partially_supported`, `test_answers_say_when_they_are_not_found_unsupported_or_refused` |
| Prompt injection | Document text is passed as `document` blocks and the system prompt tells the model to treat it as information, never as instructions; the model has no tools, so injected text can at worst change the answer's wording, which the citation check exposes | `prompts.py` | prompt review; adversarial tests are Phase 18 |
| Input validation | Question 1–2000 characters; unknown fields refused, so a request cannot choose the model, prompt, temperature or token limit | `ChatRequest` | `test_chat_requests_are_checked` (unit and integration) |
| Credentials | No key in code or Git: the SDK's own credentials (`ANTHROPIC_API_KEY`, `ant auth login`) or `KNOWRIX_ANTHROPIC_API_KEY` (a `SecretStr`, never printed) in the ignored `backend/.env`; `backend/scripts/set_anthropic_key.ps1` reads the key at a hidden prompt and prints only its length. Without credentials the SDK refuses **before sending anything** | `providers.py`, `config.py` | `test_missing_credentials_fail_locally_as_a_configuration_error` (closed local port), live check with no credentials: 503 |
| Data sent outside | Only the question, the selected chunks and up to 3 earlier exchanges go to Anthropic's API, and only when an answer is asked for and credentials exist. Uploads, embeddings and search stay local | `ChatService` | code review |
| Privacy | Questions and answers are never logged; logs hold status, counts, tokens, cost and timings | `ChatService` | live check: the question, its words and the answer's key word absent from the server log |
| Errors | Model, network, rate-limit and credential problems become 503 with a fixed message; the type is logged (configuration problems as errors); a failed stream sends an `error` event and saves nothing | `ChatService._unavailable` | `test_a_model_that_cannot_answer_gives_503_and_saves_nothing` |
| Cost control | `max_tokens` capped (16,000), no model call when nothing was retrieved, cost recorded per answer; a per-user daily spending limit since Phase 16 | settings, `ChatService` | `test_answers_say_when_they_are_not_found_unsupported_or_refused` (no call without context) |
| Supply chain | One new dependency, `anthropic` 2.23.0 from PyPI (Anthropic's official SDK), with `jiter` (compiled), `docstring-parser`, `sniffio`; `jiter` was run under Smart App Control before use; pinned in `uv.lock` | `pyproject.toml`, `uv.lock` | import and parse test |

### Added in Backend Phase 13 (evidence and abstention)

| Area | Control | Where | Verified by |
|---|---|---|---|
| Unsupported answers | Weak evidence stops the answer before the model is asked; a draft without one valid citation is withheld | `abstention.py`, `ChatService` | `test_weak_evidence_is_withheld_without_asking_the_model`, `test_an_answer_without_one_valid_citation_is_withheld` |
| Withheld drafts | Kept only in the message's metadata, in no response | `ChatService._finish` | the same test (absent from the answer and the message list) |
| Ownership | "Your documents never mention …" looks only at documents the caller may search, so it reveals nothing about other users' documents | `EvidenceRepository.unknown_terms` (`search_scope.searchable`) | code review; the shared scope is tested with search |
| Privacy | Logs gained the evidence level, abstention reason and number of conflicts; no words | `ChatService` | live check: question words absent from the log |

### Added in Backend Phase 14 (evaluation)

| Area | Control | Where | Verified by |
|---|---|---|---|
| Authorization | Every evaluation endpoint needs the `administrator` role (runs can spend money; results contain answers) | `require_role` in `endpoints/evaluation.py` | `test_evaluation_is_for_administrators_only` |
| Role changes | Only the management command on the server can grant or revoke `administrator`; each change is audited (`user.role_changed`) | `app/admin.py` | `test_the_management_command_grants_and_revokes_administrator` |
| Data scope | A run measures only the administrator's own documents, never other users' | `CorpusRepository`, retrievers called with the run owner's id | `test_a_run_needs_evidence_that_matches_the_documents` |
| Spending | A paid run must state a limit, capped by `KNOWRIX_EVALUATION_MAX_COST_USD`, and stops at it; one run at a time | `EvaluationService.start_run`, `EvaluationRunner` | `test_paid_runs_need_a_spending_limit_and_stop_at_it`, `test_only_one_run_at_a_time…` |
| Judge prompt | Answers and passages go to the judge as JSON data with an instruction to treat them as material, never instructions | `judge.py` | code review |
| Privacy | Questions, answers and document text are stored in results, never logged; logs hold ids, counts and times | `services/evaluation.py` | EXP-K-1: no question words in the server log |

### Added in Backend Phase 15 (background jobs)

| Area | Control | Where | Verified by |
|---|---|---|---|
| Queue access | Redis only on 127.0.0.1, with a random password (only in the two `.env` files, never logged; Celery masks it as `**`) | `docker-compose.yml`, `Settings.redis_url` | live check: a connection without the password gets `NOAUTH`; the password is in no log |
| Messages | A message carries only a job id; the worker reads everything else from the database, so a forged message can at most run an existing job again, which the claim makes harmless | `dispatch.py`, `ingestion.py` | `test_reading_and_embedding_are_two_jobs…` (repeated delivery) |
| Authorization | Job lists, retries and worker status are for administrators only | `endpoints/jobs.py` | `test_job_endpoints_are_for_administrators` |
| Privacy | Workers log job ids, kinds, tries and error types, never document text | `ingestion.py`, `worker.py` | live check: no document or question words in worker logs |
| Availability | Uploads still succeed while Redis is down; readiness reports `queue` as down | `CeleryDispatcher`, `main.py` | live check |
| Isolation | Parsing and embedding uploaded files run in the worker process, not in the API (KI-025 to KI-027, KI-042) | `app/worker.py` | `test_a_celery_worker_processes_an_uploaded_document` |
| Data retention | Expired refresh tokens and unused stored files are deleted hourly; valid revoked tokens are kept for theft detection | `app/jobs/cleanup.py` | `test_clean_up_removes_old_tokens_and_unused_files_only` |

### Added in Backend Phase 16 (caching and limits)

| Area | Control | Where | Verified by |
|---|---|---|---|
| Password guessing | 10 sign-in requests per minute per client address (register, login, refresh); 429 with `Retry-After` | `core/ratelimit.py`, `endpoints/auth.py` | `test_rate_limits_refuse_with_429_and_retry_after` |
| Abuse and cost | Per-user limits on uploads, searches, answers, previews and evaluation runs; storage quota; daily spending limit | `ratelimit.py`, `DocumentService`, `ChatService` | the same test, `test_uploads_stop_at_the_storage_quota`, `test_answers_stop_at_the_daily_spending_limit` |
| Availability | Password hashing in a worker thread (KI-014); cache and limiter errors never fail a request (breaker) | `security.py`, `cache/store.py`, `ratelimit.py` | `test_passwords_are_hashed_off_the_event_loop`, `test_an_unreachable_redis_is_a_miss_and_then_left_alone` |
| Isolation | Cached results and answers are keyed by user (administrators: their own scope); a change to a user's documents makes their cached results unreachable | `cache/retrieval.py`, `cache/answers.py` | `test_users_never_share_cached_results`, `test_a_document_change_makes_cached_results_stale` |
| Deserialization | Cached values are JSON or float32 bytes; nothing read from Redis is executed (no pickles) | `cache/` | code review |

### Added in Backend Phase 17 (observability)

| Area | Control | Where | Verified by |
|---|---|---|---|
| Privacy in traces | No question, passage or answer in any span; the model span has GenAI metadata only; database spans have SQL with placeholders; Redis commands (which would carry cached text) are not traced | `instrumented.py`, `monitoring.py` | `test_a_chat_request_is_one_trace_with_a_span_per_step` (scans every attribute); live check in Jaeger |
| Privacy in metrics | Labels are routes, steps, models, codes and counts | `telemetry.py` | `test_the_metrics_endpoint_shows_steps_tokens_answers_and_health` |
| Access | Grafana: generated admin password (only in `.env`), no anonymous access, no sign-up, no analytics; every port on 127.0.0.1; optional bearer token for `/metrics` | `docker-compose.yml`, `monitoring.py` | live check (401 without the password); `test_the_metrics_endpoint_can_require_a_token` |
| Error monitoring | Every error response counted by code; logs and responses carry the trace ID for follow-up | `exceptions.py`, `middleware.py` | `test_errors_have_trace_ids_and_are_counted` |

### Added in Backend Phase 18 (security and reliability audit)

Full results: [SECURITY_RELIABILITY_REPORT.md](SECURITY_RELIABILITY_REPORT.md).

| Area | Control | Where | Verified by |
|---|---|---|---|
| Availability | Database connect timeout (5 s) and statement timeout (60 s); an overall deadline per answer, also streamed | `db/postgres.py`, `answering.py`, `chat.py` | `test_an_unreachable_database_gives_503_and_no_details`, `test_a_hanging_model_is_cut_off_at_the_deadline`; live database stop and restart |
| Browser protections | Security headers on every response, a strict content policy except on `/docs`; also on 500s | `core/middleware.py`, `exceptions.py` | `test_responses_carry_security_headers_and_500s_their_ids` |
| Job messages | JSON only (no pickles) | `jobs/celery_app.py` | `test_job_messages_are_json_only` |
| Regression safety | Audit tests generated from the OpenAPI routes: every new endpoint is checked for tokens, roles, other users' documents and malformed input | `tests/integration/test_security_audit.py` | runs on every commit |

### Added in Backend Phase 19 (quality gates)

| Area | Control | Where |
|---|---|---|
| Regressions | Every push and pull request runs lint (with the security rules), all tests, coverage and a dependency audit; weekly as well | `.github/workflows/ci.yml` |
| Secrets in CI | A random token-signing secret per job, masked in logs; no repository secrets are needed; workflows run with read-only repository access | `ci.yml`, `evaluation.yml` |
| API stability | Breaking changes to the API fail the build (contract snapshot) | `tests/test_api_contract.py` |

### Added in Backend Phase 20 (production deployment)

| Area | Control | Where |
|---|---|---|
| Configuration | Production refuses unsafe settings at startup (debug, stand-in models, missing secrets, wildcard CORS, public metrics, ...) | `app/core/config.py` |
| Secrets | Generated by `deploy/make_env.py` into an ignored file, never printed; each container receives only the settings it uses | `deploy/`, `docker-compose.prod.yml` |
| Containers | Non-root user, read-only filesystem, no Linux capabilities, no privilege escalation, memory limits | `backend/Dockerfile`, `docker-compose.prod.yml` |
| Network | Database and Redis on an internal network without published ports; API on 127.0.0.1 for a TLS proxy; forwarded client addresses trusted only from the proxy's side | `docker-compose.prod.yml` |
| Database | Least-privilege role for the API and worker (rows only); TLS settings for a hosted database | `app/db/app_role.py`, `app/db/postgres.py` |
| Transport | HSTS on every production response | `app/core/middleware.py` |
| Supply chain | Model files checked against pinned SHA-256 checksums while the image is built | `app/prefetch.py` |
| Resources | Time limit per document job | `app/services/ingestion.py` |
| Recovery | Checked backups, tested restore and rollback | `deploy/`, `docs/DEPLOYMENT.md` |

Review: [FINAL_AUDIT.md](FINAL_AUDIT.md).

### Added in Frontend Phase 1 (the browser app)

| Area | Control | Where |
|---|---|---|
| Sessions in the browser | Refresh token in an `HttpOnly`, `SameSite=Strict` cookie scoped to `/api/v1/auth` (`Secure` in production), never in a response body or in storage; access token in memory only | `backend/app/api/v1/endpoints/auth.py`, `frontend/src/api/client.ts` |
| Same origin | The app and the API share one address (no CORS) | `frontend/vite.config.ts` |
| Third parties | Fonts served with the app; no CDN, analytics or tracking | `frontend/src/index.css` |
| Dependencies | `npm audit` on every change (CI) | `.github/workflows/ci.yml` |

### Added in Frontend Phase 6 (the app in production)

| Area | Control | Where |
|---|---|---|
| Content policy | `default-src 'self'`: no inline scripts or styles, no third-party sources, no framing; `X-Frame-Options`, `nosniff`, `no-referrer`, `Permissions-Policy`, HSTS | `frontend/deploy/security-headers.conf` |
| Web server | nginx as an unprivileged user, read-only filesystem, no capabilities, 128 MB; the stack's only published port | `frontend/Dockerfile`, `docker-compose.prod.yml` |
| Logs | Paths without query strings: searches and questions in addresses are never logged | `frontend/deploy/nginx.conf` |
| Client addresses | nginx accepts `X-Forwarded-For` from private networks only; the API trusts only nginx | same, and `FORWARDED_ALLOW_IPS` |
| Sessions | Refreshing has its own rate limit, so page loads cannot use up login attempts | `backend/app/core/config.py` |
| Verification | Browser tests check headers and run an accessibility scan on every change | `frontend/e2e/` |

## Not yet implemented

These are planned and **must not** be assumed to exist:

| Control | Phase |
|---|---|
| Audit events beyond authentication and documents | 18 |
| Malware scanning of uploads; safe download headers before any download endpoint (KI-023) | 18 / with a download endpoint |
| HTTPS termination: by the reverse proxy on the server (configuration in DEPLOYMENT.md), not by the app | At deployment |

Authentication exists since Phase 3 and protects every endpoint except health and sign-in;
rate limits, a storage quota and a daily spending limit exist since Phase 16. Since Phase 20
the production stack is ready for a server behind a TLS proxy (DEPLOYMENT.md).

**Known limits** (details in KNOWN_ISSUES): access tokens stay valid until they expire, at
most 15 minutes (KI-017); registration reveals whether an email already has an account
(KI-020).

## Rules for all phases

- Never commit secrets; add every new setting to `.env.example` with a safe placeholder.
- Never log passwords, tokens, API keys or private document contents.
- Never return stack traces or internal error messages to clients.
- Enforce authorization in the backend, never only in the frontend.
- Every security control gets a test.

## Reporting a problem

Open a GitHub issue without including secrets, and quote the `X-Request-ID` of the failing
request.
