# Setup, concepts and demonstration guide

## 1. Understand the delivery path

Continuous integration (CI) checks changes automatically: install dependencies,
validate the source, run tests, build an image, and smoke-test it. Continuous
delivery makes a tested release ready to deploy; continuous deployment promotes
it automatically when configured gates pass. A failed test must stop publication
and deployment. The same source application is used by both required pipelines.

GitHub hosts source and collaboration. A Docker client asks a Docker daemon to
build images and run containers; a registry stores image layers. Images are
templates and containers are running instances. Containers share the host kernel;
a virtual machine includes a separate guest operating system and typically uses
more memory and starts more slowly. A container volume or managed database stores
data beyond a container's lifetime.

Jenkins has a controller for scheduling and configuration and agents that execute
build steps. A Freestyle job configures build actions in the UI; a Pipeline job
keeps orchestration in a versioned Jenkinsfile. GitHub Actions uses event-triggered
YAML workflows, jobs, runners and steps. Jobs are parallel unless dependencies or
concurrency controls require ordering; steps in a job run in order. GitHub-hosted
Ubuntu runners provide disposable environments; Jenkins agents need maintenance.

## 2. Git and collaboration

The repository URL is https://github.com/IrfanUllah312/cloud-taskflow-devops.
The following are real commands to use in your own checkout; do not invent team
contributions or claim a peer review performed by the author.

```bash
git init -b main
git add .
git commit -m "Add TaskFlow application and automated tests"
git remote add origin https://github.com/IrfanUllah312/cloud-taskflow-devops.git
git push -u origin main
git clone https://github.com/IrfanUllah312/cloud-taskflow-devops.git
cd cloud-taskflow-devops
git fetch origin
git pull --ff-only
git branch
git switch -c feature/task-filter
# Make and test a meaningful source change.
git add app.py templates/tasks.html tests/test_app.py
git commit -m "Add status filter to the task board"
git push -u origin feature/task-filter
git status
git log --oneline --graph --all
# Open a PR, obtain a real teammate review, then merge through GitHub.
git switch main
git pull --ff-only
```

Create Issues for application modules, tests, Docker, Jenkins, Azure, and report
evidence. Assign actual members; use one branch per issue. Add acceptance criteria,
link PRs with `Closes #N`, and use a GitHub Project board with Todo, In progress,
In review, and Done. A teammate should inspect correctness and test evidence
before approving. Do not self-report an independent review.

### Simulated merge conflict

Perform in an isolated practice checkout to avoid breaking the submitted app:

```bash
git switch -c demo/conflict-a
echo "Deployment owner: application team" > conflict-demo.txt
git add conflict-demo.txt
git commit -m "Assign application deployment owner"
git switch main
git switch -c demo/conflict-b
echo "Deployment owner: infrastructure team" > conflict-demo.txt
git add conflict-demo.txt
git commit -m "Assign infrastructure deployment owner"
git merge demo/conflict-a
# Expected: add/add conflict. Inspect conflict-demo.txt and git status.
# Replace markers with a reasoned resolution, e.g. a shared deployment owner.
echo "Deployment owner: application and infrastructure teams" > conflict-demo.txt
git add conflict-demo.txt
git commit -m "Resolve deployment ownership merge conflict"
git status
git log --oneline --graph --all
```

`git checkout` can select a branch; `git switch` is used here for clarity. `fetch`
updates remote tracking references without changing your working branch; `pull`
fetches and integrates; `push` uploads commits. `add` stages, `commit` records a
snapshot, and `merge` combines histories and may require conflict resolution.

## 3. Azure hosting and authentication

Use an authorized subscription. Azure App Service provides managed web hosting
and fits this small application; an Azure VM gives operating-system control but
requires more patching and maintenance. Azure Container Apps is another hosting
option, but this project targets Linux App Service to satisfy the assigned choice.

`infra/provision.sh` creates a resource group, a Linux B1 plan with one worker,
and a container web app. B1 is billable: review the portal estimate and obtain an
approved budget before running it. A resource group organizes related resources;
an App Service plan controls compute and cost; the web app runs the container.
Resource group deletion later removes everything inside it, so do not delete a
group shared with unrelated work.

In Azure Cloud Shell Bash, set `AZURE_RESOURCE_GROUP`, `AZURE_WEBAPP_NAME`,
`DOCKERHUB_USERNAME`, `INITIAL_TAG`, and `LOCATION`; securely set `SECRET_KEY`
and `ADMIN_PASSWORD` without printing them. First publish the initial image.
Then run `bash infra/provision.sh`. Prefer entering secrets through the portal
settings or a protected local shell session with history disabled. Do not capture
the secret-entry screen. Restrict both deployment identities to the web app scope
using the Website Contributor role. Additional one-time resource-creation rights
belong to the infrastructure operator, not the ongoing deployment identities.

The public frontend serves HTTPS on port 443. App Service forwards requests to
container port 8000 (`WEBSITES_PORT`). HTTPS-only, secure cookies, `/health`,
Always On, container logs, and the persistent `/home` mount are configured.
Store the database under `/home/data/taskflow.db`. Back it up separately.
This lab uses a public Docker Hub image, so App Service requires no registry token
to pull it. For a private image, configure a read-only Docker Hub token in the
App Service container registry settings; never place it in the Dockerfile or URL.

### GitHub Actions OIDC

Create a user-assigned managed identity with a federated credential. The exact
subject must match the token GitHub presents; this account uses immutable owner
and repository IDs in that subject:

```json
{
  "name": "taskflow-github-production",
  "issuer": "https://token.actions.githubusercontent.com",
  "subject": "repo:IrfanUllah312@154457581/cloud-taskflow-devops@1515411666:environment:production",
  "audiences": ["api://AzureADTokenExchange"]
}
```

Create a GitHub environment named `production` restricted to main; configure
reviewers if the account/plan supports them. In repository Actions variables set
`DOCKERHUB_USERNAME`, `AZURE_RESOURCE_GROUP`, `AZURE_WEBAPP_NAME`,
`AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`, and finally
`DEPLOY_ENABLED=true`. Add `DOCKERHUB_TOKEN` as a secret with image push access.
OIDC exchanges a short-lived GitHub identity token for an Azure token; no Azure
client secret is stored in GitHub. The subject must exactly match the environment.

`CI` runs on pushes and PRs. Deployment follows a successful CI **push** on main
from this repository, checks out the tested commit, retests it, publishes the
image and verifies the new release. PR workflows do not receive deployment
credentials. Manual deployment also retests. Keep the deployment gate disabled
until these prerequisites are ready.

### Jenkins installation and agent

Install Docker and start a Jenkins LTS controller (on a dedicated lab host):

```bash
docker volume create jenkins_home
docker run -d --name jenkins --restart unless-stopped \
  -p 127.0.0.1:8080:8080 -p 127.0.0.1:50000:50000 \
  -v jenkins_home:/var/jenkins_home jenkins/jenkins:lts-jdk21
docker exec jenkins cat /var/jenkins_home/secrets/initialAdminPassword
```

Do not include the setup password in screenshots. Access localhost:8080, finish
setup, and install Pipeline, Git, Credentials Binding, Pipeline Stage View and Timestamper
plugins. Use a Linux agent labeled `docker-azure` with Git, Python 3.12, venv,
Docker CLI/engine, and Azure CLI. A Docker socket grants substantial host access;
do not expose it to untrusted builds or run arbitrary external PRs on this agent.
Run the agent on an Azure VM with a managed identity scoped to the target web app,
which lets `az login --identity` use a short-lived identity without stored secrets.
A non-Azure Jenkins agent needs an independently configured supported federation
or a protected service principal credential; the provided Jenkinsfile specifically
expects the Azure VM managed identity.

Add a Jenkins username/password credential ID `dockerhub`: Docker Hub username
and access token. Add a GitHub checkout credential only if the repository is
private. Create a Pipeline project using Pipeline script from SCM, Git, branch
`*/main`, the repository URL and `Jenkinsfile`. The supplied branch gate also
supports a Multibranch Pipeline. Allow trusted main to publish/deploy. Set build parameters for Docker
Hub namespace, resource group, and web app. Match the GitHub Actions target exactly.
SCM polling every five minutes is supplied, so a public Jenkins endpoint is not
required. Alternatively expose Jenkins through authenticated HTTPS and configure
the GitHub webhook `/github-webhook/`. Both pipelines deploy sequentially during
the demo; their separate platform concurrency controls do not provide a shared
cross-platform lock. Avoid simultaneous Jenkins and GitHub deployments.

## 4. Required scenarios and screenshots

### A. Successful deployment

Change a visible heading, commit and push to main after PR review. Watch CI,
build, publish, deployment and exact-release verification. Open the public HTTPS
URL and `/health`. Capture the Jenkins stages, Actions run, Azure overview,
application page and health response. Repeat with the other pipeline against the
same App Service. Show distinct `deployed_by` and immutable release values.

### B. Failed build and repair

For Jenkins, build with `DEMO_FAIL_TEST=true`. For Actions, manually dispatch
`CI` with `fail_test=true`. One test must fail; later stages must not publish or
deploy. Capture the failed test and skipped downstream stages. Rerun with the
option false and capture success. To demonstrate an actual source-change failure,
on a `demo/failing-test` branch change the assertion in
`test_controlled_failure_demonstration` to an intentionally false assertion,
commit and push, then repair and push again. Do not merge the failing test.

### C. New release

Use the combined task priority/status filter as the release feature. Create an issue, implement on
a feature branch, test, submit a PR, obtain real review, merge, and verify the
filter on Azure after deployment. The source supplied here already contains the
feature. PR #8 added it after the initial Azure release; the feature was then
verified live and rolled back to the previous image before Jenkins redeployment.

### D. Recovery

Record a previously successful image tag before changing the app. If a deployment
fails, inspect CI logs, container startup logs, `/health`, and the current image.
Dispatch `Recover known-good release` with that tag; the workflow reuses the
published image without rebuilding and checks the release. Confirm the UI and
database are available. Application rollback does not revert database migrations;
this version has only initial idempotent schema creation. Preserve backups before
future schema changes. Capture recovery workflow success and the restored health
version. Rollback has not been proved until these checks succeed.

## 5. Monitoring and troubleshooting

```bash
az webapp log tail -g "$AZURE_RESOURCE_GROUP" -n "$AZURE_WEBAPP_NAME"
az webapp log deployment list -g "$AZURE_RESOURCE_GROUP" -n "$AZURE_WEBAPP_NAME"
az webapp config container show -g "$AZURE_RESOURCE_GROUP" -n "$AZURE_WEBAPP_NAME"
python scripts/verify.py "https://YOUR_APP_HOST" --version YOUR_RELEASE
```

Azure Monitor metrics include requests, response times and HTTP errors. Inspect
App Service Log stream and deployment diagnostics. Configure an availability
check for `https://HOST/health` using an Application Insights availability test
where supported, or an approved external scheduler running `verify.py`. Set an
alert for failures and an action group for the responsible operator. The supplied
verification script is a working basic availability check. `availability.yml`
runs it twice hourly using a GitHub-hosted runner and supports manual checks.
The manual check and Azure metric queries are retained in the project evidence.
No separate email/SMS action group or Application Insights resource is claimed.

| Symptom | Check and fix |
| --- | --- |
| 502/503 or startup timeout | Read container logs; confirm port 8000, required environment variables and image tag |
| Registry pull denied | Verify image visibility/name or configure a read-only registry token |
| OIDC login failure | Match issuer, environment subject, audience, tenant and client ID; check scoped role assignment |
| Old version still visible | Compare `/health` with expected release; inspect configured image; wait for restart |
| Data disappears | Confirm persistent `/home` enabled and DATABASE_PATH points there |
| SQLite permissions or locks | Confirm writable storage and single instance; stop concurrent writers; migrate to managed SQL for scale |
| Session lost after restart | Set stable SECRET_KEY; secure cookies require HTTPS |
| Failed test | Read the first assertion error; repair before publish/deployment |

## 6. Jenkins and GitHub Actions comparison

| Topic | Jenkins | GitHub Actions |
| --- | --- | --- |
| Definition | Versioned declarative Jenkinsfile | Versioned workflow YAML |
| Execution | Managed controller and agents | GitHub-hosted runner in this project |
| Trigger | SCM polling or GitHub webhook | Push, PR, completed CI and manual dispatch |
| Maintenance | Operator patches controller, plugins, agents | GitHub manages hosted runner infrastructure |
| Azure identity | Azure VM agent managed identity | GitHub OIDC federated credential |
| Portability | Broad SCM and on-premises integration | Close integration with repository, PRs and environments |
| Cost | Agent compute and administration | Runner usage depends on repository visibility and plan |
| Shared result | Docker Hub image deployed to one Azure App Service | Docker Hub image deployed to the same Azure App Service |

## 7. Final submission and oral demonstration

The mandatory deliverables are the GitHub URL, Docker Hub image URL, public Azure
URL, Dockerfile, Jenkinsfile, workflow files, real success/failure/deployment
screenshots, architecture diagram, both pipeline diagrams, technical report and
individual contribution details. Fill actual URLs only after successful runs.
Keep screenshots readable and redact secrets before insertion into the report.

Each student should explain app modules; show GitHub, branches, issues, PR reviews
and the Project board; explain Docker and both pipeline definitions; run each
pipeline; show Azure and the public app; push a visible change; demonstrate a
failed test and repair; recover a known-good image; explain monitoring and compare
the two CI/CD systems. A manual deployment or a pipeline definition alone does
not satisfy both mandatory successful automated deployments.

## Official references for setup

- Flask: https://flask.palletsprojects.com/en/stable/
- Git: https://git-scm.com/docs
- Docker concepts: https://docs.docker.com/get-started/docker-concepts/
- Jenkins Pipeline: https://www.jenkins.io/doc/book/pipeline/
- GitHub Actions: https://docs.github.com/en/actions
- Azure container configuration: https://learn.microsoft.com/en-us/azure/app-service/configure-custom-container
- Azure GitHub OIDC: https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-azure
- Azure managed identities: https://learn.microsoft.com/en-us/entra/identity/managed-identities-azure-resources/overview
- Azure Monitor: https://learn.microsoft.com/en-us/azure/azure-monitor/overview

Cloud UI and CLI interfaces change. These official links are provided for setup
verification; cloud deployment must be validated in the actual account.
