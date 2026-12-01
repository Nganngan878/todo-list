# Authentication

## Run and try the API

Install the requirements, then add a persistent key to the local `.env` file
(do not replace the database settings already in that file):

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Set the output as `SECRET_KEY` and configure `ACCESS_TOKEN_EXPIRE_MINUTES`.
For local development only, the app generates an ephemeral key if none is set;
tokens created with that key stop working when the process restarts. Other
environments require an explicitly configured key.

Start the API from the project directory:

```bash
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs` to try the endpoints:

1. `POST /auth/register` creates a regular user and returns only public fields.
2. `POST /auth/login` accepts the existing JSON body (`email`, `password`).
   `POST /auth/token` accepts OAuth2 form fields (`username`, `password`);
   either username or email can be used there.
3. Use **Authorize** in Swagger with the `/auth/token` credentials, then call
   `GET /auth/me` or a `/todos` endpoint.
4. Requests without a valid token receive `401`. A user can only read or change
   their own tasks.

Registration never accepts a role. To grant admin access, use a trusted
database connection to update that account's `users.role` to `admin`; do not
expose role assignment through a public endpoint.

For an existing database, apply `migrations/001_add_user_role.sql` once before
using the updated API. New databases get the role column from the model.

Run the API tests with:

```bash
PYTHONPATH=. pytest -q tests/test_create_todo.py
```
