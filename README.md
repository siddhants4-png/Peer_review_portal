# Paper Portal

A self-hosted conference/journal peer-review portal: venue setup, roles
(Chair / Co-Chair / Reviewer / Author), paper submission, reviewer bidding,
conflict-of-interest checks, manual assignment, blind-mode-aware reviewing,
and a Chair-controlled decision release flow with email notifications.

## Roles

- **Chair** - one per venue. Appoints Co-Chairs and Reviewers, configures the
  venue (blind mode, deadlines, rubric), assigns papers, records and releases
  decisions.
- **Co-Chair** - appointed only by the Chair. Can appoint Reviewers, assign
  papers, and (if the Chair allows it in venue settings) record/release
  decisions. Cannot appoint or remove other Co-Chairs.
- **Reviewer** - bids on papers, declares conflicts of interest, reviews
  assigned papers.
- **Author** - anyone who submits a paper; the Author role is granted
  automatically on submission.

A Chair or Co-Chair can also hold the Reviewer role on the same venue at the
same time.

## Local development

Requires Python 3.12+. No Docker or PostgreSQL needed for local dev - it runs
on SQLite by default.

```bash
python -m venv venv
./venv/Scripts/activate        # Windows
pip install -r requirements.txt

cp .env.example .env           # then edit DEBUG=True etc.

python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Visit `http://127.0.0.1:8000/`. Log in as the superuser, click **+ New
Venue** to create a conference/journal and invite its Chair by email. If
that email doesn't have an account yet, the console (dev email backend)
prints an invite link that lets them set a password.

Run the test suite (covers the role/permission matrix - the highest-risk
part of this app):

```bash
python manage.py test
```

## Configuration

All configuration is via environment variables (see `.env.example`):

- `DATABASE_URL` - unset for SQLite (dev), or a `postgres://...` URL in
  production.
- `EMAIL_*` - unset uses the console backend (prints emails instead of
  sending them); set `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`
  plus host/user/password for real delivery (Gmail, SendGrid, Mailgun, etc.).
- `AWS_STORAGE_BUCKET_NAME` + `AWS_*` - unset stores manuscripts on local
  disk; set these to use S3-compatible object storage (AWS S3, Cloudflare
  R2, DigitalOcean Spaces) in production.

## Deployment

A `Dockerfile` and `docker-compose.yml` are included. `docker-compose up`
runs the app behind Gunicorn with a Postgres database, migrating on start.
For a managed cloud host (Render, Railway, Fly, etc.), build the same
Dockerfile, attach a managed Postgres database, and set the environment
variables above directly on the platform (not via a committed `.env`).

```bash
docker compose up --build
```

Then create a superuser inside the running container:

```bash
docker compose exec web python manage.py createsuperuser
```

## Notes / current scope

- Review rubric criteria (`ReviewCriterion`) are configured via
  `/admin/reviews/reviewcriterion/` for now - there's no dedicated Chair UI
  for it yet.
- Conference registration/payments, in-person program scheduling, and
  proceedings/DOI generation are intentionally out of scope - this covers
  the submission-to-decision peer review loop only.
