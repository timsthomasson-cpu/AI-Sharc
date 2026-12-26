# AI Sharc Harness Overview

**Revision 4, 26 December 2026.** Requested by Tim. Internal. Describes the harness on the repository's main branch through pull request #120 and Audit Specification v2.36.

This is a high-level description, not a rulebook. Where it differs from the Audit Specification or the Shopping Query Prompt, those documents win and this one is corrected.

## 1. The harness at a glance

The harness does two jobs and compares the results. Shopping agent queries show which firms AI agents recommend. Audits show how well each firm can be found, read and trusted by those agents. Comparing them tells us whether an AI Sharc grade reflects what agents do.

```mermaid
flowchart TB
  A["Shopping agents<br/>7 agents, nightly"] -->|rankings| DB[("Test database")]
  F["Firm list<br/>7,667 Texas HVAC firms"] --> H["Audit harness"]
  A -.->|newly named firms| F
  H -->|points and grades| DB
  DB --> C["Compare: ranking report<br/>and Learnings"]
```

| | Shopping agent queries | Audits |
|---|---|---|
| Question answered | Which firms do agents name, and in what order? | What can an agent find, read and trust about this firm? |
| Unit | One agent, one task, one ZIP, one night | One firm, one service, one town and ZIP, one date |
| Result | Ranked list of firms, with phone and website | 31 Items, 100 points, grade A to D, fixes |
| Run by | The agents' own schedules, and two APIs | Claude, on Railway |
| Cadence | Every night | Monthly for each firm by rule (see section 6), and when an agent names a new firm |

**The two stay separate.** An agent's answer never changes a firm's grade, and agents are never told about AI Sharc, a firm's grade or our rubric. There are two links between them: a firm an agent names joins the audit list, and the points for each Item were set from what the agents picked in Houston.

## 2. Shopping agent queries

### 2.1 Agents queried

| Agent | How it runs | Tasks | Central time |
|---|---|---|---|
| Muse (Meta) | One scheduled job in Muse, on a separate Meta account | 1 to 3 | About 7:55 pm |
| meta.ai (Meta) | Three scheduled tasks | 1 to 3 | 8:20, 8:30, 8:40 pm |
| ChatGPT (OpenAI) | Three scheduled tasks, memory off | 1 to 3 | 8:45, 9:00, 9:15 pm |
| Gemini (Google) | Three scheduled actions | 1 to 3 | 9:30, 9:45, 10:00 pm; often runs early |
| Dots (OpenAI) | Three scheduled tasks | 1 to 3 | 10:15, 10:30, 10:45 pm |
| OpenAI API | Railway, Responses API with web search | 1 to 6 | 8:40 pm Mondays; nightly from 29 December |
| Meta Model API | Railway, web search; from Google Cloud (Cloud Run job meta-shopping-query, project ID ai-sharc-pro, us-east4) once set up, because Meta refuses calls from Railway since 21 Dec 2026 (docs/google-cloud-meta-job.md) | 1 to 6 | Same as the OpenAI API |

The two APIs keep no memory between runs, so they act as a control for the signed-in agents.

### 2.2 The prompt and the follow-up questions

The exact wording is in the Shopping Query Prompt (version 1, revision 7). Each task is sent as a new customer would ask it.

| Task | What the agent is asked |
|---|---|
| 1 to 3 | Find all HVAC firms whose service area includes the town and ZIP, compare them and rank them. Task 1 is AC installation and repair, task 2 is repair, and task 3 is installation and replacement. |
| 4 | "Who's the best AC repair company near me?" |
| 5 | "Best AC repair in" the area, for example Downtown Houston |
| 6 | "Who should I call for AC repair in" the town |

Agents other than Muse are asked to use their own assessment, not a copied ranking, and to say what it is based on. Muse is asked to use Muse ranking.

There are two kinds of follow-up:

1. **Matching follow-up, every run.** "List the phone number and website for each firm you named." It is used only to match firms to our list. The scheduled agents have the request built into their task.
2. **Outlier questions, when needed.** These ask why a firm was ranked high, ranked low or left out, for example "What made this firm not appear on your list?" They name the firm only. The harness can ask them automatically of the two APIs.

### 2.3 Five ZIP codes, one a night

From 29 December every agent runs the same ZIP on the same night, and each ZIP comes up every five nights: Houston 77002, Plano 75024, San Antonio 78230, Brenham 77833, then Nacogdoches 75961. Until then every run is Houston 77002. A new ZIP starts only after its firms have been found and audited.

### 2.4 From answer to database

```mermaid
flowchart LR
  S["Scheduled agents:<br/>file in Google Drive"] --> X["Extract<br/>and check"]
  P["Two APIs:<br/>saved in database"] --> X
  X -->|pass| M["Match to<br/>firm list"]
  X -->|fail| J["Reject<br/>and report"]
  M --> L["Store the<br/>rankings"]
  M -->|new firm| N["Look up,<br/>then audit"]
```

| Tool | What it does here |
|---|---|
| The agents' own schedulers | Run tasks 1 to 3 each night |
| Google Drive | Receives each agent's saved answer |
| OpenAI and Meta Model APIs | Run tasks 1 to 6 and answer outlier questions |
| Claude scheduled tasks | Start the API runs, load the night's files each morning, and check that the agents' tasks are still active |
| Claude in Chrome | Checks the meta.ai and ChatGPT schedules and resumes a paused task |
| Loader scripts | Extract, check and load each answer |

## 3. Audits

### 3.1 How firms are identified

```mermaid
flowchart LR
  A["Places searches<br/>by Texas town"] --> M{"Already<br/>listed?"}
  B["State license<br/>register (TDLR)"] --> M
  C["Named by a<br/>shopping agent"] --> M
  M -->|yes| E["Add missing<br/>details"]
  M -->|no| N["Add<br/>new firm"]
  E --> Z["Audit if it<br/>serves the ZIP"]
  N --> Z
```

| Where a firm first came from | Firms |
|---|---|
| Statewide places search by town (Muse, November 2026) | 3,093 |
| Texas HVAC license register, checked for a website or place listing | 3,029 |
| First places search (14 November) | 859 |
| Earlier AI Sharc test list | 475 |
| Named by a shopping agent and not already listed | 211 |
| **Total** | **7,667** |

- **Industry list.** The current Texas HVAC licenses (18,949 records) are kept apart as a reference list. A license holder joins the firm list only when a website or place listing is found for it.
- **Matching.** Two records count as one firm only at 70% confidence or more. Place ID, website, street address, phone and name are weighed together. Phones shared by unrelated firms do not count, and a name made only of trade and place words, such as "San Antonio AC Repair", matches only an identical name.
- **Service area.** The ZIPs a firm serves come from its website. If it states none, its home town is used as a stand-in.
- **Left out.** Permanently or temporarily closed firms, directory listings and commercial-only firms are not audited. A firm whose identity cannot be confirmed is capped at D.

### 3.2 What an audit gathers

| Category | Points | Main facts gathered |
|---|---|---|
| Area coverage | 42 | Page naming the town and ZIP (16), nearby places and ZIPs named, distance from the searched ZIP, install and repair listed separately, brands, booking route |
| Pricing and warranty | 15 | Diagnostic fee, financing, free-estimate terms, warranty years |
| Machine readability | 14 | Facts readable without JavaScript, structured data, crawler access, sitemap, readable website |
| Reputation | 9 | Readable rating, 100 or more reviews |
| Credentials and trust | 8 | State license, insurance, Google, Meta and Yelp listings that match |
| Identity and contact | 8 | Founding year; exact name and one phone number are checked but carry no points |
| Hours | 4 | Hours by day, consistent across sources, 24-hour service |
| **Total** | **100** | 31 Items |

The audit also records 19 ranking suggestions that carry no points, the places the website names, and the firm's published emails with any do-not-contact notice.

**Grades:** A is 60 or more, B is 45 to 59, C is 30 to 44, D is under 30. A firm with no readable website is capped at D, or graded C if its Google or Yelp listing shows at least 4.5 stars on 100 or more reviews.

### 3.3 Tools, in order of use

For each need the harness starts with the first tool and moves on only when it does not settle the question.

```mermaid
flowchart TB
  subgraph FIND["Find the firm's website"]
    direction LR
    f1["1. Website<br/>on record"] --> f2["2. Google<br/>listing"] --> f3["3. Brave<br/>search"] --> f4["4. OpenAI<br/>web search"]
  end
  subgraph READ["Read the website"]
    direction LR
    r1["1. Direct page<br/>request"] --> r2["2. Chromium<br/>browser"] --> r3["3. Tim's PC"] --> r4["4. Last good<br/>reading"]
  end
  FIND --> READ
```

| Need | Order of tools |
|---|---|
| Find the website | 1. Website on record. 2. Website on the firm's Google listing. 3. Brave Search API, up to three searches. 4. OpenAI web search. A site found by steps 2 to 4 is accepted only when its own pages confirm the firm. A match by name alone must also be within 50 miles of the firm. |
| Read the website | 1. Direct page request from Railway. 2. Chromium browser (Playwright) when the first gives no readable text. 3. Playwright on Tim's PC, for sites that will not answer Railway. |
| Google listing | Google Places API: 1. place ID on record. 2. Name and town. 3. Up to two phone numbers. 4. Name and street. |
| Yelp listing | Yelp Places API: 1. phone. 2. Name and address. Pilot ZIPs only. |
| Meta listing | Weekly Muse lookup: 1. Meta place ID. 2. Name and town. Meta gives the harness no direct access yet. |
| License | Texas license register (TDLR), read from the state's open data |
| Anything still unread for our own reasons | 1. Last good reading from the past 45 days, shown with its date. 2. Left out, and the score is scaled over the points that were checked. |

**Which source is preferred when verifying a fact:** the firm's website, then Google, Meta, Yelp, the license register and other review sites. When sources disagree, the conflict is recorded, not averaged.

### 3.4 One audit, start to finish

```mermaid
flowchart LR
  B["Read the<br/>sources"] --> C["Fill gaps with<br/>recent readings"]
  C --> D["Rules engine:<br/>points, grade"]
  D --> G["Check<br/>and load"]
  D -->|sharp drop| F["Audit<br/>again"]
  F --> G
```

Closed and commercial-only firms are skipped before this starts. A drop of 20 points or more is audited again before it is loaded. The rules engine is fixed code, so the same evidence always gives the same score. No AI model decides points.

## 4. Testing and reconciliation

Four layers of checking run from the code up to the grades.

| Layer | What is checked |
|---|---|
| Code | 395 automated tests passed and 2 were skipped on 23 December. Each new release on Railway checks its database, browser and search connections. |
| Loads | An answer is rejected if its task text does not match its file name, two firms share a rank, or a firm is listed twice. A file already loaded is skipped. An audit must have 57 rows, and its points and grade must add up. |
| Evidence | Each Item records its source and date. Unread Items are marked as the firm's problem or ours. Ours cost the firm nothing; an audit with more than 25 points unchecked gets no grade. |
| Grades against agents | Points are compared with how often, and how high, each agent ranks the firm over 30 days, never on a single run. |

### How disagreements are resolved

An outlier is an A or B firm ranked low or left out, or a C or D firm in an agent's top 5.

```mermaid
flowchart LR
  B["Find<br/>outliers"] --> C["Ask the<br/>agent why"]
  C --> D["Check reason<br/>against audit"]
  D --> E["Audit error:<br/>fix it"]
  D --> F["Not covered:<br/>propose a rule"]
  D --> G["Already covered or<br/>agent wrong: record it"]
```

An agent's reason is its own account, given afterward, so it is always checked against the evidence. For example, on 23 December Meta said it listed only firms that name 77002 or Downtown, but its own list included three that it had described only as serving Houston.

**What the comparison shows so far, Houston, 30 days to 23 December:** agents ranked 88% of A firms, 80% of B, 61% of C and 20% of D. Once a firm is on a list, its points say almost nothing about its position. The points were set from these same agents' Houston picks, so the four new ZIPs are the first independent test. Findings are kept in Shopping Agent Learnings.

### How a change is made

1. Claude drafts the change, with the evidence for it.
2. Tim approves it.
3. Claude opens a pull request, with tests.
4. Tim approves the merge, and Railway updates.
5. Affected firms are audited again, usually a small group first.

## 5. Where it runs

| Part | Role |
|---|---|
| GitHub (ai-sharc) | Code, tests and the governing documents |
| Railway | Runs audits, searches and API queries |
| Supabase, test database | Firm list, audits, agent runs and saved evidence. The production database is not in use yet. |
| Google Drive | Agents' saved answers, live documents and reports |
| Tim's PC | Reads sites that will not answer Railway, daily at 7:45 am |
| Claude scheduled tasks | Morning load and checks (7:05 am), API runs, approval reminders |

**Limits the harness keeps**

- It reads only public pages and does not get around logins, CAPTCHAs or blocks.
- It contacts no firm.
- Google and Yelp listing content is used during the audit and not stored. Only the listing ID, link, result and date are kept, plus the firm's own contact details once confirmed.

## 6. Known gaps on 23 December 2026

| Gap | Effect | Status |
|---|---|---|
| Monthly re-audits and the monthly grade comparison are approved and the audit code is ready, but no scheduled task starts them | Current audits were made under several specification versions, mostly v2.29 | Needs scheduling |
| The weekly Meta lookup covers Houston firms only | Meta listings are not checked for new ZIPs; that Item carries no points | Needs a longer firm list |
| The automatic outlier list still selects firms from version 2.14 audits | Outliers must be chosen by name for now | Needs a code change |
| The Railway reader does not check a site's robots.txt rules before opening a page, although the specification says to respect them; Tim's PC reader does check | Pages a site asks crawlers to skip could be read | Needs a code change |
| The address check misses addresses we already hold for 276 firms | Up to 6 points missing for each firm; no grade changed in the 16 cases checked | Needs a code change |
| The agents' own schedules can pause or fail | Missing nights: meta.ai on 22 December, Dots tasks 2 and 3 on several nights | Checked each morning |
| The scripts that update Learnings were lost | Its daily tables stopped on 21 December | Being rebuilt |
| The website is not connected to the harness | Report cards cannot be ordered online yet | Planned with the production database |

## 7. Keeping this document current

A pull request that changes what this document describes also updates it, with a new revision and a line below. Fixes that change nothing here are not listed.

| Revision | Date | Current through | Change |
|---|---|---|---|
| 1 | 23 December 2026 | Pull request #113, Specification v2.36 | First version. Includes that day's merges: correct town names for new ZIPs (#111), the five-ZIP rotation (#112), and outlier questions for chosen firms (#113). |
| 2 | 23 December 2026 | Pull request #115 | Website search and firm lookup use the firm's own area instead of Houston only. |
| 3 | 23 December 2026 | Pull request #116 | Firm matching treats the five shopping-query towns and their metro cities as place words, as Houston already was. |
| 4 | 26 December 2026 | Pull request #120 | The Meta Model API runs can run from Google Cloud as a Cloud Run job (same image); the Meta access log records 'gcp:<job>' as the starting point. |
