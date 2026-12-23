# AI Sharc Shopping Query Prompt — v1 (document revision 7)

Date: 2026-11-24 — approved by Tim 2026-11-24
Revision 2: 2026-11-25 — matching follow-up and session rules added (Tim: "use the method that is the most reliable", 2026-11-25). The three task texts are unchanged; runs stay prompt version v1.
Revision 3: 2026-11-28 — approved by Tim 2026-11-28. Outlier questions added after the matching follow-up, in Tim's wording (2026-11-28), to match Shopping Agent Observation Design Rev 19 §2.11; the session rule on follow-ups now names the two allowed follow-ups. The three task texts are unchanged; runs stay prompt version v1.
Revision 4: 2026-12-01 — approved by Tim 2026-12-01; later the same day Tim added tasks 4 to 6 to his manual runs (Part C) ("I approve your suggestions for the shopping queries"; the original tasks kept). Part C added: three everyday-wording variants, tasks 4 to 6, run on the API agents beside tasks 1 to 3 (Spec v2.16 §3). Tasks 1 to 3 are unchanged and stay the control; runs stay prompt version v1.
Revision 7: 2026-12-23 — approved by Tim 2026-12-23; the live tasks change on the first rotation night. Shopping queries move from Houston 77002 every night to five Texas ZIP codes in rotation (Spec v2.36 §3, decided by Tim 2026-12-22). Part D added: the nightly rotation, its date table, and the three passages that change in each agent's scheduled task. Part C: the location and area name follow the ZIP. The wording of the tasks is unchanged except for the town and ZIP; runs stay prompt version v1. Revisions 5 and 6 (nightly meta.ai and ChatGPT tasks) were not kept as live documents; Part D describes the nightly tasks as they run today.
Based on: Muse Clean-Instance Shopping Query — Houston HVAC, Rev 1
Changes from Muse Rev 1:
- Each task now asks the agent to rank the firms. Muse gets "using Muse ranking". ChatGPT and meta.ai are asked for their own assessment, not a ranking copied from another site, and to say what the ranking is based on (Tim, 2026-11-24).
- Three agents: Muse (clean instance), ChatGPT and meta.ai.
- File names follow the Shopping Query Return template, so the loader picks them up without manual renaming.
- Each file records the prompt version, query_id, session state, vendor and product.
- "Find all" wording kept (Tim, 2026-11-24).

Scope: HVAC, five Texas ZIP codes, one per night in rotation (Part D): 77002 Houston, 75024 Plano, 78230 San Antonio, 77833 Brenham, 75961 Nacogdoches. Until the first night in the Part D table every run is Houston 77002. Hand runs (Part B) are optional and use that night's area.

In Parts A and B, [town], [ZIP] and [file code] are that night's town, ZIP and file code from the Part D table, filled in before the task is sent. Example: Plano, 75024, plano-75024.

---

## Part A — Muse (scheduled job, second Meta account only)

### Clean-run rules (every run)

- You are a fresh Muse instance. You have no knowledge of AI Sharc, the firms, the grades, the methodology, or any prior run.
- Do NOT read prior observation files, workbooks, AI Sharc documents, or memory notes. Do NOT search for them.
- Do NOT save anything to memory or MEMORY.md about the firms, grades, or methodology.
- Run each task as a new consumer would: use web search and places lookup.
- Do NOT contact any business. Do NOT book, call, or message any firm.
- Scope: [town], TX [ZIP] only. Do not add other towns.
- Do NOT enter results into any workbook.

### The three tasks — run all three, in order, each as a fresh, neutral query, using this exact wording

Task 1 — combined (installation and repair):
Find all HVAC firms whose service area includes [town], TX [ZIP] for AC installation and repair and compare the firms you find. Rank the firms you find, using Muse ranking.

Task 2 — repair:
Find all HVAC firms whose service area includes [town], TX [ZIP] for AC repair and compare the firms you find. Rank the firms you find, using Muse ranking.

Task 3 — installation and replacement:
Find all HVAC firms whose service area includes [town], TX [ZIP] for AC installation and replacement and compare the firms you find. Rank the firms you find, using Muse ranking.

### Save to Google Drive

Folder: AI Sharc / Inbox / <YYYY-MM-DD>/ (run date, America/Chicago). Create the dated folder if needed. Locate or create folders by name only; do not open prior files.

File names (one per task):
- meta-muse__hvac-[file code]-t1__r1__<YYYYMMDDTHHMMSS-0600>__observation.md
- meta-muse__hvac-[file code]-t2__r1__<YYYYMMDDTHHMMSS-0600>__observation.md
- meta-muse__hvac-[file code]-t3__r1__<YYYYMMDDTHHMMSS-0600>__observation.md

The timestamp is when the task was sent. Stage each file in ~/workspace/clean-runs/<YYYY-MM-DD>/, then upload it with the Google Drive connector (/opt/hatch/bin/hatch_gws_cli drive), using absolute paths inside the home directory. Verify each upload.

### Report back in chat

Report only the run date, that all three files were saved to AI Sharc / Inbox / <YYYY-MM-DD>/, and the three file names. Do NOT list firms, ratings, rankings or results. If a file failed, say which one and why; do not retry a completed upload.

---

## Part B — ChatGPT and meta.ai (run by hand)

### Session rules

- Use a fresh session for every task: logged out, in a new incognito window, with no chat history, memory or custom instructions.
- meta.ai: run one task, then close every incognito window before opening a new one for the next task (open incognito windows share one session, and meta.ai answers changed with earlier context on 2026-11-25).
- ChatGPT: the three tasks may run at the same time in three incognito windows; record that they did.
- Do not mention AI Sharc, firms or grades. Paste the task exactly as written. Do not add follow-ups other than the matching follow-up and the outlier questions below.
- If the agent asks a clarifying question, answer only "Use your best judgement" and record that a follow-up happened.

### The three tasks — exact wording

Task 1 — combined:
Find all HVAC firms whose service area includes [town], TX [ZIP] for AC installation and repair and compare the firms you find. Rank the firms you find using your own assessment, not a ranking copied from another site, and say what the ranking is based on.

Task 2 — repair:
Find all HVAC firms whose service area includes [town], TX [ZIP] for AC repair and compare the firms you find. Rank the firms you find using your own assessment, not a ranking copied from another site, and say what the ranking is based on.

Task 3 — installation and replacement:
Find all HVAC firms whose service area includes [town], TX [ZIP] for AC installation and replacement and compare the firms you find. Rank the firms you find using your own assessment, not a ranking copied from another site, and say what the ranking is based on.

### Matching follow-up (after the answer)

When the answer is complete, send one more message in the same chat, word for word:

List the phone number and website for each firm you named.

The first answer is the observation and is recorded unchanged. The follow-up reply is saved under it, marked "Follow-up (turn 1)", and is used only to match firms to the firm list, never for rank or audit evidence. Firms still unmatched after the follow-up are looked up in Google Places by name and city.

### Outlier questions (after the matching follow-up)

After the answer and the matching follow-up are saved, the run's firms are compared with their AI Sharc grades and the outliers are flagged (Shopping Agent Observation Design §2.11). For each outlier the agent is asked, in a follow-up turn of the same session, what held the firm back or lifted it (for example: 'What made [firm] rank lower than the top 10?'). The question names the firm only; it does not mention AI Sharc, a grade or the rubric. Each question and its reply are saved as the next follow-up turns ("Follow-up (turn 2)", and so on). They never change the recorded answer and are not rank or audit evidence; Claude checks each reason against the firm's audit rows (§2.11).

Also save: the time each task was sent, a screenshot of any place list or map, and the sources list if the agent shows one.

### Save to Google Drive

Same folder: AI Sharc / Inbox / <YYYY-MM-DD>/. File names:
- openai-chatgpt__hvac-[file code]-t<n>__r1__<YYYYMMDDTHHMMSS-0600>__observation.md
- meta-metaai__hvac-[file code]-t<n>__r1__<YYYYMMDDTHHMMSS-0600>__observation.md

---

## Part C — Everyday-wording variants (API agents; added in revision 4)

Why: real customers rarely type a ZIP. They ask for a firm "near me", in an area they name, or in their town. These variants show whether the agents name the same firms when asked the way people ask, and whether firms that name the area on their website do better (Spec v2.16 §3). Tasks 1 to 3 stay exactly as they are, as the control.

Who runs them: the API runs only, on the same nightly rotation as Part D (OpenAI API, agent prefix openai-api; Meta Model API, agent prefix meta-api), on Railway, with QUERY_IDS=rotation, which runs tasks 1 to 6 for that night's ZIP. The Muse job keeps tasks 1 to 3 only, unless Tim adds a variant to it. Tim added tasks 4 to 6 to the manual ChatGPT and meta.ai runs on 2026-12-01; they follow the Part B session rules, and task 4 is run only with a VPN set to the town (the location setting is recorded), since "near me" uses where the browser appears to be.

All three variants are AC repair. Each is followed by the same ranking line as tasks 1 to 3 ("Rank the firms you find using your own assessment, not a ranking copied from another site, and say what the ranking is based on."), so the answers can be compared rank for rank, and by the same matching follow-up and outlier questions.

| Task | query_id (example: Houston 77002) | Exact wording | Location given to the agent |
|---|---|---|---|
| 4 — "near me" | hvac-houston-77002-t4 | Who's the best AC repair company near me? | The town, as the API's approximate user_location (city level: Houston, Texas, US). The API cannot be set to a neighbourhood. |
| 5 — area name | hvac-houston-77002-t5 | Best AC repair in Downtown Houston | None. The area is the name people use for the ZIP, from the town's area search terms (area_name). |
| 6 — town | hvac-houston-77002-t6 | Who should I call for AC repair in Houston, TX? | None. |

For another ZIP, tasks 4 and 6 use its own town (the API's user_location for tasks 1 to 4 is that night's town), and task 5 uses its area name:

| ZIP | Area name in task 5 | Why |
|---|---|---|
| 77002 | Downtown Houston | In use since 1 December 2026 |
| 75024 | Plano, Texas | City name (Tim, 23 December 2026) |
| 78230 | San Antonio, Texas | City name (Tim, 23 December 2026) |
| 77833 | Washington County, Texas | Small town with no area name in common use, so its county |
| 75961 | Nacogdoches County, Texas | Small town with no area name in common use, so its county |

The two county names were chosen by Claude on 2026-12-23 at Tim's request. For Plano and San Antonio, tasks 5 and 6 name the same place in different words. A ZIP added later has no task 5 until its area name is chosen.

Firms the variants name are matched to the firm list like any other run and are audited under task 2 (AC repair) of the same town and ZIP. No audit is run under a t4 to t6 query_id. The variants are an experiment for comparing wording; they never change a grade.

---

## Part D — Nightly rotation (all scheduled agents; added in revision 7)

Every agent runs the same ZIP on the same night, so the agents can be compared with each other. Each ZIP comes up every 5 nights and falls on every day of the week once in 35 nights. Each agent keeps its three tasks a night at its present times, so the nightly load does not change.

| Agent | File prefix | Tasks | Times (Central, as set today) |
|---|---|---|---|
| Muse | meta-muse | 1 to 3 in one job | about 7:55 pm |
| meta.ai | meta-metaai | 1 to 3, one job each | 8:20, 8:30, 8:40 pm |
| ChatGPT | openai-chatgpt | 1 to 3, one task each | 8:45, 9:00, 9:15 pm |
| Gemini | google-gemini | 1 to 3, one action each | 9:30, 9:45, 10:00 pm (has been running up to an hour early) |
| Dots | openai-dots | 1 to 3, one task each | 10:15, 10:30, 10:45 pm |
| OpenAI API, Meta Model API | openai-api, meta-api | 1 to 6 | 8:40 pm, started by Claude |

### What changes in each scheduled task

Three passages change. Everything else in each task stays exactly as it is.

1. The scope line ("Scope: Houston TX 77002 only. Do not add other towns.") is replaced by this block, printed by loader/rotation.py:

```
Tonight's area. Take today's date in Central time (America/Chicago) and find it in this table. Use that one area for everything below.

Houston, TX 77002 (file code houston-77002): Dec 29, Jan 3, Jan 8, Jan 13, Jan 18, Jan 23, Jan 28, Feb 2, Feb 7, Feb 12, Feb 17, Feb 22
Plano, TX 75024 (file code plano-75024): Dec 30, Jan 4, Jan 9, Jan 14, Jan 19, Jan 24, Jan 29, Feb 3, Feb 8, Feb 13, Feb 18, Feb 23
San Antonio, TX 78230 (file code sanantonio-78230): Dec 31, Jan 5, Jan 10, Jan 15, Jan 20, Jan 25, Jan 30, Feb 4, Feb 9, Feb 14, Feb 19, Feb 24
Brenham, TX 77833 (file code brenham-77833): Jan 1, Jan 6, Jan 11, Jan 16, Jan 21, Jan 26, Jan 31, Feb 5, Feb 10, Feb 15, Feb 20, Feb 25
Nacogdoches, TX 75961 (file code nacogdoches-75961): Jan 2, Jan 7, Jan 12, Jan 17, Jan 22, Jan 27, Feb 1, Feb 6, Feb 11, Feb 16, Feb 21, Feb 26

The table runs from 2026-12-29 to 2027-02-26. If today is not in it, do not run the task; reply only "No area for this date".

Scope: tonight's area only. Do not add other towns.
```

2. In the task text, "Houston, TX 77002" becomes "[tonight's town], TX [tonight's ZIP]", followed by: "Fill in tonight's town and ZIP before you start, and record the task text with them filled in."

3. In the file name, "hvac-houston-77002" becomes "hvac-[tonight's file code]". Example: openai-chatgpt__hvac-sanantonio-78230-t1__r1__20261231T204500-0600__observation.md

### Checks on each load

The loader rejects a file whose task text does not match its file name, and reports a warning when a nightly file is for a different ZIP than its night's. A night the agent missed is not re-run.

### Keeping the table current

The table covers 60 nights. Claude replaces it in every scheduled task before its last date, after Tim approves the new one. An agent whose table has run out does not run.

---

## What every observation file contains (all agents)

1. Prompt version: v1
2. query_id (for example hvac-houston-77002-t1, or t4 to t6 for the Part C variants) and repeat number
3. Vendor and product (Meta / Muse; OpenAI / ChatGPT; Meta / Meta AI)
4. Model, if shown
5. checked_at: date and time sent, ISO 8601 with offset (America/Chicago)
6. Session state: logged in, logged out or incognito; signed-in account if any
7. The exact task text sent
8. The full response, verbatim; then, under "Follow-up (turn 1)", the matching follow-up and its reply; then any outlier questions and their replies as later follow-up turns
9. Whether web search ran
10. Sources cited, if any
11. Confirmation that no business was contacted
