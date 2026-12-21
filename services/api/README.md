# Brasaland Supplier Directory API

A lightweight backend for Brasaland's internal supplier directory. The API provides supplier registration, listing and filtering, rate updates with audit timestamps, and supplier status management.

## Technologies

- Python 3.11+
- FastAPI for HTTP endpoints and interactive API documentation
- Pydantic for request/response validation
- TinyDB for lightweight JSON-file storage
- uv for dependency and command management
- pytest for automated tests

Supplier records are persisted in the repository-root `data/suppliers.json` file. The database is generated and populated by the seeder; Git ignores it. Authentication users and profiles are stored separately in `data/auth.json` by default.

## Install dependencies

From this directory (`services/api`):

```bash
uv sync
```

This installs the project and its development dependency group, including pytest and httpx.

## Seed the supplier database

Run the manual seeder with:

```bash
uv run seed
```

Seeding also runs automatically when the API starts. Existing supplier records are left unchanged; missing seed records are inserted unless their name and country are recorded as intentionally deleted.

When the `DELETE /suppliers/{id}` endpoint removes an original seeded supplier, its name and country are saved in the separate `deleted_seed_suppliers` TinyDB table in the same `data/suppliers.json` database file. The seeder checks this table, so repeated manual seeding and server restarts do not restore intentionally deleted seed suppliers. Deleting a supplier that was not part of the original seed list does not add an exclusion.

## Start the FastAPI server

From `services/api`:

```bash
uv run uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

The API is then available at `http://127.0.0.1:8000`.

## Local authentication and email setup

From `services/api`, copy `.env.example` to `.env` and replace the placeholders locally:

```bash
cp .env.example .env
```

Keep `.env` out of Git. Set a unique, high-entropy `SECRET_KEY`; configure `RESEND_API_KEY` with an API key from your Resend account and `RESEND_FROM_EMAIL` with a sender address on a domain verified in that account. Set `PASSWORD_RESET_FRONTEND_URL` to the locally reachable backoffice origin, normally `http://localhost:5173`. The reset link is built by appending `/reset-password?token=...` to this base URL. Set `PASSWORD_RESET_EXPIRE_MINUTES` to a positive integer if the 30-minute default is not appropriate.

Resend restricts testing-mode email delivery to the account's own email address. To send recovery email to other recipients, verify a sending domain with Resend and use a sender address on that verified domain. Do not use a real recipient list for development testing until this sender setup is complete.

From the repository root, install and start the frontend in a separate terminal:

```bash
cd uis/backoffice
npm install
npm run dev
```

Open `http://localhost:5173`. The development server proxies `/api/*` to the local API at `http://127.0.0.1:8000`; start that backend separately using the command above. For the local recovery flow, the API needs working Resend configuration and the frontend URL setting described above. To verify a production frontend bundle, run `npm run build` from `uis/backoffice`.

## Authentication configuration

The API requires a signing secret to issue and validate access tokens. Set configuration in the process environment or in an untracked `services/api/.env` file. Start from `.env.example` and replace the placeholder secret with a securely generated, high-entropy value; never commit the real `.env` file or share its contents.

| Variable                        | Required           | Default                                       | Description                                                                     |
| ------------------------------- | ------------------ | --------------------------------------------- | ------------------------------------------------------------------------------- |
| `SECRET_KEY`                    | Yes                | —                                             | Secret used to sign HS256 access tokens. The API fails closed if it is missing. |
| `ACCESS_TOKEN_EXPIRE_MINUTES`   | No                 | `30`                                          | Positive integer lifetime for access tokens.                                    |
| `AUTH_DATABASE_PATH`            | No                 | Repository `data/auth.json`                   | Location of the separate TinyDB database for users and profiles.                |
| `FRONTEND_ORIGINS`              | No                 | `http://localhost:3000,http://localhost:5173` | Comma-separated CORS origins.                                                   |
| `RESEND_API_KEY`                | For email delivery | —                                             | Resend API key used to send password-recovery messages. Keep it secret.         |
| `RESEND_FROM_EMAIL`             | For email delivery | —                                             | Sender address on a domain verified with Resend.                                |
| `PASSWORD_RESET_EXPIRE_MINUTES` | No                 | `30`                                          | Positive integer lifetime for password-reset links.                             |
| `PASSWORD_RESET_FRONTEND_URL`   | For email delivery | —                                             | Trusted HTTP(S) frontend base URL used to construct the reset link.             |

Keep the signing key out of source control, logs, screenshots, and support messages. Rotate it if it may have been exposed; rotating it invalidates tokens signed with the old key. Protect database files because they contain password hashes and personal profile data.

## Authentication endpoints

| Method   | Path                    | Authentication | Description                                                                                                                                                                                                         |
| -------- | ----------------------- | -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `POST`   | `/users`                | Public         | Register an account; optional profile fields are `name`, `phone`, and `address`. New accounts receive the `user` role.                                                                                              |
| `POST`   | `/auth/login`           | Public         | Exchange credentials for a bearer access token. Accepts JSON (`email`, `password`) or OAuth2 form fields (`username` as the account email, `password`).                                                             |
| `POST`   | `/auth/forgot-password` | Public         | Request a recovery email. The response is generic whether or not the account exists.                                                                                                                                |
| `POST`   | `/auth/reset-password`  | Public         | Set a new password with a valid reset token supplied in the JSON body.                                                                                                                                              |
| `POST`   | `/auth/change-password` | Bearer token   | Change the authenticated user's password after verifying the current password.                                                                                                                                      |
| `GET`    | `/auth/me`              | Bearer token   | Return the current public user information and linked profile.                                                                                                                                                      |
| `GET`    | `/users`                | Admin          | List users.                                                                                                                                                                                                         |
| `GET`    | `/users/{user_id}`      | Owner or admin | Read a user.                                                                                                                                                                                                        |
| `PUT`    | `/users/{user_id}`      | Owner or admin | Update email; only admins may change roles. Admins may change another user's password, but no user may change their own password through this endpoint. Admin password updates invalidate outstanding reset tokens. |
| `DELETE` | `/users/{user_id}`      | Owner or admin | Delete a user and linked profile.                                                                                                                                                                                   |
| `GET`    | `/profiles/me`          | Bearer token   | Read the current user's profile.                                                                                                                                                                                    |
| `PUT`    | `/profiles/me`          | Bearer token   | Partially update the current user's profile (`name`, `phone`, `address`).                                                                                                                                           |

Passwords are stored as bcrypt hashes, never as plaintext. Access tokens are signed JWTs whose subject is the user's UUID and which expire. Missing or invalid credentials return `401`; a valid user attempting a disallowed cross-user or role operation receives `403`. Public user responses do not include password hashes.

All users, including administrators, change their own password with `POST /auth/change-password`, which requires a bearer token and verifies the current password. `PUT /users/{user_id}` rejects attempts to change the authenticated user's own password; administrators may use it to change another user's password, and those changes invalidate all outstanding password-reset tokens for the target account. The password recovery flow is `POST /auth/forgot-password` (sends email when a matching active account exists) followed by `POST /auth/reset-password` (accepts `token` and `new_password` in JSON). Reset links expire after `PASSWORD_RESET_EXPIRE_MINUTES` (30 minutes by default) and are single-use: successful reset consumes the submitted token and invalidates the account's other outstanding reset tokens. All password entry points enforce a maximum of 72 UTF-8 bytes, matching bcrypt's password input limit.

The backoffice provides the corresponding routes: `/forgot-password` requests a recovery email, `/reset-password` accepts the emailed link, and `/account/change-password` is available to signed-in users. The reset token appears in the reset page's query string so the frontend can submit it to the API. The reset page sets a `no-referrer` policy, but production infrastructure must also avoid recording query strings in access logs, analytics, traces, error reports, or other telemetry.

## Production security limitations

- TinyDB is a JSON-file store and does not provide database transactions. Password writes and reset-token invalidation use a shared lock and best-effort rollback, but this is not a substitute for transactional storage under failure or multi-host deployment. Move authentication state to a transactional database before production scale-out.
- The API does not implement request rate limiting for login, recovery-email requests, or password-reset attempts. Add appropriately scoped throttling and abuse monitoring at the application or trusted edge before production exposure.
- Serve the API and frontend only over HTTPS in production, and configure trusted origins and Resend's verified sender domain accordingly.
- Reset URLs carry a single-use credential in the query string. Never log or retain sensitive query strings; redact the `token` parameter in proxies, web servers, observability, analytics, and support tooling. Avoid sharing reset URLs and clear them from browser history where possible.

Supplier endpoints are also bearer-token protected:

| Method   | Path                     | Description                                                      |
| -------- | ------------------------ | ---------------------------------------------------------------- |
| `POST`   | `/suppliers`             | Create a supplier.                                               |
| `GET`    | `/suppliers`             | List suppliers, optionally filtered by `country` and `category`. |
| `GET`    | `/suppliers/{id}`        | Retrieve a supplier.                                             |
| `PATCH`  | `/suppliers/{id}/rate`   | Update a supplier's rate.                                        |
| `PATCH`  | `/suppliers/{id}/status` | Update a supplier's status.                                      |
| `DELETE` | `/suppliers/{id}`        | Delete a supplier.                                               |

The backoffice supports registration and bearer-token authentication, as well as the password recovery and change-password pages documented above. Password reset tokens are submitted to the API in a JSON request body; they are not used as API authentication tokens.

## Run automated tests

```bash
uv run pytest
```

The automated suite includes expired-token rejection coverage. The milestone's **10 manual tests passed**; expired-token behavior was verified through automated tests rather than counted as a manual test.

## Available endpoints

| Method   | Path                     | Description                                                                       |
| -------- | ------------------------ | --------------------------------------------------------------------------------- |
| `POST`   | `/suppliers`             | Create a supplier (`201 Created`).                                                |
| `GET`    | `/suppliers`             | List suppliers; optionally filter with `country` and `category` query parameters. |
| `GET`    | `/suppliers/{id}`        | Retrieve one supplier.                                                            |
| `PATCH`  | `/suppliers/{id}/rate`   | Update a positive rate and its `updated_at` audit timestamp.                      |
| `PATCH`  | `/suppliers/{id}/status` | Activate or suspend a supplier.                                                   |
| `DELETE` | `/suppliers/{id}`        | Delete an erroneous supplier record.                                              |

Successful reads and updates return `200 OK`; missing suppliers return `404 Not Found`; invalid request data returns `422 Unprocessable Entity`.

## Swagger / OpenAPI documentation

With the server running, open the interactive Swagger UI at:

```text
http://127.0.0.1:8000/docs
```

The OpenAPI schema is available at `http://127.0.0.1:8000/openapi.json`.

To try protected routes in Swagger UI:

1. Register an account with `POST /users` if you do not already have one.
2. Click **Authorize** in Swagger UI. In the OAuth2 password-flow dialog, enter the account email in **username** and the password, then authorize. Swagger UI sends these credentials as form fields to `/auth/login` and attaches the resulting bearer token to protected requests.
3. Call protected endpoints. Use **Logout** in the authorization dialog when finished. Tokens expire according to `ACCESS_TOKEN_EXPIRE_MINUTES`.

Alternatively, call `POST /auth/login` directly with JSON credentials (`email`, `password`) and use its `access_token` as `Authorization: Bearer <access_token>` in an API client. Treat the token as a secret; do not share or commit it.
