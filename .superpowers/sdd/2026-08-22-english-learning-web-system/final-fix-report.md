# Final whole-branch fix report

Base: `2fa0e4c97e093d417b896e9c7190627d17190ea5`

## Files

- `src/english_learning/api_errors.py`: map unexpected `OSError` request failures to a stable Chinese `persistence_error` JSON response and expose safe error categories to instrumentation.
- `src/english_learning/request_instrumentation.py`: log generated request ID, route operation name, duration, status, and error category without body, path parameters, headers, or response content.
- `src/english_learning/main.py`: install request instrumentation in the composed application.
- `web/src/api/client.ts`: retain validated `ApiError` envelopes while converting network and JSON parsing failures to safe Chinese errors.
- `tests/review/test_router.py`: cover review-save JSON error behavior and byte-for-byte file rollback.
- `tests/test_end_to_end.py`: cover stable translation/correction persistence failures and transaction cleanup.
- `tests/test_request_instrumentation.py`: cover deterministic success/error metadata plus dialogue, vocabulary, and API-key redaction.
- `web/src/api/client.test.ts`: cover non-JSON error/success responses and rejected network requests.
- `tests/storage/test_repository.py`: remove unused datetime imports.

## RED evidence

- Backend persistence regressions: 4 failures because status 500 used `text/plain; charset=utf-8` instead of the required JSON envelope.
- Instrumentation regression: collection failed with `ModuleNotFoundError: english_learning.request_instrumentation`.
- Frontend client regressions: 3 failures exposing raw `SyntaxError`/`TypeError` values.
- Compatibility RED after the first client implementation: 5 focused failures showed generic failures had become `ApiError`, bypassing the review page's contextual Chinese fallback contract.

## GREEN evidence

- Focused backend: 6 passed for persistence error responses, rollback, and request instrumentation.
- Focused frontend: 21 passed for shared client and review error handling.
- Existing `AppError`, API route, static fallback, 404, and 405 behavior remained covered by the full backend suite.

## Verification

- `PYTHONWARNINGS=error .venv/bin/python -m pytest -q`: 93 passed.
- `npm test` in `web/`: 31 passed across 6 files.
- `npm run build` in `web/`: TypeScript check and Vite production build succeeded.
- `.venv/bin/python -m compileall -q src tests run.py`: succeeded.
- `.venv/bin/python -m pip check`: no broken requirements.
- `npm --prefix web ls --all`: exit 0; dependency tree resolved (platform/feature optional dependencies remain intentionally absent).
- `git diff --check`: clean.

## Choices and concerns

- Only `OSError` receives the generic persistence envelope; `AppError` keeps its original code, message, and status, and unrelated unexpected exceptions are still re-raised.
- Instrumentation uses server-generated IDs and route names rather than raw URLs, so review item/vocabulary path values cannot enter logs. Injected clocks and ID factories keep timing tests deterministic.
- Server-validated JSON error envelopes remain `ApiError`; network/non-JSON failures are safe ordinary Chinese errors so feature pages can retain their more specific contextual fallback text.
- Transactions were not changed: analysis rollback remains in `commit_analysis`, and review state is not persisted when `save_wordbook` fails.
- No unresolved implementation concerns. The pip cache emitted a sandbox ownership warning, but dependency validation completed successfully.

## Commit

One `fix: stabilize failures and request logging` commit contains this report and all fixes. Because a Git commit cannot embed its own hash without changing that hash, the authoritative SHA is the `git rev-parse HEAD` value reported in the final handoff.
