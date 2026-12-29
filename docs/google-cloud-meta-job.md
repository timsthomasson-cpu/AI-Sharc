# Meta API runs from Google Cloud (option 3)

**Why.** Since 21 Dec 2026 the Meta Model API lists no models and refuses every model when it is called from Railway (both regions), while calls from Google Cloud addresses listed all 12 models (meta access log, 23 Dec). Tim chose to run the weekly Meta queries from Google Cloud if Meta has not fixed it by 1 Jan (24 Dec), and created the project on 26 Dec.

**What runs.** The same harness image as Railway (`harness/Dockerfile`), as a Cloud Run **job** called `meta-shopping-query` in project ID `ai-sharc-pro` (display name ai-sharc-prod; not the separate "IA Sharc" project `ia-sharc-prod`), region `us-east4` (Virginia). It runs `RUN_TASK=meta_shopping_query` for tasks 1 to 6 of that night's ZIP (`QUERY_IDS=rotation`) and writes to the test database exactly as the Railway run does (`staging.api_returns`, `staging.meta_access_checks`). Nothing else moves: audits, OpenAI runs and everything else stay on Railway.

**Owner.** tim.thomasson@aisharc.com. Keys live only in Secret Manager; this repo holds no secret.

## One-time setup (Tim, in console.cloud.google.com, project ID ai-sharc-pro)

1. **Secret `META_API_KEY`** — the Meta Model API key (done 26 Dec).
2. **Secret `DATABASE_URL`** — Security → Secret Manager → Create secret, name `DATABASE_URL`, value = the test database connection string (the same value as Railway's `DATABASE_URL`: in Supabase, project *Test AI Sharc Orchestrator*, **Connect** → *Session pooler* URI, with the database password filled in). Test database only.
3. **Image repository** — done 26 Dec 2026: Artifact Registry repository `ai-sharc`, format Docker, mode Standard, location type Region, region `us-east4`.
4. **Permissions** — done 26 Dec 2026. This project has no Compute Engine default account, so a dedicated service account `ai-sharc-runner@ai-sharc-pro.iam.gserviceaccount.com` builds the image and runs the job. Its project roles: *Cloud Run Admin*, *Service Account User*, *Artifact Registry Writer*, *Secret Manager Secret Accessor*, *Logs Writer*. The build file deploys the job with `--service-account` set to it.
5. *(Done 26 Dec 2026: connection github-ai-sharc, AI-Sharc only.)* **Connect the repository** — Cloud Build → Triggers → region `us-east4` → *Connect repository* → GitHub (Cloud Build GitHub App) → sign in to GitHub as timsthomasson-cpu and allow access to `AI-Sharc` only.
6. *(Done 26 Dec 2026; first build f3d2893e succeeded.)* **Create the trigger** — Cloud Build → Triggers → *Create trigger*: name `meta-job-deploy`, region `us-east4`, event *Push to a branch*, repository `AI-Sharc`, branch `^main$`, *Included files filter*: `harness/**`, `orchestrator/**`, `loader/**`, `deploy/gcp/**`; configuration *Cloud Build configuration file*, location `deploy/gcp/cloudbuild-meta-job.yaml`; service account = `ai-sharc-runner`. Save, then press **Run** on the trigger once (branch main). The first build takes about 5–10 minutes and creates the job.

## Test (before any schedule)

7. *(Done 26 Dec 2026: 12 models listed from gcp:meta-shopping-query.)* Cloud Run → **Jobs** → `meta-shopping-query` → **Execute** → *Execute with overrides* → add environment variable `RUN_TASK` = `meta_access_check` → Execute. This only lists Meta's models and records where the call came from; it runs no shopping query. Claude then reads `staging.meta_access_checks`: the row should show `server_region` = `gcp:meta-shopping-query` and the models Meta lists.
8. *(Tim approved the weekly schedule 26 Dec; first run Monday 28 Dec.)* If the models are listed, Claude asks Tim before the first real run (Execute without overrides: tasks 1 to 6, about 10 minutes) and loads the answers as usual.

## Weekly schedule (after the test passes, with Tim's yes)

9. *(Done 26 Dec 2026; now kept in the build file.)* On the job's page (Cloud Run → Jobs → `meta-shopping-query`) open **Triggers** → *Add scheduler trigger*: name `meta-weekly`, region `us-east4`, frequency `40 20 * * 1`, time zone America/Chicago (Mondays 8:40 pm, with the other weekly API runs), service account = `ai-sharc-runner`. At the same time the Railway weekly run stops sending Meta (a change to that scheduled task, made only with Tim's yes).

## Cost

One run is about 10 minutes of 1 vCPU and 1 GiB, a few cents; builds run only when the harness changes on main. The project's budget alert covers it.

## Schedule and ZIPs are changed by pull request (Tim, 26 Dec 2026)

The build file holds the Cloud Scheduler trigger (`_SCHEDULER`, `_SCHEDULE`, `_TIME_ZONE`) and the query list (`_QUERY_IDS`). A merged pull request that changes them rebuilds the job and updates the schedule; no console visit is needed. `ai-sharc-runner` has the *Cloud Scheduler Admin* role for this (granted 26 Dec). Since the five-ZIP rotation (first night 29 Dec 2026) the file holds `_SCHEDULE: "40 20 * * *"` (every night at 8:40 pm Central) and `_QUERY_IDS: rotation` (tasks 1 to 6 for that night's ZIP, as on Railway). The trigger is still named `meta-weekly`, so the build updates it instead of adding a second one.
