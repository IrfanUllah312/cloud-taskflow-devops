# TaskFlow — Cloud Computing course project

Prepared for **Irfan Ullah**. A Python/Flask task management application with projects,
tasks, an overview dashboard, administrator sign-in, SQLite storage, and a public
database-aware `/health` endpoint. The repository contains independent Jenkins
and GitHub Actions pipelines that publish Docker Hub images and deploy to
the **same Linux Azure App Service**. Both cloud deployment paths have completed
successfully. Controlled CI failures, a new priority-filter release, and an actual
known-image Azure rollback have also been demonstrated.

Repository: https://github.com/IrfanUllah312/cloud-taskflow-devops

Application: https://irfan-taskflow-312-a884.azurewebsites.net

Container registry: https://hub.docker.com/r/irfanullah312/taskflow

The administrator password is stored in Azure application settings. It is not
included in Git or the submission archive. The Jenkins dashboard is private and
accessed through an authenticated SSH tunnel to the dedicated project VM.

## Run locally

Install Python 3.12 and Git. From this folder in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:ADMIN_PASSWORD = Read-Host 'Choose a lab password (at least 12 characters)'
$env:SECRET_KEY = .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
.\.venv\Scripts\python.exe app.py
```

Visit http://127.0.0.1:8000 and sign in with the password just configured. Do not
use the development server for public hosting. Docker uses Gunicorn instead.
No password or Azure credential is included in the source. Keep real secrets out
of command transcripts, screenshots, `.env` files in Git, and shell tracing.

## Application modules

1. **Projects:** create named projects and descriptions; view their task counts.
2. **Tasks:** create and delete tasks, set an owner and priority, update status,
   and combine status and priority filters.
3. **Overview:** project count, task count, in-progress count, completed count,
   and a recent task list, including a completion percentage.

## Tests and controlled failure

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
$env:DEMO_FAIL_TEST = '1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Remove-Item Env:DEMO_FAIL_TEST
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The middle run intentionally fails one assertion. The final run must pass.
CI also compiles sources, builds the container, starts it, and verifies `/health`.

## Container workflow

With Docker installed and its engine running (PowerShell):

```powershell
docker build -t taskflow:local .
docker run -d --name taskflow -p 8000:8000 -e ADMIN_PASSWORD -e SECRET_KEY -v taskflow-data:/home/data taskflow:local
docker logs taskflow
docker inspect taskflow
docker stop taskflow
docker rm taskflow
```

Publish after `docker login -u YOUR_USERNAME` (enter a Docker Hub access token at
the prompt, never in source):

```powershell
docker tag taskflow:local YOUR_USERNAME/taskflow:lab-v1
docker push YOUR_USERNAME/taskflow:lab-v1
# On another machine, configure ADMIN_PASSWORD and SECRET_KEY first:
docker pull YOUR_USERNAME/taskflow:lab-v1
docker run -d --name taskflow -p 8000:8000 -e ADMIN_PASSWORD -e SECRET_KEY -v taskflow-data:/home/data YOUR_USERNAME/taskflow:lab-v1
```

Use immutable release tags for deployments rather than overwriting `latest`.
The supplied pipelines generate `gha-<commit>-<run>` and
`jenkins-<commit>-<build>` tags.

## Pipeline files

| File | Purpose |
| --- | --- |
| `Jenkinsfile` | Checkout → dependencies → build → tests → container build/smoke test → publish → deploy → verify |
| `.github/workflows/ci.yml` | Push/PR tests and container validation; manual intentional-failure input |
| `.github/workflows/deploy.yml` | Successful main push CI → publish Docker Hub image → Azure OIDC → deploy and verify |
| `.github/workflows/recover.yml` | Redeploy a previously verified immutable tag |
| `.github/workflows/publish.yml` | Publish and pull/run the image on a separate fresh runner |
| `.github/workflows/availability.yml` | Scheduled public readiness checks every 30 minutes |
| `scripts/deploy.sh` | Shared App Service configuration, restart, exact-release verification |
| `scripts/verify.py` | Retry `/health`; require database readiness and expected release |
| `infra/provision.sh` | Reviewed, one-time Azure resource creation |

Deployment is initially gated by the `DEPLOY_ENABLED` repository variable. Set it
to `true` only after Azure, Docker Hub, credentials and the production environment
have been configured. CI itself needs no cloud secrets. A skipped deploy is not a
successful Azure deployment.

Follow [the setup and demonstration guide](docs/SETUP_AND_DEMO.md) for Azure,
Jenkins, GitHub collaboration, monitoring, recovery and the submission checklist.

## Configuration

| Variable | Purpose |
| --- | --- |
| `ADMIN_PASSWORD` | Required administrator password, at least 12 characters |
| `SECRET_KEY` | Stable random Flask session signing secret; required with secure cookies |
| `DATABASE_PATH` | Defaults locally to `instance/taskflow.db`; container uses `/home/data/taskflow.db` |
| `COOKIE_SECURE` | Set to `1` for Azure HTTPS; use `0` for local HTTP |
| `APP_VERSION` | Immutable release identifier returned by `/health` |
| `DEPLOYED_BY` | `jenkins`, `github-actions`, `recovery`, or local label |

This is an academic single-administrator application. Use one App Service
instance and one Gunicorn worker with SQLite. Use a managed SQL database,
individual identities, login throttling and an identity provider before expanding
to a production multiuser system. Container replacement preserves data only when
the persistent `/home` mount is enabled; it is not a backup.

## Contribution record

Irfan Ullah is the only named student supplied. Implementation and documentation
were prepared with AI assistance. No teammates, peer reviews, or independent
student contributions are claimed. The course requires 3–4 students; add real
teammates and their actual issues, branches, reviews and commits before submission.
