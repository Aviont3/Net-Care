# Test accounts

There are no shared test passwords. Each developer creates accounts on their own local database, with passwords they choose. Passwords need at least 10 characters.

Never create these on a live server. For the live site, follow [docs/LAUNCH.md](docs/LAUNCH.md).

## Create a local admin

With the API running on your machine and no admin in the database:

```bash
curl -X POST http://localhost:8000/api/v1/auth/setup \
  -H "Content-Type: application/json" \
  -d '{"email": "admin@example.com", "password": "YOUR_PASSWORD", "first_name": "Local", "last_name": "Admin"}'
```

## Add staff and parents

Sign in as that admin, then add staff and enroll a family from the app. Enrolling a family creates the parent's invite.

## Forgot the local admin password

```bash
cd daycare-management-system/backend
python scripts/reset_admin_password.py admin@example.com
```

It asks for a new password and signs that account out everywhere.

## Browser tests

The Playwright tests create their own accounts in a throwaway database. See `daycare-management-system/frontend/e2e/README.md`.
