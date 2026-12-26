# Meta API runs from Google Cloud (option 3)

**Why.** Since 21 Dec 2026 the Meta Model API lists no models and refuses every model when it is called from Railway (both regions), while calls from Google Cloud addresses listed all 12 models (meta access log, 23 Dec). Tim chose to run the weekly Meta queries from Google Cloud if Meta has not fixed it by 1 Jan (24 Dec), and created the project on 26 Dec.

**What runs.** The same harness image as Railway (`harness/Dockerfile`), as a Cloud Run **job** called `meta-shopping-query` in project `ai-sharc-prod`, region `us-east4` (Virginia). It runs `RUN_TASK=meta_shopping_query` for `hvac-houston-77002-t1` to `t6` and writes to the test database exactly as the Railway run does (`staging.api_returns`, `staging.meta_access_checks`). Nothing else moves: audits, OpenAI runs and everything else stay on Railway.

**Owner.** tim.thomasson@aisharc.com. Keys live only in Secret Manager; this repo holds no secret.

## One-time setup (Tim, in console.cloud.google.com, project ai-sharc-prod)

1. **Secret `META_API_KEY`** — the Meta Model API key (done 26 Dec).
2. **Secret `DATABASE_URL`** — Security → Secret Manager → Create secret, name `DATABASE_URL`, value = the test database connection string (the same value as Railway's `DATABASE_URL`: in Supabase, project *Test AI Sharc Orchestrator*, **Connect** → *Session pooler* URI, with the database password filled in). Test database only.
3. **Image repository** — Artifact Registry → Create repository: name `ai-sharc`, format Docker, mode Standard, location type Region, region `us-east4`.
4. **Permissions** — IAM & Admin → IAM. Find the principal ending `-compute@developer.gserviceaccount.com` (the Compute Engine default service account; new projects build and run with it) and give it these roles: *Cloud Run Admin*, *Service Account User*, *Artifact Registry Writer*, *Secret Manager Secret Accessor*, *Logs Writer*. (If that account is not listed, tick "Include Google-provided role grants".)
5. **Connect the repository** — Cloud Build → Triggers → region `us-east4` → *Connect repository* → GitHub (Cloud Build GitHub App) → sign in to GitHub as timsthomasson-cpu and allow access to `AI-Sharc` only.
6. **Create the trigger** — Cloud Build → Triggers → *Create trigger*: name `meta-job-deploy`, region `us-east4`, event *Push to a branch*, repository `AI-Sharc`, branch `^main$`, *Included files filter*: `harness/**`, `orchestrator/**`, `loader/**`, `deploy/gcp/**`; configuration *Cloud Build configuration file*, location `deploy/gcp/cloudbuild-meta-job.yaml`; service account = the Compute Engine default service account. Save, then press **Run** on the trigger once (branch main). The first build takes about 5–10 minutes and creates the job.

## Test (before any schedule)

7. Cloud Run → **Jobs** → `meta-shopping-query` → **Execute** → *Execute with overrides* → add environment variable `RUN_TASK` = `meta_access_check` → Execute. This only lists Meta's models and records where the call came from; it runs no shopping query. Claude then reads `staging.meta_access_checks`: the row should show `server_region` = `gcp:meta-shopping-query` and the models Meta lists.
8. If the models are listed, Claude asks Tim before the first real run (Execute without overrides: tasks 1 to 6, about 10 minutes) and loads the answers as usual.

## Weekly schedule (after the test passes, with Tim's yes)

9. On the job's page (Cloud Run → Jobs → `meta-shopping-query`) open **Triggers** → *Add scheduler trigger*: name `meta-weekly`, region `us-east4`, frequency `40 20 * * 1`, time zone America/Chicago (Mondays 8:40 pm, with the other weekly API runs), service account = the Compute Engine default service account. At the same time the Railway weekly run stops sending Meta (a change to that scheduled task, made only with Tim's yes).

## Cost

One run is about 10 minutes of 1 vCPU and 1 GiB, a few cents; builds run only when the harness changes on main. The project's budget alert covers it.
