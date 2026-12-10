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

## Authentication configuration

The API requires a signing secret to issue and validate access tokens. Set configuration in the process environment or in an untracked `services/api/.env` file. Start from `.env.example` and replace the placeholder secret with a securely generated, high-entropy value; never commit the real `.env` file or share its contents.

| Variable                      | Required | Default                                       | Description                                                                     |
| ----------------------------- | -------- | --------------------------------------------- | ------------------------------------------------------------------------------- |
| `SECRET_KEY`                  | Yes      | —                                             | Secret used to sign HS256 access tokens. The API fails closed if it is missing. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | No       | `30`                                          | Positive integer lifetime for access tokens.                                    |
| `AUTH_DATABASE_PATH`          | No       | Repository `data/auth.json`                   | Location of the separate TinyDB database for users and profiles.                |
| `FRONTEND_ORIGINS`            | No       | `http://localhost:3000,http://localhost:5173` | Comma-separated CORS origins.                                                   |

Keep the signing key out of source control, logs, screenshots, and support messages. Rotate it if it may have been exposed; rotating it invalidates tokens signed with the old key. Protect database files because they contain password hashes and personal profile data.

## Authentication endpoints

| Method   | Path               | Authentication | Description                                                                                                                                             |
| -------- | ------------------ | -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `POST`   | `/users`           | Public         | Register an account; optional profile fields are `name`, `phone`, and `address`. New accounts receive the `user` role.                                  |
| `POST`   | `/auth/login`      | Public         | Exchange credentials for a bearer access token. Accepts JSON (`email`, `password`) or OAuth2 form fields (`username` as the account email, `password`). |
| `GET`    | `/auth/me`         | Bearer token   | Return the current public user information and linked profile.                                                                                          |
| `GET`    | `/users`           | Admin          | List users.                                                                                                                                             |
| `GET`    | `/users/{user_id}` | Owner or admin | Read a user.                                                                                                                                            |
| `PUT`    | `/users/{user_id}` | Owner or admin | Update email/password; only admins can change roles.                                                                                                    |
| `DELETE` | `/users/{user_id}` | Owner or admin | Delete a user and linked profile.                                                                                                                       |
| `GET`    | `/profiles/me`     | Bearer token   | Read the current user's profile.                                                                                                                        |
| `PUT`    | `/profiles/me`     | Bearer token   | Partially update the current user's profile (`name`, `phone`, `address`).                                                                               |

Passwords are stored as bcrypt hashes, never as plaintext. Access tokens are signed JWTs whose subject is the user's UUID and which expire. Missing or invalid credentials return `401`; a valid user attempting a disallowed cross-user or role operation receives `403`. Public user responses do not include password hashes.

Supplier endpoints are also bearer-token protected:

| Method   | Path                     | Description                                                      |
| -------- | ------------------------ | ---------------------------------------------------------------- |
| `POST`   | `/suppliers`             | Create a supplier.                                               |
| `GET`    | `/suppliers`             | List suppliers, optionally filtered by `country` and `category`. |
| `GET`    | `/suppliers/{id}`        | Retrieve a supplier.                                             |
| `PATCH`  | `/suppliers/{id}/rate`   | Update a supplier's rate.                                        |
| `PATCH`  | `/suppliers/{id}/status` | Update a supplier's status.                                      |
| `DELETE` | `/suppliers/{id}`        | Delete a supplier.                                               |

Frontend authentication integration is deferred to a future milestone; the frontend is not currently expected to register, store, or attach bearer tokens.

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
