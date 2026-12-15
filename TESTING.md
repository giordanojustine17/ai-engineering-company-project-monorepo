# Testing Plan

## Purpose and scope

This plan describes how to verify Brasaland authentication behavior at the application-business-logic level: account creation, sign-in, password recovery and changes, and current-user identity. Tests should check meaningful outcomes, safe error handling, and sensitive-data protections—not FastAPI, React, or other framework internals. Python endpoint test reorganization and focused frontend Jest tests are implemented; verification results are recorded below.

The plan covers six HTTP endpoints, the Python API implementation, and authentication-related TypeScript utilities. The test code exercises application behavior through HTTP requests and exported utility functions; the existing OpenAPI request-body contract test is intentionally retained as an explicit API-contract check.

All Python tests use the autouse `isolate_supplier_database` fixture in `services/api/tests/conftest.py`. It redirects `database.DEFAULT_DATABASE_PATH` to a per-test temporary file before application startup, isolating the lifespan supplier seeder and supplier routes. At teardown it asserts that the default supplier file's existence and bytes are unchanged.

## Authentication endpoint matrix

“Existing” refers to scenarios located in the repository during the AUTH-088 audit. “Planned” means work that remains to be done; it is not a claim that a test exists or has passed.

| Endpoint                     | Happy path                                                                                                                                              | Edge case                                                                                                                                                                                                                                                                            | Failure mode                                                                                                                                                                                                                                                                       |
| ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `POST /users` (registration) | **Existing:** creates a standard user and profile; response omits password/hash. This confirms the public contract and avoids credential disclosure.    | **Existing:** rejects privilege fields and overlong passwords. **Planned:** add malformed-email coverage if needed. These protect input boundaries and prevent public privilege escalation.                                                                                          | **Existing:** duplicate normalized email returns `409`; persistence layer also tests duplicate rejection. **Planned:** consider a safe response test for a mocked persistence failure. Duplicate handling avoids ambiguous accounts; safe failures avoid leaking internal details. |
| `POST /auth/login`           | **Existing:** successful JSON and OAuth2 form login returns a bearer token. This verifies supported client formats and the expected result.             | **Existing:** overlong passwords and unsupported content type are rejected safely. **Planned:** add a direct malformed/incomplete request-body case if useful. These check request-boundary behavior without exposing submitted credentials.                                         | **Existing:** unknown account, incorrect password, and inactive account return a generic `401`; a lookup failure is covered separately. Generic credential errors reduce account discovery risk.                                                                                   |
| `POST /auth/forgot-password` | **Existing:** a registered account gets a reset link containing a valid reset token. This checks the recovery workflow.                                 | **Existing:** unknown and known accounts receive the same confirmation; invalid email and untrusted reset frontend URL are tested. **Planned:** explicitly cover inactive-account behavior if that behavior is intended. This protects against account enumeration and unsafe links. | **Existing:** mocked email-provider and processing failures retain the generic response and avoid sensitive log/response content. This verifies that provider outages do not reveal account state or secrets.                                                                      |
| `POST /auth/reset-password`  | **Existing:** valid token changes the password, and other outstanding tokens are invalidated. This verifies the end-to-end recovery outcome.            | **Existing:** 72-byte password boundary, expired/invalid/tampered/used token rejection, concurrent submissions (only one may succeed), and unsupported content type rejection. Token reuse is therefore already exercised. These protect one-time credentials and password limits.   | **Existing:** invalid payloads and mocked update failures produce safe errors without exposing token/password values. This checks recovery behavior under invalid input and storage failure.                                                                                       |
| `POST /auth/change-password` | **Existing:** correct current password changes the account password and invalidates reset tokens. This verifies ownership and the intended effect.      | **Existing:** password boundary, reset-token-as-bearer rejection, attempted change of another account’s password, and unsupported content type rejection. These protect authorization and input handling.                                                                            | **Existing:** wrong current password, missing/invalid access token, invalid password, and mocked update failure. These ensure a failed attempt does not change credentials or reveal sensitive values.                                                                             |
| `GET /auth/me`               | **Existing:** authenticated request returns the current user and profile without password hash. This verifies identity resolution and response privacy. | **Existing:** an expired access token sent directly to this endpoint is rejected with `401` and a bearer challenge. Existing expiration checks also exercise shared security logic on a synthetic protected route.                                                                   | **Existing:** unauthenticated access is included in protected-route tests; current-user lookup failure has safe `500` coverage. These check access control and safe handling of backend failures.                                                                                  |

## Python test organization

Endpoint tests are organized in separate modules under `services/api/tests/`, reusing the isolated authentication-client fixture in `conftest.py` and adapting/moving current endpoint tests rather than duplicating them:

- `test_registration_endpoint.py` — `POST /users`
- `test_login_endpoint.py` — `POST /auth/login`
- `test_forgot_password_endpoint.py` — `POST /auth/forgot-password`
- `test_reset_password_endpoint.py` — `POST /auth/reset-password`
- `test_change_password_endpoint.py` — `POST /auth/change-password`
- `test_auth_me_endpoint.py` — `GET /auth/me`

User-management tests remain separate in `test_user_management_endpoints.py`. A shared bearer-header helper is in `auth_test_helpers.py`.

Keep cross-cutting or lower-level tests in their existing modules where appropriate: `test_security.py`, `test_auth_database.py`, `test_email_service.py`, `test_user_models.py`, and `test_unexpected_errors.py`. These exercise security primitives, persistence, provider behavior, validation, and safe application error handling rather than duplicating endpoint tests.

## TypeScript authentication utility tests

The backoffice runs **Node’s built-in test runner** in `uis/backoffice/tests/auth.test.mjs` and a separate focused Jest suite for application authentication utilities. Preserve and continue running both suites; Jest is declared in `uis/backoffice/package.json` and configured in `uis/backoffice/jest.config.cjs`.

| Exported utility area                                                                                                                                                                                      | Existing Node-suite evidence                                                                                                                                                               | Jest suite coverage                                                                                                                                                                                                          |
| ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `src/auth.ts`: `setAccessToken`, `getAccessToken`, `clearAccessToken`, `onAuthUnauthorized`, `authenticatedFetch`                                                                                          | Storage, protected headers, external-origin handling, 401 cleanup/notification, and no-window behavior have tests.                                                                         | Jest checks token storage and storage exceptions; same-origin bearer headers; external-origin credential stripping; 401 clearing/notification and unsubscribe; network rejection; and callback exception isolation.          |
| `src/authApi.ts`: `AuthApiError`, `authApi.login`, `register`, `getCurrentUser`, `updateCurrentProfile`, `forgotPassword`, `resetPassword`, `changePassword`                                               | Existing tests exercise successful login, registration and request contracts; malformed responses, API/network errors, reset errors, and change-password authorization errors are covered. | Jest verifies successful response contracts and malformed success responses for all API methods, authenticated request behavior, safe HTTP/network/JSON failures, and that invalid login data does not store a token.        |
| `src/authSession.ts`: `AuthSessionManager` and exported session types                                                                                                                                      | Refresh success, concurrency, invalid credentials, temporary errors, logout, and session clearing are tested.                                                                              | Jest checks token validation, in-flight validation deduplication, invalid-token cleanup vs temporary-error preservation, no-token behavior, stop/unsubscribe, logout, user replacement, and unauthenticated update behavior. |
| `src/authFormActions.ts`: `RegistrationSignInError`, `registerAndLogin`                                                                                                                                    | Registration then login and login failure without retrying account creation are tested.                                                                                                    | Jest covers registration/login success, registration failure short-circuiting, login failure without re-registering, and the error type.                                                                                     |
| `src/passwordPolicy.ts`: `passwordByteLength`, `validatePasswordLength` and exported constants                                                                                                             | ASCII and multibyte UTF-8 boundaries and over-limit form behavior are tested.                                                                                                              | Jest checks UTF-8 byte length, exactly-at-limit acceptance, over-limit rejection, and empty input.                                                                                                                           |
| `src/resetPasswordUrl.ts`: `removeResetTokenFromUrl`                                                                                                                                                       | Token removal while preserving other URL state is tested.                                                                                                                                  | Jest checks token removal while retaining other query/hash state and no-op behavior when there is no token.                                                                                                                  |
| `src/app/completeAuthentication.ts`: `AuthenticationCompletionError`, `completeAuthentication`, `completeAuthenticationWithFeedback`                                                                       | Validated-user success, rejected refresh, malformed user, no redirect on failure, and feedback cleanup are tested.                                                                         | Jest checks authentication completion with/without feedback, success/failure behavior, feedback cleanup, and prevents navigation on refresh failure.                                                                         |
| `src/app/logout.ts`: logout helpers                                                                                                                                                                        | Existing Node coverage exercises logout cleanup and feedback.                                                                                                                              | Jest verifies `logoutAndNavigate` and `logoutWithFeedback`, including cleanup and navigation behavior.                                                                                                                       |
| `src/components/LoginForm.tsx`: `loginErrorMessage`; `src/components/RegisterForm.tsx`: `registrationErrorMessage`, `registrationFieldErrors`                                                              | Tests cover generic-safe login errors, duplicate-registration guidance, known-field mapping, and suppression of unexpected backend details.                                                | Jest covers recognized and unknown/sensitive error mapping and registration field extraction.                                                                                                                                |
| `src/components/ForgotPasswordForm.tsx`: `validateForgotPasswordEmail`; `src/components/ResetPasswordForm.tsx`: `validateResetPassword`; `src/components/ChangePasswordForm.tsx`: `validateChangePassword` | Tests cover valid and invalid email, password/confirmation mismatch and byte limits, and missing/mismatched change-password fields.                                                        | Jest directly checks valid and invalid form inputs, including confirmation mismatch and password length boundaries.                                                                                                          |
| `src/accountProfileActions.ts`: `validateProfile`, `toProfilePayload`, `profileFieldErrors`                                                                                                                | —                                                                                                                                                                                          | Jest checks valid and whitespace-only names, trimmed/null payload mapping, allowed field-error mapping, and ignoring unrelated error details.                                                                                |

`authSession.test.ts` also verifies that unsubscribing prevents subsequent listener notifications and repeated `start()` calls do not duplicate unauthorized subscriptions or user validation.

Jest tests should focus on user-visible/application business decisions (such as whether a session is cleared, an API error is safely mapped, or navigation is withheld), not React or framework internals.

## Running tests and coverage

For commands shown with `cd`, start at the repository root (`ai-engineering-company-project-monorepo`); the `cd` line names the working directory in which the actual test/build command runs. The results below include the final cleanup verification; rerun the listed commands after any subsequent edits.

### Python API tests

From the repository root, with the test command running in `services/api/`:

```bash
cd services/api
uv run pytest
```

`pytest`, `httpx`, and `pytest-cov>=7.1.0` are declared in the Python development dependencies (`services/api/pyproject.toml`). The `--no-sync` flag uses the already-synced project environment.

### Authentication coverage

The minimum requirement is **at least 70% coverage of `routes.auth`** (`services/api/routes/auth.py`). The authentication coverage command is:

```bash
cd services/api
uv run --no-sync pytest tests/ --cov=routes.auth --cov-report=term-missing --cov-fail-under=70
```

Supplementary reporting should include registration and supporting authentication modules. Registration is implemented in `routes.users`; supporting behavior lives in `security` and `auth_database`:

```bash
cd services/api
uv run --no-sync pytest tests/ \
  --cov=routes.auth \
  --cov=routes.users \
  --cov=security \
  --cov=auth_database \
  --cov-report=term-missing
```

The supplementary command reports the selected modules together; its aggregate percentage does not establish 70% for each module. The required gate above applies specifically to `routes.auth`.

### Existing Node test suite

From the repository root, with the test command running in `uis/backoffice/`:

```bash
cd uis/backoffice
npm test
```

This uses the existing `node --test` runner through `tsx`; it does not require Jest.

### Jest authentication utility suite

Jest, `ts-jest`, `@types/jest`, and `jest-environment-jsdom` are declared in `uis/backoffice/package.json`; the CommonJS Jest config and test-only browser polyfills are `uis/backoffice/jest.config.cjs` and `uis/backoffice/jest.setup.ts`. The existing `npm test` Node runner remains unchanged. From the repository root, run:

```bash
cd uis/backoffice
npx jest --coverage
```

The Jest suite is organized into eight files under `uis/backoffice/__tests__/`: `accountProfileActions.test.ts`, `auth.test.ts`, `authApi.test.ts`, `authSession.test.ts`, `authFormActions.test.ts`, `passwordPolicy.test.ts`, `resetPasswordUrl.test.ts`, and `authenticationHelpers.test.ts`. Jest excludes the existing `.mjs` Node tests; keep running `npm test` separately so both suites are exercised. `npx tsc --noEmit` checks the application TypeScript project. The application config excludes the Jest-only test tree and its setup file; Jest/ts-jest transpiles the test modules with diagnostics disabled, so this command does **not** typecheck the Jest tests. Coverage includes the exported auth business helpers, not full React component rendering, so aggregate component-file coverage is intentionally low and is not a measure of validator/helper coverage alone. Polyfills in `jest.setup.ts` are test-only and are not application behavior.

From `uis/backoffice/`, run the application typecheck and production build separately:

```bash
npx tsc --noEmit
npm run build
```

The Jest suite can also be typechecked separately without changing either TypeScript config. From `uis/backoffice/`, run:

```bash
npx tsc --noEmit --incremental false --module commonjs --moduleResolution node --jsx react-jsx --strict --esModuleInterop --skipLibCheck --target ES2017 --lib dom,dom.iterable,esnext --types jest,node jest.setup.ts __tests__/*.test.ts
```

This explicit check includes the Jest setup and all eight Jest test files; it is separate from both the app-only typecheck and Jest’s transpile-only execution.

### Verified frontend results (AUTH-088 Phase 3B)

Commands were run from `uis/backoffice/`:

| Command                        | Result                                                                                                                                                                |
| ------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `npm test`                     | **56 passed, 0 failed** in the existing Node test suite.                                                                                                              |
| `npx jest --coverage`          | **8 suites passed, 56 tests passed**; `.mjs` Node tests were not collected. Overall coverage: **56.53% statements, 41.94% branches, 65.34% functions, 59.31% lines**. |
| `npx tsc --noEmit`             | Completed successfully with no diagnostics for the application TypeScript project; Jest test files are excluded.                                                      |
| Standalone Jest test typecheck | The explicit `npx tsc` command above passed for `jest.setup.ts` and all eight `__tests__/*.test.ts` files.                                                            |
| `npm run build`                | Next.js production build succeeded; compilation, app TypeScript step, page generation, and finalization passed.                                                       |

Key utility coverage (statements / branches / functions / lines): `accountProfileActions.ts` **100 / 81.81 / 100 / 100%**; `auth.ts` **89.13 / 55 / 100 / 97.43%**; `authApi.ts` **70.45 / 58.9 / 90.47 / 84.5%**; `authFormActions.ts` **100 / 0 / 100 / 100%**; `authSession.ts` **91.52 / 77.77 / 88.23 / 94%**; `passwordPolicy.ts` **100% across all metrics**; `resetPasswordUrl.ts` **88.88 / 50 / 100 / 100%**; `completeAuthentication.ts` **86.11 / 60 / 100 / 90.62%**; and `logout.ts` **100% across all metrics**. Component modules containing the separately tested exported helpers have low whole-file statement/line coverage because component rendering and event-handler internals are outside this utility-suite scope.

`npm audit --json` reported **19 moderate, 0 high, and 0 critical** vulnerabilities in the dependency tree. Findings include direct development-tool dependencies `jest` and `ts-jest` and transitive Jest tooling/glob advisories. `npm audit --omit=dev --json` reported **zero production dependency vulnerabilities**. No remediation was applied. There was no pre-Jest audit baseline in this phase, so the audit result is reported as the current dependency state, not attributed wholly to the newly added packages. No API or email calls are made by the Jest tests; fetch is mocked or isolated from external systems.

## AI-assisted development findings

The AUTH-088 repository audit found substantial authentication tests in the original `services/api/tests/test_user_auth_endpoints.py`, with supporting coverage in security, persistence, email-service, and unexpected-error test modules. All 41 original test definitions—including decorators and assertion statements—were compared as normalized Python ASTs against relocated definitions; no original test was missing or differed. The shared client fixture moved to `conftest.py`, and the bearer-header helper moved to `auth_test_helpers.py`. The six endpoint and user-management split modules contain the original 41 tests plus five added regression cases. Existing scenarios cover duplicate registration, generic forgot-password responses for unknown accounts, mocked email delivery failures, expired reset tokens, reset-token reuse, and concurrent reset attempts. The JSON/form login OpenAPI request-body assertion remains as `test_login_openapi_documents_json_and_oauth2_form_request_bodies`.

The audit identified **expired access-token behavior against `GET /auth/me`** as a gap: `test_security.py` verified expiration through a synthetic protected endpoint, not the real `/auth/me` response. Phase 2B added a deterministic expired JWT request to `/auth/me` and asserts `401` plus a bearer challenge. The five statements missed in the user-provided baseline were inspected: malformed frontend URL parsing, unsupported content type for login, and unsupported content type for reset/change password. Focused tests now cover each branch; the malformed-URL test confirms a generic response and safe logging.

The audit also found that the frontend already had one authentication-related Node test file, `uis/backoffice/tests/auth.test.mjs`, using Node’s built-in test runner. In the separately approved Phase 3B, Jest, `ts-jest`, and `@types/jest` were added with a focused utility suite; the original Node suite remains separate and unchanged. Targeted Jest additions cover account-profile transformations and session listener/lifecycle behavior. Python project configuration declares `pytest-cov`.

The application lifespan calls `seed_suppliers()`, which otherwise uses the default supplier JSON path. The autouse test fixture redirects that path to a temporary per-test store and asserts the default file is unchanged. After both requested Python runs, `data/suppliers.json` retained SHA-256 `d3cc4c4b63d7be79d67a1c4bd1bb03c803437d91a7925b5d5f183ea20fe3ecf8`, matching the recorded pre-run checksum.

### Verified Python results (AUTH-088 Phase 2B)

All commands were run from `services/api/` with Python 3.12.16 and the project environment:

| Command                                                                                   | Result                                                                                                                      |
| ----------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| `uv run pytest`                                                                           | **228 passed**, one Starlette `TestClient`/httpx deprecation warning; 65.25 seconds.                                        |
| `uv run --no-sync pytest --cov=routes.auth --cov-report=term-missing --cov-fail-under=70` | **228 passed**; `routes/auth.py`: **145 statements, 0 missed, 100%**; 70% minimum gate passed. Same warning; 66.05 seconds. |

Supplementary missed lines reported by coverage were `routes/users.py` 60, 77, 94, 120, 122, 130; `security.py` 50–51, 53, 86, 93–94, 96, 113, 148, 177, 181, 188–189, 200–201, 228–229; and `auth_database.py` 43–45, 54, 58, 92, 153, 157, 227, 231, 238, 248–260, 287, 296, 303–310, 356, 361–363, 414, 444, 451, 455, 468, 470–471, 480–487. The required gate applies only to `routes.auth`; supplementary coverage is informational and was not expanded into unrelated test work.
