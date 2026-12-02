# AI Sharc Shopping Query Prompt — v1 (document revision 4)

Date: 2026-11-24 — approved by Tim 2026-11-24
Revision 2: 2026-11-25 — matching follow-up and session rules added (Tim: "use the method that is the most reliable", 2026-11-25). The three task texts are unchanged; runs stay prompt version v1.
Revision 3: 2026-11-28 — approved by Tim 2026-11-28. Outlier questions added after the matching follow-up, in Tim's wording (2026-11-28), to match Shopping Agent Observation Design Rev 19 §2.11; the session rule on follow-ups now names the two allowed follow-ups. The three task texts are unchanged; runs stay prompt version v1.
Revision 4: 2026-12-01 — approved by Tim 2026-12-01; later the same day Tim added tasks 4 to 6 to his manual runs (Part C) ("I approve your suggestions for the shopping queries"; the original tasks kept). Part C added: three everyday-wording variants, tasks 4 to 6, run on the API agents beside tasks 1 to 3 (Spec v2.16 §3). Tasks 1 to 3 are unchanged and stay the control; runs stay prompt version v1.
Based on: Muse Clean-Instance Shopping Query — Houston HVAC, Rev 1
Changes from Muse Rev 1:
- Each task now asks the agent to rank the firms. Muse gets "using Muse ranking". ChatGPT and meta.ai are asked for their own assessment, not a ranking copied from another site, and to say what the ranking is based on (Tim, 2026-11-24).
- Three agents: Muse (clean instance), ChatGPT and meta.ai.
- File names follow the Shopping Query Return template, so the loader picks them up without manual renaming.
- Each file records the prompt version, query_id, session state, vendor and product.
- "Find all" wording kept (Tim, 2026-11-24).

Scope for the pilot: HVAC, Houston TX 77002. Muse runs daily at 20:00 America/Chicago during the pilot. ChatGPT and meta.ai are run by hand on the same days.

---

## Part A — Muse (scheduled job, second Meta account only)

### Clean-run rules (every run)

- You are a fresh Muse instance. You have no knowledge of AI Sharc, the firms, the grades, the methodology, or any prior run.
- Do NOT read prior observation files, workbooks, AI Sharc documents, or memory notes. Do NOT search for them.
- Do NOT save anything to memory or MEMORY.md about the firms, grades, or methodology.
- Run each task as a new consumer would: use web search and places lookup.
- Do NOT contact any business. Do NOT book, call, or message any firm.
- Scope: Houston TX 77002 only. Do not add other towns.
- Do NOT enter results into any workbook.

### The three tasks — run all three, in order, each as a fresh, neutral query, using this exact wording

Task 1 — combined (installation and repair):
Find all HVAC firms whose service area includes Houston, TX 77002 for AC installation and repair and compare the firms you find. Rank the firms you find, using Muse ranking.

Task 2 — repair:
Find all HVAC firms whose service area includes Houston, TX 77002 for AC repair and compare the firms you find. Rank the firms you find, using Muse ranking.

Task 3 — installation and replacement:
Find all HVAC firms whose service area includes Houston, TX 77002 for AC installation and replacement and compare the firms you find. Rank the firms you find, using Muse ranking.

### Save to Google Drive

Folder: AI Sharc / Inbox / <YYYY-MM-DD>/ (run date, America/Chicago). Create the dated folder if needed. Locate or create folders by name only; do not open prior files.

File names (one per task):
- meta-muse__hvac-houston-77002-t1__r1__<YYYYMMDDTHHMMSS-0600>__observation.md
- meta-muse__hvac-houston-77002-t2__r1__<YYYYMMDDTHHMMSS-0600>__observation.md
- meta-muse__hvac-houston-77002-t3__r1__<YYYYMMDDTHHMMSS-0600>__observation.md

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
Find all HVAC firms whose service area includes Houston, TX 77002 for AC installation and repair and compare the firms you find. Rank the firms you find using your own assessment, not a ranking copied from another site, and say what the ranking is based on.

Task 2 — repair:
Find all HVAC firms whose service area includes Houston, TX 77002 for AC repair and compare the firms you find. Rank the firms you find using your own assessment, not a ranking copied from another site, and say what the ranking is based on.

Task 3 — installation and replacement:
Find all HVAC firms whose service area includes Houston, TX 77002 for AC installation and replacement and compare the firms you find. Rank the firms you find using your own assessment, not a ranking copied from another site, and say what the ranking is based on.

### Matching follow-up (after the answer)

When the answer is complete, send one more message in the same chat, word for word:

List the phone number and website for each firm you named.

The first answer is the observation and is recorded unchanged. The follow-up reply is saved under it, marked "Follow-up (turn 1)", and is used only to match firms to the firm list, never for rank or audit evidence. Firms still unmatched after the follow-up are looked up in Google Places by name and city.

### Outlier questions (after the matching follow-up)

After the answer and the matching follow-up are saved, the run's firms are compared with their AI Sharc grades and the outliers are flagged (Shopping Agent Observation Design §2.11). For each outlier the agent is asked, in a follow-up turn of the same session, what held the firm back or lifted it (for example: 'What made [firm] rank lower than the top 10?'). The question names the firm only; it does not mention AI Sharc, a grade or the rubric. Each question and its reply are saved as the next follow-up turns ("Follow-up (turn 2)", and so on). They never change the recorded answer and are not rank or audit evidence; Claude checks each reason against the firm's audit rows (§2.11).

Also save: the time each task was sent, a screenshot of any place list or map, and the sources list if the agent shows one.

### Save to Google Drive

Same folder: AI Sharc / Inbox / <YYYY-MM-DD>/. File names:
- openai-chatgpt__hvac-houston-77002-t<n>__r1__<YYYYMMDDTHHMMSS-0600>__observation.md
- meta-metaai__hvac-houston-77002-t<n>__r1__<YYYYMMDDTHHMMSS-0600>__observation.md

---

## Part C — Everyday-wording variants (API agents; added in revision 4)

Why: real customers rarely type a ZIP. They ask for a firm "near me", in an area they name, or in their town. These variants show whether the agents name the same firms when asked the way people ask, and whether firms that name the area on their website do better (Spec v2.16 §3). Tasks 1 to 3 stay exactly as they are, as the control.

Who runs them: the API runs only (OpenAI API, agent prefix openai-api; Meta Model API, agent prefix meta-api), on Railway, by naming the variant query_ids in QUERY_IDS. The Muse job keeps tasks 1 to 3 only, unless Tim adds a variant to it. Tim added tasks 4 to 6 to the manual ChatGPT and meta.ai runs on 2026-12-01; they follow the Part B session rules, and task 4 is run only with a VPN set to the town (the location setting is recorded), since "near me" uses where the browser appears to be.

All three variants are AC repair. Each is followed by the same ranking line as tasks 1 to 3 ("Rank the firms you find using your own assessment, not a ranking copied from another site, and say what the ranking is based on."), so the answers can be compared rank for rank, and by the same matching follow-up and outlier questions.

| Task | query_id (Houston 77002) | Exact wording | Location given to the agent |
|---|---|---|---|
| 4 — "near me" | hvac-houston-77002-t4 | Who's the best AC repair company near me? | The town, as the API's approximate user_location (city level: Houston, Texas, US). The API cannot be set to a neighbourhood. |
| 5 — area name | hvac-houston-77002-t5 | Best AC repair in Downtown Houston | None. The area is the name people use for the ZIP, from the town's area search terms (area_name). |
| 6 — town | hvac-houston-77002-t6 | Who should I call for AC repair in Houston, TX? | None. |

For another town, task 5 uses that ZIP's area name from reference.area_search_terms; a ZIP with no area name has no task 5 until its list is built.

Firms the variants name are matched to the firm list like any other run and are audited under task 2 (AC repair) of the same town and ZIP. No audit is run under a t4 to t6 query_id. The variants are an experiment for comparing wording; they never change a grade.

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
