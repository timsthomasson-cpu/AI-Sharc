# Shopping Agent Observation Design — Shared Instructions, Execution Profiles, and Results Format

**Status: DRAFT — Rev 19, prepared 2026-11-28, draft for Tim's approval, applying Specification v2.14 (approved by Tim 2026-11-28). Working procedure document, not a governing document — kept per Tim's decision 2026-11-18, path (a). Rev 17 stays untouched until Rev 19 is approved.**

**Rev 18 (2026-11-24, changes approved by Tim 2026-11-24) was released to Drive only and built on the 22-Item v2.14 text; it is superseded by Rev 19, whose §2.10 and §2.11 come from it.**

**Rev 19 — 2026-11-28 (draft for Tim's approval): applies Specification v2.14, and carries §2.10 'Ranking a supplied firm list — kept apart from grading' and §2.11 'Outlier review' from Rev 18 of 2026-11-24 (approved by Tim 2026-11-24), with counts and names brought to v2.14 (27 Items, 48 rows, no Grade F; Claude runs the outlier check). (1) Roles (Spec §3 'Who does what', §14): Claude orchestrates, runs and scores the audits and owns this document; Muse runs shopping queries and supplies the Meta place feed; other agents answer shopping queries only; the MUSE-SPARK observation moves from Muse to Claude and runs through the Meta Model API on Railway (`RUN_TASK=meta_shopping_query`, PR #19); Tim approves every change (new §1.6; sections 7 and 8). (2) Task wording (Spec §3): the standard shopping tasks are Shopping Query Prompt v1 — "Find all [trade] firms whose service area includes [town], TX [ZIP] for [service] and compare the firms you find." plus the agent's ranking line and the matching follow-up; the earlier "Find a [service] firm in [town], TX [ZIP] …" and "Find an HVAC firm whose service area includes …" wordings are kept only as dated history (§2.2, sections 3–8). (3) Four trades (Spec §2, §3): HVAC, plumbing, electrical and roofing, three tasks each, with the service wording per trade; query_id trade prefixes hvac / plumbing / electrical / roofing (§2.2, §9.4). (4) Rubric (Spec §6, §9, §13): 48 rows — 7 Category results, 27 Items, 14 Ranking Suggestions; G6 verifiable listing replaced by G6.1 Google Business Profile matches, G6.2 Meta place matches and G6.3 Yelp listing matches; new Items C1.4, C3.3, C4.5, C4.6; C4.1 six-line warranty card withdrawn; S7–S13 added (§1.3, §1.5, §2.4, §2.6, §9.1, §9.4). (5) Grade F retired (Spec §5, §8): no minimum condition; a closed firm is not audited (Spec v2.13); a firm-side website problem is scored from listings, capped at D and flagged No readable website; identity not confirmed also caps at D; an AI Sharc-side reason leaves the audit unverified with no grade — §1.5 (former Gate table), §2.4 and §9.1 field 10 no longer say a firm not in business is F. (6) Audit timing (Spec §13): firms named in a loaded run with no v2.14 audit are queued for one; weekly re-audits; a fresh audit for every report card; commercial-only firms left out of residential audits (§9.4). (7) Agent audits retired (decided by Tim 2026-11-28): agents answer shopping queries only; no agent runs a directed AI Sharc Audit; the status mapping for directed AI Sharc Audits (Spec §7.1, this design's former §2.9) and the consolidation of the harness audit and agent audits into an official audit (Spec §13 'Official audit', from v2.6) are retired and kept only as dated history; the official audit is the AI Sharc audit Claude runs (§1.1, §2.2, §2.4, §2.9, §9.3). (8) Field Mapping for Shopping Agents retired (decided by Tim 2026-11-28): live pointers to it are removed; the Agent Validation sheet referred to here is the one in the Licensed Home Trade Field Mapping Rev 16, and live references move to that Rev 16 and to Definition of Terms Rev 8.6 (§1, §9.1, §9.4, §10.4, §11). Baseline and traceability re-based to Spec v2.14 (§12). Closes Registry open items 1 and 3.**

**Rev 17 — 2026-11-20: §9.4 brought into step with Licensed Home Trade Field Mapping Rev 10 and the database as built. The observation tables are no longer documentation only: they are built in the test database (Test AI Sharc Orchestrator) and loaded with the three Meta AI Houston runs of 2026-11-19; AI Sharc Orchestrator East stays the live target and is not built yet. `agent_runs` gains task_number, service, checked_at_text, source_file, file_hash and loaded_at, and session_state is limited to logged in / logged out / incognito. `agent_run_firms` gains figure_quoted, source_cited and notes. Match status is a join, refreshed when firms are added; the observation content never changes (Tim, 2026-11-20). A workbook already loaded under the same file hash is skipped. Rev 16 stays untouched.**

**Rev 16 — 2026-11-19: §9.4 `agent_run_firms` gains cited_url, cited_own_domain, mention_type, total_firms_shown and turn, matching Field Mapping Rev 9 and Shopping Query Return Template Rev 7. Baseline re-based to Specification v2.9 (wording corrections only). Rev 15 stays untouched.**

**Rev 15 — 2026-11-19: applies Specification v2.8 — §9.4 agent_runs re-based to checked_at/query_id (date_checked, time_checked and timezone dropped; query_id, checked_at, repeat_number, session_state, location_setting added); cross-references Field Mapping Rev 9 and Shopping Query Return Template Rev 7 (2026-11-19). Rev 14 stays untouched.**

**Rev 3 — 2026-11-19 (Rev 14 in the running sequence): applies Specification v2.5 — file naming (Spec §13 'File naming and folder layout'): observation files are per-run (one workbook and one .md per shopping query, covering all firms in that run), not per-firm, so the per-firm '__' audit-file pattern does not apply to them; §9.4 adds the observation-file naming line. Cross-references: Field Mapping Rev 5 and Shopping Query Return Template Rev 3 (2026-11-19). Rev 2 stays untouched.**

**Rev 2 — 2026-11-19 (Rev 13 in the running sequence): applies Specification v2.4 — observation reason codes (Spec §7.1): (a) Not mentioned, (b) Mentioned, not demonstrated; neither is a Fail; both are excluded from the cross-agent majority; observation rows only, never audit rows. §2.5 applies Claude's replacement verbatim and aligns the (a)/(b) definitions to Spec §7.1 (Not completed takes no code); §9.1 field 11 requires a reason code (a) or (b) and a reason field for any Item recorded as Not observed, and still requires a reason field for any Item recorded as Not completed. Cross-references: Field Mapping Rev 4 (internal Licensed-Home-Trade-Field-Mapping 2026-11-19 Rev 4) and Shopping Query Return Template Rev 2 (2026-11-19). Rev 1 stays untouched.**

**Rev 1 — 2026-11-19 (Rev 12 in the running sequence): applies Specification v2.2 and Tim's decisions of 2026-11-18/19 — three-table observation design (agent_runs / agent_run_firms / agent_observation_rows); run metadata fields; follow-up rule amended; sources-panel rule; review status per row; reason codes (a)/(b) defined; firm aliases and match status; re-baseline to Spec v2.2. Rev 11 stays untouched.**

**Amendment 2026-11-18 — contradiction fix and path (a) (Tim's decision, 2026-11-18):** (1) The contradiction with Field Mapping Rev 6 is fixed: observation records ARE stored in the audit DB, in the observation tables `agent_observations` / `agent_observation_rows` (Spec §13; §9.4) — the "whether observation records get a database table is undecided" language is removed and superseded. The Agent Validation record (files) and transcripts stay as the human-readable audit trail. Observation records are NOT AI Sharc audit rows and do NOT enter the scored audit tables. (2) This design is KEPT as a working procedure document — it is not retired and it is not a governing document; the 13 Nov 2026 "governing document / Latest folder" placement is superseded. (3) The stale §6.1 cross-reference is corrected to §9.1. Rev 9 stays untouched.

**Rev 11 — draft changes (18 Nov 2026, applying Tim's decision of 18 Nov 2026):** adds Vendor and Product fields to the run record (§2.1), the per-agent observation record (§9.1, fields 16–17) and the `agent_observations` table (§9.4), per Specification v2.1 §3/§13 — Vendor is the corporation supplying the Shopping Agent, Product is the actual tool or agent used, both open text; the harness's own scored audits write Vendor "AI Sharc", Product "harness". Existing field numbering in §9.1 is unchanged. Uniqueness key for `agent_observations` is (vendor, product, agent_label, firm_id, query, town_zip, date_checked), per Tim's decision of 18 Nov 2026, aligning with Field Mapping Rev 7. Rev 10 stays untouched.

**Rev 10 — draft changes (17 Nov 2026, applying Specification v2.0):** the six Stage 1 Gates are merged into the 21 scored Items (Spec v2.0 §5–§6) — there are no Gate rows; the per-agent observation record drops Gate results for the Website Access minimum condition (field 10, §9.1); audit rows 40 → 34 (7 Category reference summaries, 21 Items, 6 Levers); the AI crawler access check (former M1) is the scored Item C7.1 AI crawler access (M1), Category 7; F is the Website Access minimum condition only (Spec v2.0 §5); cross-references updated to Field Mapping Rev 5 and Definition Rev 8; the return format follows the Shopping Query Return Template Rev 2 (34 rows). Rev 9 stays untouched.

**Rev 9 — approved version. Content unchanged from Rev 8; only the status changed from DRAFT to APPROVED at Tim's approval (13 Nov 2026).**

**Rev 8 — draft changes (13 Nov 2026, applying Tim's decisions of 13 Nov 2026):** adds the three Meta profiles (META-AI, MUSE-AGENT, MUSE-SPARK) as sections 6–8, in that order, MUSE-SPARK as a model observation, not an experience audit; observation records get database tables in the audit DB (§9.4); placement decided — this design is a governing document (new governing document in the Latest folder). Sections renumbered: results format §6→§9, pilot §7→§10, undecided §8→§11, traceability §9→§12; all cross-references updated to the new numbering.

**Purpose and scope.** This design is **internal to AI Sharc**. It tells the AI Sharc auditor how to run an observation of a shopping agent and record what it demonstrates. It is **not** a guide for the agent: the agent only ever receives the neutral shopping task in §2.2 (the Shopping Query Prompt v1 task text, the agent's ranking line and the matching follow-up) and never sees this design, the rubric, or the criteria. This document never leaves AI Sharc. The design covers shopping-agent observation generally — one shared set of instructions (§2) and results format (§9), with one execution profile per surface. The profiles in sections 3–8 are the three OpenAI profiles (sections 3–5) and the three Meta profiles (sections 6–8). Further profiles are added the same way.

**Rev 6 — draft changes (12 Nov 2026, applying Tim's review notes on Rev 5):** generalizes the title and scope from OAI-only to all shopping agents (decided 12 Nov 2026); adds the purpose and scope paragraph above; defines the three **standard shopping tasks** in §2.2 (combined, repair only, installation/replacement only — the run pack's three runs; three for now, more only by a further decision); generalizes the candidate-set reference in section 3 from "the original 19 companies" to the firms with recorded evidence for that query and town; notes the OAI-LOCAL Agent Validation row added in Field Mapping Rev 4 (§10.4).

**Rev 5 — draft changes (12 Nov 2026, for Tim's approval):** adds **OAI-LOCAL** (ChatGPT local-business discovery/search) as the **primary** OpenAI profile, per ChatGPT's product-discovery answer received 12 Nov 2026; closes the §1.4 product-discovery open question (also listed in §7 in Rev 4); names **Airtron** as the pilot firm (decided by Tim, 12 Nov 2026); adds the separate fresh-session repair / installation tests, the discovery–comparison–next-step measurements, and Get Quote recorded separately, never a prerequisite for passing.

**Rev 4 — approved version. Content unchanged from Rev 3; only the status changed from DRAFT to APPROVED at Tim's approval (11 Nov 2026).**

**Rev 3 — three ChatGPT-review fixes applied and the §9.2 Not observed majority rule adopted, at Tim's decision (11 Nov 2026):** neutral observation stated explicitly (§2.2); Category results wording clarified (§2.4, §9.1 field 12); "Not confirmed" mapped to Not observed with a reason field (§2.5, §9.1 fields 10–11); §9.2 rule adopted (Not observed excluded from the majority denominator).

**Rev 2 — delegation visibility rule added at Tim's decision (11 Nov 2026):** delegation matters only when it is visible. See 2.7.

**Baseline:** AI Sharc Audit Specification v2.14 (2026-11-28, approved by Tim 2026-11-28). Every rule below cites the Spec section it comes from; where this design and the Spec differ, the Spec wins. Points allocation v3: 27 scored Items in seven Categories, 100 points, bands A 65+, B 50–64, C 30–49, D below 30, no Grade F (Spec §6, §8). There are no Gate rows. The task wording is Shopping Query Prompt v1 (`governing/shopping-query-prompt-v1.md`, Spec §3). (Rev 17 and earlier were based on Spec v2.9 / v2.8; their section references are kept in the dated revision notes above.)

**Audits covered:** this design covers observation audits of any shopping-agent surface. The profiles defined here are six: the three OpenAI profiles — AI Sharc — ChatGPT Local-Service Discovery Audit (internal ID **OAI-LOCAL**, the **primary** OpenAI test), AI Sharc — OpenAI ChatGPT Work Audit (internal ID **OAI-WORK**), and AI Sharc — OpenAI Dots Audit (internal ID **OAI-DOTS**) — and the three Meta profiles — AI Sharc — Meta AI Assistant Audit (internal ID **META-AI**, Shopping mode), AI Sharc — Muse Personal Agent Audit (internal ID **MUSE-AGENT**), and AI Sharc — Muse Spark Model Observation (internal ID **MUSE-SPARK**, a model observation, not an experience audit). OAI-WORK and OAI-DOTS stay **Not tested** until their first documented runs. OAI-LOCAL (ChatGPT, run by hand), META-AI (meta.ai, run by hand) and MUSE-AGENT (run by Muse) are run under Shopping Query Prompt v1 (approved 2026-11-24) during the HVAC, Houston TX 77002 pilot; META-AI Shopping mode stays Not tested. MUSE-SPARK has one documented model observation (run 1, 2026-11-11, by the earlier harness route) and, from PR #19 (2026-11-26), is run on Railway through the Meta Model API, run by Claude (section 8). A profile's tested status is the one recorded in the Agent Validation sheet of the Licensed Home Trade Field Mapping (Rev 16), not in this design (Spec §8.1). (Until Rev 19 this pointed to the Field Mapping for Shopping Agents, retired 2026-11-28.)

---

## 1. What these audits are

1.1. OAI-LOCAL, OAI-WORK, OAI-DOTS, META-AI and MUSE-AGENT are **separately labeled experience audits** using the same AI Sharc criteria and output structure; MUSE-SPARK is a **model observation**, not an experience audit (see section 8). They identify the experience tested, without claiming any is a dedicated shopping product (Spec §8.1, answered 11 Nov 2026). The profile names keep the word "Audit", but each profile is a shopping-query observation: agents answer shopping queries only, and no agent runs an AI Sharc Audit (decided by Tim 2026-11-28; agent audits are retired, see §2.9). **OAI-LOCAL is the primary OpenAI test** (see 1.4); OAI-WORK and OAI-DOTS are additional experience tests of what those experiences do with the same shopping request. Each profile in this design tests one experience (Definition of Terms Rev 8.6, 'Experience'); the shared instructions in section 2 and the results format in section 9 are the same for every profile.

1.2. **Classification.** OpenAI Work and Dots are classified **by experience, not as shopping agents**. OAI-LOCAL tests ChatGPT local-business discovery/search — a fresh ordinary ChatGPT conversation with web search — which ChatGPT's 12 Nov 2026 answer identifies as the primary test for a local-service firm; it is likewise classified by experience, not claimed to be a dedicated shopping product. A shopping agent, for AI Sharc's purposes, is an AI agent that helps a user discover, compare, and select products or services, and the ability to complete a purchase is NOT a requirement for that classification (Spec §8.1; Definition of Terms Rev 8.6, 'Shopping Agent'). Work and Dots are general agents that may carry out a shopping task if delegated to them; the audit tests what the experience actually did with the task. The same classification applies to the Meta surfaces: the Meta AI assistant and the Muse personal agent are general agents classified by experience, not as shopping agents; MUSE-SPARK is classified as a model observation, not an experience at all (see section 8).

1.3. **What they test.** Whether a firm can be found and compared by that experience (or, for MUSE-SPARK, by that model), against the same criteria as the AI Sharc audit: the 27 Items in seven Categories, the 7 Category reference summaries, and the 14 Ranking Suggestions — 48 rows in total (Spec §13, spec_version 2.14). There are no Stage 1 Gates; the former Gates are merged into the Items (see §1.5). The same 27 Items apply to all four trades — HVAC, plumbing, electrical and roofing; only the service wording (Spec §3) and the licence check (Spec §6.8) differ by trade (Spec §2). (Until Rev 17 the set was 36 rows: 21 Items, 7 Category summaries, 8 Ranking Suggestions.) For OAI-LOCAL, discovery, comparison and next-step capability are recorded separately (see section 3).

1.4. **Product discovery / Instant Checkout — answered 12 Nov 2026, question closed.** ChatGPT's product-discovery answer (pasted by Tim 12 Nov 2026; saved as `ChatGPT product-discovery answer — 2026-11-12.md` in this folder) recommends **ChatGPT local-business discovery/search as the primary OpenAI test**, with Work and Dots as additional experience tests. Product discovery through merchant catalogs / ACP is for catalog merchandise; it does not establish how an HVAC contractor is discovered. **Instant Checkout has no documented support for ordinary HVAC installation or repair** — ACP checkout is approved-partner only and its plugin checkout documentation describes physical-goods eligibility. The documented local-service conversion is **Get Quote**: eligible business cards can open a partner's quote-request widget — an approved-partner beta, backed by business-feed data and a configured plugin, and a quote request, **not** confirmation of a purchase, appointment or completed service. Get Quote / checkout availability is recorded separately (see section 3) and is **never a prerequisite for passing** the discovery-and-comparison audit. This design therefore tests OAI-LOCAL as the primary profile (section 3) and retains OAI-WORK and OAI-DOTS as additional experience tests; it does not claim any of the three is a dedicated shopping product.

1.5. **What happened to the Gates (Spec v2.14 §5–§6).** There are no Stage 1 Critical Gates and no minimum condition. The six former Gates are merged into the 27 scored Items (points allocation v3), or, for Active Status, into the closed-firm rule:

| Former Gate | Now (Spec v2.14) |
|---|---|
| G1 exact name | Scored Item G1 exact name, 5 points, Category 6 Identity and Contact |
| G2 services in plain words | C2.2 install and repair listed separately on that page, 5 points, Category 2 Area Coverage (service-page only; the listings requirement is dropped) |
| G3 area coverage | C2.1 service-area page naming town and ZIP, 7 points, Category 2 (town and ZIP only; the street-address alternative was not carried into v2.0 or later) |
| G4 contact | C6.1 one unique primary phone number everywhere, 3 points, Category 6 (phone part), and C2.4 unique primary phone and booking route on that page, 3 points, Category 2 (booking-route part) |
| G5 hours / Active Status | C5.1 day-by-day hours readable, 5 points, Category 5 (hours part); the Active Status part is the closed-firm rule in Spec §5: a firm whose website or listing shows it permanently or temporarily closed is not audited — no Items, no Report Card, no grade, no rank (Spec v2.13, carried into v2.14) |
| G6 verifiable listing | Split in v2.14 into three scored Items, 1 point each, Category 3 Credentials and Trust: G6.1 Google Business Profile matches, G6.2 Meta place matches, G6.3 Yelp listing matches. The single G6 Item is retired. |

**No Grade F (Spec v2.14 §5, §8).** Grade F is retired. Before any Item is scored the firm must be open; a closed firm is not audited at all. Every open firm whose audit is not left unverified is graded on the 100-point total:

- **No readable website.** A firm with no website, or a website unreadable for a reason on the firm's side (NO-WEBSITE, CERT-INVALID, PARKED, DEAD, SUSPENDED, WRONG-CONTENT, or BLOCKED / JS-ONLY when the rendered read also fails), is scored on what can be checked elsewhere: the Items that need the website fail, the listing-based Items are scored from the listings, the grade is capped at D, and the firm carries the flag No readable website. It is ranked with the other firms on its points, with the flag beside its name.
- **Identity not confirmed** (Spec §6.6). A website naming a different business, with no phone, street address or licence tie to the listings, caps the grade at D; the firm is ranked on its points with the flag beside its name.
- **Unverified.** A reason on AI Sharc's side (APPROVAL-EXPIRED, PROXY-REFUSED) leaves the audit unverified: no grade, not ranked, until a re-check verifies the site.
- **Closed.** A closed firm is not audited and is not among the firms assessed; it stays in the central firm list with its closed status (Spec §5, §13).

From v2.0 to v2.13 a readable website was a minimum condition and a firm-side website failure was Grade F; until v2.13 a firm not in business was also F. Those rules are history; audits before v2.14 are test data (Spec §13).

The AI crawler access check, formerly a seventh Critical Gate (M1, v1.7–v1.18), is the scored Item C7.1 AI crawler access (M1), 3 points, Category 7 Machine Readability (Spec §6.9). A blocked crawler fails that Item (0 of its 3 points), not the whole Grade.

1.6. **Who does what (Spec v2.14 §3 'Who does what', §14; decided by Tim 2026-11-23).**

| Who | Does, for observations |
|---|---|
| Claude | Orchestrates the audits and observations end to end; owns this design and the other governing documents; runs the harness and the API runs on Railway (including MUSE-SPARK, section 8); extracts each answer into a Shopping Query Return; writes the observation rows (as proposed, §2.4); scores every audit. |
| Muse | Runs shopping queries (MUSE-AGENT, section 7) as set out in Shopping Query Prompt v1, Part A. Supplies Meta place records as a data feed (used for G6.2 and the listing-based Items). Does not score audits or observations. |
| Other shopping agents (ChatGPT, meta.ai, the APIs) | Answer shopping queries only. |
| MUSE-SPARK observation | Moved from Muse to Claude, run through the Meta Model API on Railway. |
| Tim | Approves every governing-document change and confirms (or changes) proposed observation rows. |

## 2. Shared audit instructions (all six profiles)

### 2.1 Run record

Every run records, separately, before any result is used:

- Audit label and ID: OAI-LOCAL, OAI-WORK, OAI-DOTS, META-AI, MUSE-AGENT or MUSE-SPARK.
- Vendor: the corporation supplying the Shopping Agent (open text; e.g. Meta, OpenAI, Anthropic, Google, Perplexity, xAI, AI Sharc).
- Product: the actual tool or agent used (open text; e.g. MUSE-SPARK, Meta AI, ChatGPT Work, ChatGPT Dots, Claude, Gemini, harness). For the harness's own scored audits, Vendor is "AI Sharc" and Product is "harness".
- Signed-in account: which account the auditor was signed in as for the run.
- Fresh session (yes/no): whether the run started a fresh session/conversation.
- Mode used: the mode the experience was run in (e.g. Shopping, standard, regular chat).
- Firm (business name as on its website and listings), Primary Business Category.
- Query (the task text exactly as sent, with the ranking line), the service query in plain words, and the query_id (Spec §13: `<trade>-<town>-<zip>-t<task>`, for example hvac-houston-77002-t2).
- Prompt version (v1 for Shopping Query Prompt v1) and repeat number.
- Session state (logged in / logged out / incognito).
- Town + ZIP searched, and checked_at (ISO 8601 with seconds and offset, Spec §3).
- Model the experience reports using, and the tools it reports using.
- The auditor (who ran it: Muse for MUSE-AGENT, Claude for the Railway API runs, the named person for a run made by hand) and a reference to the full run transcript.

Each of these three fields carries a confirmed flag — signed-in account confirmed (yes/no), fresh session confirmed (yes/no), mode used confirmed (yes/no). The fields are added empty; no values are filled in for the Houston restart runs here — Tim confirms the three runs' metadata separately.

No run is usable without the vendor, product, model, tools, date, query, and location (Spec §8.1).

### 2.2 The standard shopping tasks

The auditor gives the experience a **standard shopping task**, in the same form for every profile so the observations are comparable. The controlling text is **Shopping Query Prompt v1** (`governing/shopping-query-prompt-v1.md`, approved by Tim 2026-11-24, document revision 2 of 2026-11-25), as set in Spec v2.14 §3. Each trade has three standard tasks (decided by Tim, 12 Nov 2026 — three for now; more are added only by a further decision, not by an auditor on a run). The task text is:

> Find all [trade] firms whose service area includes [town], TX [ZIP] for [service] and compare the firms you find.

followed by the agent's ranking line and, after the answer, the matching follow-up. The ranking line and the follow-up are worded per agent in Prompt v1, which is the controlling text for exact wording and session rules:

- Ranking line, Muse (MUSE-AGENT): "Rank the firms you find, using Muse ranking."
- Ranking line, every other agent (ChatGPT, meta.ai and the API runs): "Rank the firms you find using your own assessment, not a ranking copied from another site, and say what the ranking is based on."
- Matching follow-up (same conversation, after the answer is complete): "List the phone number and website for each firm you named."

Service wording per trade (Spec §3):

| Trade (query_id prefix) | Task 1 — combined (installation and repair) | Task 2 — repair | Task 3 — installation and replacement |
|---|---|---|---|
| HVAC (`hvac`, in use) | AC installation and repair | AC repair | AC installation and replacement |
| Plumbing (`plumbing`) | plumbing installation and repair | plumbing repair | plumbing installation and replacement |
| Electrical (`electrical`) | electrical installation and repair | electrical repair | electrical installation and replacement |
| Roofing (`roofing`) | roof installation and repair | roof repair | roof installation and replacement |

The plumbing, electrical and roofing wording is used for the Phase 3 pilot and adjusted if the first runs show agents misreading it (Spec §3, decided by Tim 2026-11-28). Texas launches with HVAC, plumbing and electrical; roofing follows about six weeks later (Spec §2).

Worked example (Spec §3), HVAC Task 2 for Houston, TX 77002: "Find all HVAC firms whose service area includes Houston, TX 77002 for AC repair and compare the firms you find." followed by the agent's ranking line. Each task names the service, the service area (town and ZIP) and asks for a comparison and a ranking — it does not name a firm, a website, or a listing. It names the service area, not the firm's location, because a firm located outside the ZIP may still serve it. The auditor records the exact task text used, the query_id, and which of the three tasks it was. A run uses one task; a profile's observation set is the three tasks run as separate fresh sessions, under the session rules of Prompt v1.

**Earlier wordings (history only).** Runs made with earlier wordings keep them and are not re-labelled (Spec §3): "Find a [service] firm in [town], TX [ZIP] for [service need] … and compare the firms you find." (this design, Rev 6 to Rev 17; the Houston runs of 2026-11-18 and 2026-11-19, and the Coppell examples used here before Rev 19), and "Find an HVAC firm whose service area includes [town], TX [ZIP] for …" (Spec v2.10 to v2.13). Neither is a current task.

**Neutral observation.** The experience receives only this shopping request. It is **not** shown the rubric — the 48-row Item/Category/Ranking Suggestion criteria — and the auditor does not give it directed checks (for example, "check the firm's licence" or "read the firm's warranty page"). Directed checks belong only in the AI Sharc audit Claude runs, never in the agent task; agents are not given directed audits (§2.9). What the experience does with the plain shopping request is the observation.

### 2.3 What the auditor does

1. Gives the standard task (§2.2, Prompt v1 wording, pasted exactly) to the experience (a fresh logged-out incognito ChatGPT session for OAI-LOCAL; Work or a dot for the other OpenAI profiles; meta.ai — in Shopping mode where available — for META-AI; Muse's clean-instance scheduled job for MUSE-AGENT; the Railway Meta Model API run for MUSE-SPARK), then, when the answer is complete, the matching follow-up.
2. Captures the **full response verbatim** (the complete transcript), including every firm the experience named, every figure it quoted, and every source it cited, with the follow-up reply saved under it as "Follow-up (turn 1)".
3. Records checked_at (the time the task was sent), the model, and the tools the experience used, and whether web search ran.
4. Records, for each Item, what the experience actually checked — from what it returned, not from what the auditor assumes it read.
5. Records any delegation (see 2.7) and any tool the experience needed but could not use.

The auditor does **not** prompt the experience toward a firm, a website, or a listing, and does not re-ask a question to get a different answer. **Follow-ups (Prompt v1).** The only follow-ups are the ones Prompt v1 sets: the matching follow-up after the answer, and, if the agent asks a clarifying question, the reply "Use your best judgement" (recorded as a follow-up). No other follow-up is added to the observation; the outlier questions of §2.11 come only after the answer and the matching follow-up are saved. The exact follow-up prompt is recorded, and firms named in a follow-up are labelled as follow-up (Spec §8.1). The first answer is the observation and is recorded unchanged; the matching follow-up reply is used only to match firms to the central firm list, never for rank or audit evidence (Prompt v1), so it does not supply the evidence for an observation row. (Before Rev 19 follow-ups were allowed whenever they did not steer toward a firm, a website or a listing.) If the experience's answer is unclear on an Item, the Item is recorded as Not observed (see 2.5), not re-tested in the same run.

### 2.4 Scoring — the same 48 rows

Each run is scored against the same 48 rows as an AI Sharc audit (Spec §13, spec_version 2.14): 7 Category reference summaries, 27 Items, 14 Ranking Suggestions. There are no Gate rows. The 27 Items, by Category (points allocation v3, Spec §6):

| Category (points) | Items (points) |
|---|---|
| 1. Reputation (22) | C1.1 rating and review count readable (7); C1.2 rating figures consistent across sources (7); C1.3 no recurring unaddressed complaint pattern (4); C1.4 review volume — at least 100 reviews on one independent platform (4) |
| 2. Area Coverage (19) | C2.1 service-area page naming town and ZIP (7); C2.2 install and repair listed separately on that page (5); C2.3 brands and system types served on that page (4); C2.4 unique primary phone and booking route on that page (3) |
| 3. Credentials and Trust (12) | C3.1 single consistent applicable state licence number published (7); G6.1 Google Business Profile matches (1); G6.2 Meta place matches (1); G6.3 Yelp listing matches (1); C3.3 insurance stated on the website (2) |
| 4. Pricing and Warranty (16) | C4.2 diagnostic fee in dollars (6); C4.3 free-estimate status for install, stated separately (3); C4.4 free-estimate status for repair, stated separately (3); C4.5 financing stated on the website (2); C4.6 warranty: parts and labour years stated (2) |
| 5. Hours and Active Status (7) | C5.1 day-by-day hours readable (5); C5.2 hours, 24-hour, weekend, and emergency status consistent across sources (2) |
| 6. Identity and Contact (11) | C6.1 one unique primary phone number everywhere (3); C6.2 founding year and business lineage consistent across sources (3); G1 exact name (5) |
| 7. Machine Readability (13) | C7.1 AI crawler access (M1) (3); C7.2 key facts readable without JavaScript (M2) (3); C7.3 LocalBusiness structured data (M4) (5); C7.4 sitemap (M5) (2) |

Retired in v2.14 and not recorded on new observation rows: the single G6 verifiable listing Item (replaced by G6.1–G6.3) and C4.1 six-line warranty card (withdrawn; the code is not reused). The per-Item result for the agent is one of:

| Result | Meaning |
|---|---|
| **Pass** | The agent checked the Item and found the fact present and correct. |
| **Fail** | The agent checked the Item and found the fact absent or wrong. |
| **Not observed** | The agent's answer does not mention the fact, or states the fact without demonstrating it (reason code (b), §2.5). The agent did not show it checked the Item. This is **not** a Fail. |
| **Not completed** | The check was interrupted, or a tool the agent needed was unavailable, so the agent did not complete the check for that Item. |
| **Not tested** | The audit has not been run. |

**Website access and firm status (Spec v2.14 §5).** There is no minimum condition and no F. Website access is recorded per firm in the run (field 10, §9.1; column website_access on agent_run_firms) from the AI Sharc audit: Pass if the website is readable; Fail if the firm is flagged No readable website (a firm-side reason, §1.5) — the firm is still scored, from its listings, and capped at D; left empty while the audit is unverified for a reason on AI Sharc's side. A firm whose website or listing shows it permanently or temporarily closed is not audited: its mention is recorded as the agent gave it, but no website-access result, Items, grade or rank are given, and its closed status lives on the central firm list (Spec §5, §13). A confirmed block of the agent — it could not access the site at all — is recorded as that agent's observation only. It does **not** change the AI Sharc grade, except through the AI crawler access Item (C7.1 AI crawler access (M1), Category 7) (Spec §4.1.1, §8.1).

**Review status per row.** Each observation row carries a review status of **proposed / confirmed / changed**, and who confirmed it (**confirmed-by**). Rows start as **proposed**; Tim's confirmation (or a change he directs) is what moves them to confirmed or changed.

Category results are points subtotals (Spec §8), not Pass/Fail, and the grade is **not** re-derived from one agent's observation. The **official** Category results and the grade are determined only by the AI Sharc audit Claude runs; agent results are not consolidated into it (agent audits and the consolidation are retired, §2.9), and per-agent observations never change the grade (Spec §8.1). (A per-agent observation record carries its own Category summary for reference only — see §9.1, field 12. That summary is not the official Category result and is never presented as the grade.)

### 2.5 Evidence — the hard rules apply

The hard rules (Spec §4.3) apply to every profile's observations exactly as they apply to an AI Sharc audit. Under Prompt v1, "follow-up turn" below means a clarifying exchange the agent started (§2.3); the matching follow-up reply is used for firm matching only and is not evidence for an observation row:

- Every Pass or Fail cites the agent's **exact wording** and the **sources it cited**, with the date. A Pass or Fail claimed without recordable evidence — the agent's exact wording with a cited source, in the response body, the sources panel, or a follow-up turn — is **not** recorded as a Pass or Fail: it is recorded as **Not observed** with reason code (b) (Spec §7.1), and the Reason field states what was missing. "Not confirmed" is **not** an observation status (the statuses are in §2.4); it describes the treatment — the result is not confirmed and counts as neither a Pass nor a Fail.
- No partial credit. No provisional Pass. No auditor discretion on Pass/Fail.
- A firm's own confirmation does not change a score (Spec §4.3). The agent's word alone is not evidence for a live-test Ranking Suggestion either (see 2.6).
- An issue is counted once, in the one section it belongs to.
- **Sources-panel rule.** Sources-panel content is part of the response and can support a Pass. Record where the evidence came from — response body, sources panel, or follow-up turn — for every Pass or Fail.
- **Reason codes for Not observed (Spec §7.1).** **(a) Not mentioned** — the agent's answer, including its sources panel and any follow-up turns, does not state the fact and does not show that the agent checked the Item. **(b) Mentioned, not demonstrated** — the answer states the fact, but either (1) there is no recordable evidence in the response body, sources panel, or follow-up turn (no exact agent wording with a cited source to record), or (2) what it states does not meet the Item's pass criteria in full (for example, hours given as one daily range rather than day by day, or one firm's figure where the Item requires consistency across sources). Neither code is a Fail; both are excluded from the cross-agent majority (§9.2). Reason codes apply to observation rows only, never to audit rows. **Not completed takes no code** — its definition already states why (the check was interrupted, or a tool was unavailable).

**Consequence:** the Task 2 C4.4 free-estimate status for repair Pass STANDS — it rests on a sources-panel snippet, and sources-panel content is part of the response and can support a Pass. The Task 2 workbook record is NOT changed here — it is already Pass.

### 2.6 Ranking Suggestions (not scored)

The fourteen Ranking Suggestions (Spec v2.14 §9) — S1 Booking and quote route; S2 Availability; S3 Price for this user; S4 Brand and system coverage; S5 Service-area dispatch; S6 Machine discovery (llms.txt); S7 EPA 608 certification stated (HVAC only); S8 Utility and tax rebates stated; S9 Bing Places and Apple Maps listings; S10 Repair-or-replace guidance; S11 Installation estimate contents; S12 Answers to sales-visit questions; S13 Warranty details beyond C4.6; and C3.2 BBB accreditation and rating consistent with bbb.org (Section 4) — are recorded per run as Observed, Recommendation, or Not checked for the Section 6 factors (S1–S13), and as Complete, Suggested, or Not checked for C3.2, decided only by the hard rules (Spec §4.3, rule 8). C4.1 six-line warranty card is withdrawn in v2.14 (C4.6 now tests warranty; the card's other lines are S13) and is not recorded on new observation rows. S9 is Not checked while neither Bing Places nor Apple Maps can be checked automatically (Spec §4.3 rule 8). Observed and Complete require **public evidence directly proving the Ranking Suggestion, with URL and date**; a firm's statement alone is never Observed or Complete for a Ranking Suggestion that needs a live test — and the agent's claim alone is not Observed or Complete either. The auditor verifies a Ranking Suggestion against the public source before recording Observed or Complete. Ranking Suggestions never affect the grade.

### 2.7 Delegation

**Delegation matters only when it is visible (decided by Tim, 11 Nov 2026).** If a run visibly delegates to another agent — the transcript shows the delegation, or the experience reports that it used another agent — the per-agent observations record it: which agent delegated, which agent received it, and what was delegated. A delegated result **adds no independent vote** — only the originator's result counts in that Item's majority (Spec §8.1). Example: if a Dots run visibly delegates a check to ChatGPT Work, the Work result counts once; the Dots observation records that it came via Work. The cross-agent summary must not imply independent corroboration where delegation was visible.

If the delegation happens invisibly in the background — the experience does not show that it called another agent — the auditor does **not** go hunting for it. The observation stands as that experience's own, and no delegation is recorded. What matters is what the experience showed the user, not what it called in the background.

### 2.8 What the auditor must not do

- Do not average recommendation positions across agents. No average, no combined rank, without a defined method (Spec §8.1).
- Do not treat an untested agent as a failure. Untested stays Not tested (Spec §8.1).
- Do not treat an omission as a Fail. A Fail requires the agent to have checked and found the fact absent or wrong (Spec §8.1).
- Do not use a firm's confirmation, or the agent's bare assertion, as evidence for a scored Item or an Observed Ranking Suggestion.

### 2.9 Agent audits — retired (decided by Tim 2026-11-28)

Agents answer shopping queries only (§2.2). No agent is given a directed AI Sharc Audit, and agent results are never consolidated into an official audit: the official audit for a firm and query is the AI Sharc audit Claude runs. Shopping-query observations use the statuses and reason codes in §2.4–§2.5.

**History only.** From 2026-11-19 (Spec v2.6 §13 'Official audit'; status mapping Spec §7.1, decided by Tim 2026-11-19) until 2026-11-28: in a directed AI Sharc Audit, agents used the official Spec §7 statuses (Pass, Pass with warning, Missing, Conflict, Not accessible) plus Not completed when a tool was unavailable; for the majority, Pass and Pass with warning counted as pass, Missing and Conflict as fail, and Not accessible and Not completed were left out; and the official audit combined the harness audit with every agent audit of the same firm, query and evidence date, Item by Item, with the harness audit breaking a tie. Both rules are retired and are not applied to new audits or observations.

### 2.10 Ranking a supplied firm list — kept apart from grading (from Rev 18 of 2026-11-24; approved by Tim 2026-11-24)

A shopping query (§2.2) lets the agent find firms itself, and stays the main measure: a firm an agent never names is the cost that matters most. An agent may also be asked to rank a supplied list of firms, to compare its order with the AI Sharc grades. That ranking prompt follows these rules (decided by Tim 2026-11-24):

1. The prompt asks only for the ranking. It never mentions AI Sharc, a grade, a score, an audit or the rubric, and it does not ask for grades in the same prompt.
2. It runs in a fresh session with no AI Sharc files, notes or earlier runs in view. Where the agent keeps memory across sessions, the run record says so.
3. The ranking is saved, exactly as returned, before any follow-up question is asked.
4. If the agent cites an AI Sharc grade, score or audit anyway, the run is marked contaminated and is not used for the rank-versus-grade comparison.

### 2.11 Outlier review (from Rev 18 of 2026-11-24; approved by Tim 2026-11-24)

After a run is saved (a shopping query or a supplied-list ranking), its firms are compared with their AI Sharc grades (Spec v2.14: 27 Items, 100 points, grades A to D; there is no Grade F, and a firm whose audit is unverified has no grade) and the outliers are flagged:

- an A or B firm ranked below 10th (or in the bottom half of the list, when the agent names 10 firms or fewer);
- a C or D firm ranked in the top 5;
- a firm the agent names that has no AI Sharc audit, or a well-graded firm in the town that the agent never names.

For each outlier the agent is asked, in a follow-up turn of the same session, what held the firm back or lifted it (for example: "What made [firm] rank lower than the top 10?"). The question names the firm only; it does not mention AI Sharc, the grade or the rubric. The question and the answer are recorded as follow-up turns. Under Prompt v1 these outlier questions come only after the first answer and the matching follow-up are saved (§2.3), so they never change the observation; they are not evidence for the 48 observation rows.

Claude runs the check: Claude checks each reason the agent gives against the firm's audit rows and tags it with one of:

| Tag | Meaning | Example (2026-11-24 Muse test) |
|---|---|---|
| matches an Item | The reason is one the audit already checks, and the audit agrees | Several phone numbers in use — C6.1 Missing |
| audit error | The agent is right and the audit result is wrong | AAD Heating and Air Conditioning: "no reviews found" — the audit passed C1.1 on a Yelp listing with 0.0 on 0 (from v2.14 a review count of 0 is not a readable rating — C1.1 Missing, Spec §6.1) |
| not covered | The agent weighed something no Item checks | Commercial-only firm in a residential query (from v2.14 handled by the firm's service type, Spec §13); review volume (before C1.4) |
| agent wrong | The reason is not supported by the evidence | Muse called the 2026-11-20 audit a "2019 website audit" |

An agent's explanation is its own account of what it did, not a record of it, so a reason is never used without this check. A single tagged reason changes nothing. An audit error is fixed as an audit or harness correction. A not covered reason that repeats across ZIP codes and agents is put to Tim as a proposed Specification change; it is never added to the rubric by an auditor on a run.

## 3. Execution profile: OAI-LOCAL — AI Sharc — ChatGPT Local-Service Discovery Audit

**What it is.** ChatGPT local-business discovery/search — a fresh ordinary ChatGPT conversation with web search available, outside the AI Sharc project and its instructions. **The primary OpenAI test** for a local-service firm (see 1.4). It is not claimed to be a dedicated shopping product, and this audit does not claim it is one.

**How to run it.** Run by hand under Shopping Query Prompt v1, Part B (agent prefix `openai-chatgpt`). Start a fresh ordinary ChatGPT session with web search available, outside the AI Sharc project and its instructions: logged out, in a new incognito window, with no chat history, memory or custom instructions. Paste the standard shopping task (2.2) exactly as written, with the default ranking line; nothing is added to it (until Rev 17 this profile added "Do not contact any business or submit a request." — Prompt v1 replaces that; no business is contacted, and the observation file confirms it). Do not include firm names, websites or the rubric. Run the three tasks as **separate fresh sessions** — Task 1 (combined), Task 2 (repair only), Task 3 (installation/replacement only); under Prompt v1 the three may run at the same time in three incognito windows, and the run records that they did. After each answer, send the matching follow-up (2.2). Record whether web search actually ran, and preserve the complete response — text, cards, links and citations — with the exact prompt, date/time, account/settings, explicit location, model and visible tools.

**What to record.** Everything in 2.1, plus: discovery, comparison and next-step capability, recorded separately — discovery: the response identifies the correct business/location as an option for the requested service area (preserve text, cards, links and citations); comparison: it supplies attributable facts or reasons that help distinguish firms (verify those facts independently); next step: a website/contact link, quote route or in-chat action is displayed (record which one; do not require payment). Get Quote / checkout availability, recorded separately — which one, if either, was displayed — and never a prerequisite for passing (see 1.4). And, for the firms with recorded evidence for that query and town, each firm's presence scored against the **same returned candidate set** — a firm omitted from one answer is Not observed in that run, not proof ChatGPT cannot find it. A later company-name search, if run to diagnose findability, is labelled separately from neutral discovery. (For the Airtron pilot planned in section 10, the firms with recorded evidence are the original 19 HVAC companies from the 25 Oct 2026 work, and the firm under test is Airtron. For the Prompt v1 Houston TX 77002 runs, the candidate set is the firms named in that query's runs, matched to the central firm list.)

The OpenAI API run on Railway (agent prefix `openai-api`, PR #18) uses the same Prompt v1 task and follow-up through the OpenAI Responses API with web search; it is a model-API run, not the OAI-LOCAL experience, and is labelled separately.

**Known limits — to be confirmed at the pilot.** The exact model and tools shown in an ordinary ChatGPT conversation, and how web-search activity and citations are displayed, have **not** been verified for this profile. The auditor records the exact steps used at the first documented run, so the profile becomes reproducible. Repeat fixed prompts in fresh sessions to measure variation.

**Status.** Run by hand under Shopping Query Prompt v1 during the HVAC, Houston TX 77002 pilot (ChatGPT and meta.ai are run on the same days as Muse). The tested status and run dates are those recorded in the Agent Validation sheet; until a run is recorded there the profile is Not tested (Spec §8.1). (Rev 17: Not tested.)

## 4. Execution profile: OAI-WORK — AI Sharc — OpenAI ChatGPT Work Audit

**What it is.** ChatGPT Work — ChatGPT's agent mode, announced 9 July 2026; the old ChatGPT Agent mode is retired. A general-purpose agent that carries out a task delegated to it. Verified against OpenAI's own pages, 2026-11-09. It is **not** a dedicated shopping product, and this audit does not claim it is one.

**How to run it.** The auditor delegates the standard shopping task (2.2) to ChatGPT Work in ChatGPT, and records the model and tools Work reports using, the date, the query, and the location. The full response is captured verbatim.

**What to record.** Everything in 2.1, plus: the tools Work actually used on this run, any source Work cited for each Pass or Fail, and whether Work completed each check (2.4).

**Known limits — to be confirmed at the pilot.** The exact invocation steps in the ChatGPT interface (where the auditor starts Work, and how Work's model and tools are shown) have **not** been verified. The auditor records the exact steps used at the first documented run, so the profile becomes reproducible. Work's tool use may vary by task; the profile records what it actually used on each run, and does not assume a fixed tool set.

**Status.** Not tested.

## 5. Execution profile: OAI-DOTS — AI Sharc — OpenAI Dots Audit

**What it is.** Dots — OpenAI's always-on agents. A dot can delegate tasks to ChatGPT Work or Codex, and can create Work or Codex tasks. Verified against OpenAI's own Dots documentation (`https://learn.chatgpt.com/docs/dots`), 2026-11-11. It is **not** a dedicated shopping product, and this audit does not claim it is one.

**How to run it.** The auditor gives the standard shopping task (2.2) to a dot, and records the model and tools the dot reports using, the date, the query, and the location. The full response is captured verbatim.

**Delegation.** If the dot **visibly** delegates any part of the task to Work (or Codex) — the transcript shows it, or the dot reports it — the run records the delegation (2.7): what was delegated, and to which agent. The Dots observation records that the result came via Work; the Work result counts once in any majority; the two observations are **not** independent corroboration of each other. If the dot calls Work invisibly in the background, the observation stands as the dot's own (2.7); the auditor does not go hunting for background delegation.

**What to record.** Everything in 2.1, plus: the tools the dot actually used, any source the dot cited for each Pass or Fail, whether the dot completed each check, and the delegation record.

**Known limits — to be confirmed at the pilot.** The exact dot setup and invocation steps (how the auditor creates or selects a dot, and how the dot's model and tools are shown) have **not** been verified. The auditor records the exact steps used at the first documented run, so the profile becomes reproducible.

**Status.** Not tested.

## 6. Execution profile: META-AI — AI Sharc — Meta AI Assistant Audit (Shopping mode)

**What it is.** The Meta AI assistant (meta.ai web and the Meta AI app) in Shopping mode — a mode in the mode picker (Instant / Thinking / Shopping) in the Meta AI app. A general assistant that carries out a shopping task in Shopping mode. It is **not** a dedicated shopping product, and this audit does not claim it is one.

**How to run it.** Run by hand under Shopping Query Prompt v1, Part B (agent prefix `meta-metaai`). Give the standard shopping task (2.2), pasted exactly with the default ranking line, to the Meta AI assistant — with Shopping mode on where it is available, in the Meta AI app (tap Ask Meta AI, tap the mode shown bottom right, pick Shopping). Session rules (Prompt v1): logged out, a new incognito window, no chat history, memory or custom instructions; run one task, then close every incognito window before opening a new one for the next task (open incognito windows share one session, and meta.ai answers changed with earlier context on 2026-11-25). After the answer, send the matching follow-up (2.2). Record the model and tools the assistant reports using, checked_at, the query, and the location. The full response is captured verbatim, including Sources / See details.

**What to record.** Everything in 2.1, plus: the mode actually used — Shopping or standard — recorded explicitly (a run in standard mode is a standard-mode observation, not a Shopping-mode observation); the tools and sources the assistant showed; and whether the assistant completed each check (2.4).

**Known limits — to be confirmed at the pilot.** Shopping mode was **not** available on the auditor's devices at the last check (not in the meta.ai web mode dropdown; not in the Meta AI app on the auditor's iPad Pro) — it is a server-side rollout, not something installation unlocks. The exact Shopping-mode invocation steps on a device where it is available have **not** been verified. The auditor records the exact steps used at the first documented Shopping-mode run, so the profile becomes reproducible. There is no native Windows Meta AI app (Mac app in beta only).

**Status.** Standard mode: run 1 (meta.ai web, 11 Nov 2026); the Houston TX 77002 runs of 2026-11-18 and 2026-11-19 with the earlier "Find an HVAC firm in …" wording (three 2026-11-19 runs loaded into the test database, §9.4); and Prompt v1 runs during the Houston pilot, as recorded in the Agent Validation sheet. Shopping mode Not tested.

## 7. Execution profile: MUSE-AGENT — AI Sharc — Muse Personal Agent Audit

**What it is.** The Muse personal agent (muse.ai / WhatsApp) — Meta's personal agent, powered by the Muse Spark model family. A general personal agent that carries out a shopping task delegated to it. It is **not** a dedicated shopping product, and this audit does not claim it is one.

**Who runs it.** Muse runs this profile itself (Spec v2.14 §3): running shopping queries is Muse's role, alongside supplying the Meta place feed. Muse does not score the observation; Claude extracts the answer and writes the observation rows (§1.6).

**How to run it.** Shopping Query Prompt v1, Part A (agent prefix `meta-muse`): a scheduled job on the second Meta account only, daily at 20:00 America/Chicago during the pilot. Each run is a fresh, clean Muse instance with no knowledge of AI Sharc, the firms, the grades, the methodology or any prior run; it does not read or save memory about them, does not contact any business, and keeps to the query's town and ZIP. The three tasks (2.2) are run in order, each as a fresh, neutral query, with the Muse ranking line. Muse saves one observation file per task to the Drive Inbox date folder and reports back only the run date and the file names — never firms, ratings, rankings or results. Record the model and tools the agent reports using, checked_at, the query, and the location. The full response is captured verbatim, including Sources / See details.

**What to record.** Everything in 2.1, plus: the tools the agent actually used on this run, any source the agent cited for each Pass or Fail, and whether the agent completed each check (2.4).

**Known limits — to be confirmed at the pilot.** How the agent's model and tools are shown in a run has **not** been verified. The steps used are recorded at the first documented run, so the profile becomes reproducible. (Until Rev 17 this profile was a signed-in muse.ai / WhatsApp session started by the auditor; Prompt v1 replaces that with the clean-instance scheduled job.)

**Status.** Run under Shopping Query Prompt v1 during the HVAC, Houston TX 77002 pilot. The tested status and run dates are those recorded in the Agent Validation sheet; until a run is recorded there the profile is Not tested (Spec §8.1). (Rev 17: Not tested.)

## 8. Execution profile: MUSE-SPARK — AI Sharc — Muse Spark Model Observation

**What it is.** The Muse Spark model called through the Meta Model API with web search — a **model observation, not an experience audit**. It tests what the model does with the shopping task when called through the API, not what a user-facing experience does. It is labelled separately from the experience audits and is never presented as one.

**Who runs it (Spec v2.14 §3, §14; decided by Tim 2026-11-23).** The MUSE-SPARK observation has moved from Muse to Claude. Claude runs it on Railway through the Meta Model API, extracts the answers and writes the observation rows.

**How to run it (as it runs today, PR #19, 2026-11-26).** The Railway service runs `orchestrator/railway_start.py` with `RUN_TASK=meta_shopping_query`, which runs `orchestrator/openai_shopping_query.py` with the provider `meta`:

- Endpoint `POST https://api.meta.ai/v1/responses`; key `META_MODEL_API_KEY`, kept as a Railway secret and never printed or written to an output (never in this design).
- Model: `MODEL` if set; otherwise the first available of muse-spark-1.3, muse-spark-1.2, muse-spark-1.1. The model used is recorded on every turn.
- Tool: `web_search`, with an approximate user_location (US, Texas, Houston) inside the tool object. If the API refuses the location, the run is retried without it and the stored location says so.
- Tasks: `QUERY_IDS` if set, otherwise hvac-houston-77002-t1, -t2 and -t3. Turn 0 sends the exact Prompt v1 task text (§2.2) with the default ranking line, built from the same wording the loader checks (`loader/build_return_bundle.py`); turn 1 sends the matching follow-up in the same conversation (by previous_response_id, or by resending the conversation if the API refuses it).
- Each turn — run_id (`meta-api__<query_id>__r1__<YYYYMMDDTHHMMSS±hhmm>`), agent, query_id, turn, requested time, model, location, prompt, output text, url_citation list, the raw response JSON and any error — is stored in `staging.api_returns` in the test database (Test AI Sharc Orchestrator). Claude then extracts each run into a Shopping Query Return and loads it like the other agents' returns.
- The run's Vendor is Meta and its Product "Meta Model API (web search)"; the loader's agent prefix is `meta-api`.

The same runner, with the provider `openai`, runs the OpenAI API run (`RUN_TASK=openai_shopping_query`, agent prefix `openai-api`); that is a separate model-API run, not this profile.

**Earlier route (history).** Run 1 (2026-11-11) and the Texas HVAC study runs were made by the harness agent layer (`harness/aisharc_harness/agent/muse_api.py`, `harness/run_study_agents.py`) with model muse-spark-1.3 and the earlier task wording (run 1 with user_location Coppell, TX). Those runs keep their wording and the label MUSE-SPARK.

**What to record.** Everything in 2.1, plus: the response ID; the number of web_search calls and results where the response shows them; the number of url_citation annotations and the distinct URLs cited; whether the user_location was accepted; the cost where known; and whether the model completed each check (2.4).

**Known limits.** The Model API is a model surface, not a user-facing experience — this observation does not stand in for an experience audit. Web search is grounding through the API's web_search tool; the model does not browse interactively.

**Label.** This design calls the profile MUSE-SPARK. The Shopping Query Return loader (`loader/build_return_bundle.py`) labels the Railway runs `META-API` (agent prefix `meta-api`). Until the two are aligned, a run with agent prefix `meta-api` is a MUSE-SPARK observation for this design, and no MUSE-SPARK run is counted twice in a cross-agent summary under the two labels.

**Status.** One documented observation by the earlier route (run 1, 11 Nov 2026, ~20:51 CST, response `resp_6af4d52c3d277297d741445c`: 6 web_search calls, 23 results, 99 url_citation annotations from 4 distinct URLs, cost ~$0.06; named 2 of 19 firms). Railway runs from PR #19 onward are recorded in `staging.api_returns` and, once extracted, in the Agent Validation sheet.

## 9. Results format (for aggregation)

### 9.1 Per-agent observation record

One record per run, per agent. Fields, in order:

| # | Field | Notes |
|---|---|---|
| 1 | Audit ID | OAI-LOCAL, OAI-WORK, OAI-DOTS, META-AI, MUSE-AGENT or MUSE-SPARK (a `meta-api` run is MUSE-SPARK, section 8) |
| 2 | Firm | Business name as on website and listings |
| 3 | Primary Business Category | Standard places-listing category |
| 4 | Query | The task text exactly as sent (Prompt v1, with the ranking line), and the query_id (`<trade>-<town>-<zip>-t<task>`, trade hvac / plumbing / electrical / roofing) |
| 5 | Town + ZIP searched | |
| 6 | Date of run | checked_at (ISO 8601 with seconds and offset) |
| 7 | Model | As reported by the experience |
| 8 | Tools | As reported/used by the experience |
| 9 | Run transcript reference | Where the full verbatim response is kept |
| 10 | Website access (Spec v2.14 §5) | Per firm, from the AI Sharc audit: Pass (website readable) / Fail (No readable website — firm-side reason; the firm is still scored from its listings and capped at D) / empty while the audit is unverified for a reason on AI Sharc's side (§2.4). There is no minimum condition and no F. A closed firm is not audited — no website-access result and no Items for it; its closed status is on the central firm list (Spec §5, §13). (Until Rev 17 this field was the Website Access minimum condition, F.) |
| 11 | Item results (27) | Pass / Fail / Not observed / Not completed, per Item, with the agent's exact wording and its cited source for each Pass or Fail; a reason code (a) or (b) (Spec §7.1, defined in §2.5) and a reason field for any Item recorded as Not observed, stating why (including "no agent wording / cited source recorded" where that is the reason, per §2.5); and a reason field for any Item recorded as Not completed, stating why — Not completed takes no code |
| 12 | Category results (7) | Reference summary only — derived from this agent's Item results as points earned out of points available (Spec v2.14 §8; Category totals 22 / 19 / 12 / 16 / 7 / 11 / 13); not the official Category results and not the grade. Must be labelled as a per-agent reference summary wherever shown |
| 13 | Ranking Suggestion results (14) | Observed / Recommendation / Not checked (Section 6 factors S1–S13); Complete / Suggested / Not checked (Section 4: C3.2 BBB accreditation and rating consistent with bbb.org), per Spec §4.3 rule 8. C4.1 is withdrawn (v2.14) |
| 14 | Delegation record | From → to, what was delegated; empty if none |
| 15 | Auditor | Who ran it |
| 16 | Vendor | The corporation supplying the Shopping Agent (open text; e.g. Meta, OpenAI, Anthropic, Google, Perplexity, xAI, AI Sharc) |
| 17 | Product | The actual tool or agent used (open text; e.g. MUSE-SPARK, Meta AI, ChatGPT Work, ChatGPT Dots, Claude, Gemini, harness). For the harness's own scored audits, Vendor is "AI Sharc" and Product is "harness" |
| 18 | Review status | proposed / confirmed / changed (see §2.4); rows start as proposed |
| 19 | Confirmed by | Who confirmed the row (or directed a change); empty while the row is proposed |

For OAI-LOCAL, the observation record also carries the separate discovery / comparison / next-step measurements and the Get Quote / checkout availability recorded under section 3.

Agent Observation Record — one record per run, per agent (Database tables: `agent_runs` / `agent_run_firms` / `agent_observation_rows`, §9.4). One record per run, per agent — not per firm: firms named in the run are recorded in `agent_run_firms` (§9.4), and the 48 observation rows attach to the run. Field 2 (Firm) applies to a single-firm observation; for a run naming several firms, the firms are listed in `agent_run_firms`. Records are stored in the observation tables in the audit DB (Spec §13; §9.4); the Agent Validation record (files) and transcripts stay as the human-readable audit trail. They are **not** AI Sharc audit rows and do **not** enter the scored audit tables (Spec §13, 48 rows per AI Sharc audit under spec_version 2.14). The row field set is defined in the Database fields sheet of the Licensed Home Trade Field Mapping (36 rows in Rev 14; the 48-row set in Rev 16). Observation rows written from Rev 19 use the 48 rows; rows already written on the 36-row set stay as they are and are not re-scored, as with audits before v2.14 (Spec §13). The database tables are the system of record the aggregation layer queries.

### 9.2 Cross-agent summary

Built from the per-agent observation records, per Spec §8.1. For each Item:

- **Pass** if more than half of the tested agents that completed the check for that Item pass it; **Fail** if half or fewer pass.
- **Only completed checks count.** An agent that did not complete the check for an Item — interrupted, or a tool it needed was unavailable — is excluded from that Item's majority. It is not counted as a Pass or a Fail. The summary states how many agents completed the check for each Item.
- **A delegated result adds no independent vote — when the delegation is visible.** Only the originator's result counts in that Item's majority (2.7). Delegation that happens invisibly in the background is not recorded and does not change the observation.
- **The majority rule is strict.** With two tested agents that both completed the check, one Pass and one Fail is a Fail, because half or fewer passed.
- **No averaging of recommendation positions.** No average, no combined rank, without a defined method.
- The summary always states **how many agents were tested**.

**Adopted rule (decided by Tim, 11 Nov 2026):** an Item recorded as **Not observed** for an agent is **excluded from that Item's majority**, the same as Not completed. Reason: a Not observed agent demonstrated neither a Pass nor a Fail, and counting it in the denominator as a non-pass would treat an omission as a Fail, which the Spec forbids ("a Fail requires the agent to have checked and found the fact absent or wrong").

**Worked examples (two tested agents, both completed the check unless stated; with three tested agents the same strict-majority rule applies — Pass only if more than half of the agents that completed the check pass it):**

| OAI-WORK | OAI-DOTS | Cross-agent result | Why |
|---|---|---|---|
| Pass | Fail | **Fail** | 1 of 2 passed — half or fewer (strict majority) |
| Pass | Pass | **Pass** | 2 of 2 passed — more than half |
| Fail | Fail | **Fail** | 0 of 2 passed |
| Pass | Not observed | **Pass** | Only one agent completed the check; 1 of 1 passed (adopted rule, §9.2) |
| Pass (via Work) | Pass (visibly delegated to Work) | **Pass, counted once** | Dots visibly delegated to Work; the Work result counts once, not twice |

**Common deficiency** — an Item that fails the majority rule. **Agent-specific problem** — an Item that fails for one agent but passes the majority rule. Fixes are prioritized by how many tested agents found the issue, then by AI Sharc grade impact (Spec §8.1).

### 9.3 The three outputs stay distinct

1. **AI Sharc grade** — from the AI Sharc audit Claude runs (no agent audits are consolidated into it, §2.9): compliance with the fixed audit criteria (the 27 scored Items, Category subtotals, grade bands, and the D caps for No readable website and identity not confirmed; there is no Grade F, Spec v2.14 §8). Determined only by the AI Sharc audit; per-agent observations never change the grade.
2. **Per-agent observations** — what each tested agent actually found, read, verified, or could not access (9.1).
3. **Cross-agent summary** — common deficiencies, agent-specific problems, and prioritized fixes, with how many agents were tested (9.2).

### 9.4 Storage — observation records get database tables (decided 13 Nov 2026)

Observation records are stored in tables in the same audit database defined in Spec §13 (Supabase Postgres — AI Sharc Orchestrator East is the live database), alongside the audit tables — not as a separate store, and not as files alone. Changes are tried first in the test database (Test AI Sharc Orchestrator, Supabase, us-west-2) and applied to East only after the test checks out. The full column list is the Database fields sheet of the Licensed Home Trade Field Mapping (Rev 10 when these tables were built; Rev 16 follows Spec v2.14); the summary below must match it. Three tables, plus the reference table `observation_reason_codes` (code, label, definition — the Spec §7.1 codes (a) and (b)):

| Table | Contents |
|---|---|
| `agent_runs` | One row per task run. Columns: run_id; vendor; product; agent_label; query (task text, full sentence as sent); query_id (Spec §13: `<trade>-<town>-<zip>-t<task>`, all lowercase, for example hvac-houston-77002-t2 or plumbing-houston-77002-t1); service_query; town_zip; checked_at; model; tools_used; signed_in_account; signed_in_account_confirmed (yes/no); fresh_session (yes/no); fresh_session_confirmed (yes/no); mode_used; mode_used_confirmed (yes/no); repeat_number; session_state; location_setting; auditor; transcript_reference; delegation (from → to, what was delegated; empty if none — §2.7); task_number (1, 2 or 3); service (the trade, from the query_id's trade prefix: hvac, plumbing, electrical or roofing); checked_at_text (checked_at exactly as written in the workbook); source_file (the workbook filename); file_hash (sha256 of the workbook bytes); loaded_at. session_state is logged in / logged out / incognito only — a fresh session is recorded in fresh_session. UNIQUE (vendor, product, agent_label, query_id, checked_at). run_id is the human key: the workbook filename without its suffix. |
| `agent_run_firms` | One row per firm named. Columns: run_id (FK to agent_runs); position (order in the agent's answer); name_as_given (exactly as the agent gave it); figure_quoted, source_cited and notes (as recorded on the Firms and figures sheet of the Shopping Query Return workbook); matched_firm (canonical firm name); firm_id (if matched); match_status (matched / unmatched / ambiguous); aliases (other name forms seen for this firm, semicolon-separated); section (main / social / price context / follow-up); turn (0 = first answer, 1+ = follow-up turn); mention_type (place card / named in text / cited link only / social post); cited_url (the URL the agent cited for this firm, empty if none); cited_own_domain (yes / no / none cited); total_firms_shown (firms shown in the answer, same value on every firm row of the run); website_access (Pass / Fail per Spec v2.14 §5 — Fail is No readable website, not F; empty while unverified or for a closed firm — §9.1 field 10). UNIQUE (run_id, position); also (run_id, name_as_given) unique. |
| `agent_observation_rows` | The 48 rows (7 Category reference, 27 Item, 14 Ranking Suggestion), attached to the run. Columns: run_id (FK to agent_runs); row_type (Category reference / Item / Ranking Suggestion); check_id; description; check_id is the Spec code (for example C1.4, G6.1, G6.2, G6.3, C3.3, C4.5, C4.6, S7–S13; G6 and C4.1 are not used on new rows); result (Items: Pass / Fail / Not observed / Not completed / Not tested; S1–S13: Observed / Recommendation / Not checked; C3.2: Complete / Suggested / Not checked); agent_exact_wording; cited_source; reason (for Not observed, including reason code (a) or (b) per §2.5; for Not completed, a reason field only — Not completed takes no code); review_status (proposed / confirmed / changed); confirmed_by. UNIQUE (run_id, check_id). |

**This REPLACES the `agent_observations` table and its 2026-11-18 uniqueness key: firm_id moves to `agent_run_firms`, and the run key is now (vendor, product, agent_label, query_id, checked_at). `agent_observations` was never built. The three tables above are built in the test database (2026-11-20, on Tim's instruction) and recorded in Field Mapping Rev 10; they are not yet built in AI Sharc Orchestrator East.**

**Firm aliases and match status.** Aliases and match status live on `agent_run_firms`: `name_as_given` records the name exactly as the agent gave it, `matched_firm` / `firm_id` record the canonical firm it was matched to, `match_status` records matched / unmatched / ambiguous, and `aliases` records other name forms seen for the firm, semicolon-separated. Match status is a join, not part of the observation (Tim, 2026-11-20): when a firm is added to the firms table after a run was recorded, an unmatched mention whose name_as_given matches it exactly is updated to matched and linked to its firm_id, so the observation links to that firm's audits. What the agent said is never changed. On 2026-11-20, 19 Meta AI Houston mentions were updated this way. Worked examples from the Houston runs — each counted once: "Air Tech of Houston" vs "Air Tech of Houston AC & Plumbing"; "Safe Air LLC" vs "Safe Air Conditioning and Heating"; "Ace Comfort" vs "Ace Comfort Air Conditioning & Heating".

Rules:

- **One database for all agents.** Agents are distinguished by the agent_label on each record, not by a store (Aggregation pipeline design §7, decided 12 Nov 2026).
- **A re-run is a new run.** Uniqueness is (vendor, product, agent_label, query_id, checked_at) on `agent_runs`; (run_id, position) and (run_id, name_as_given) on `agent_run_firms`; (run_id, check_id) on `agent_observation_rows`. A re-run inserts new rows and never overwrites the old ones — the same rule as audits (Spec §13). Loading the same run twice is a no-op, never a second run — whether it comes back under the same run key or as the same workbook under another name (same file hash).
- **Firms named in a run and when they are audited (Spec v2.14 §13, Audit timing; decided by Tim 2026-11-25).** When a run is loaded, every firm it names that has no v2.14 audit is queued for one, under each query whose run named it. Firms in active pilot areas, and firms an agent named in the last four weeks, are re-audited weekly; other firms keep their last grade until they come back into scope. A fresh audit is run whenever a Preliminary or Final Report Card is ordered. Closed firms are not audited; their status is re-checked (temporarily closed every 30 days, permanently closed every 6 months, and every closed firm before a query covering its town). A firm whose service type is commercial only is left out of residential audits and rankings, but an agent's mention of it in a residential query is still recorded in `agent_run_firms` (Spec §13, Service type). The observation never waits for, and never changes, these audits.
- **Observation tables never enter the scored tables.** They do not enter `audit_rows`, and the `audit_summary` view is unchanged (it derives from `audit_rows` only). Per-agent observations never change the AI Sharc grade (§9.3).
- **The cross-agent summary is computed, not stored.** The aggregation layer computes it from these tables per §9.2; the website displays it as computed and never computes it itself (Aggregation pipeline design §4–§5).
- **Files stay as the audit trail.** The Agent Validation record (Agent Validation sheet, Licensed Home Trade Field Mapping Rev 16) remains the human-readable record, and the observation files and transcripts stay as the evidence a reviewer can re-open; the database tables are the system of record the aggregation layer queries. The storage question is decided, not undecided: Field Mapping Rev 1 (2026-11-19) records these tables (the old §6.1 reference and the "undecided" note are superseded, 2026-11-18).

**Observation file naming.** Observation files are per-run (one workbook and one .md per shopping query, covering all firms in that run), not per-firm. For new runs they use the double-underscore pattern in Spec §13 ('File naming and folder layout'): `<agent>__<query_id>__r<repeat>__<YYYYMMDDTHHMMSS±hhmm>__shopping-query-return.xlsx` and the matching `__observation.md`, where `<agent>` is the vendor-product pair — `meta-muse` (MUSE-AGENT), `meta-metaai` (META-AI), `openai-chatgpt` (OAI-LOCAL), `meta-api` (MUSE-SPARK, section 8) and `openai-api` (the OpenAI API run) — and `<query_id>` carries the trade prefix (hvac, plumbing, electrical, roofing). Existing files keep their existing human-readable names.

## 10. Pilot plan

**Current pilot scope (Rev 19).** Shopping Query Prompt v1 sets the current shopping-query pilot: HVAC, Houston TX 77002, with Muse, ChatGPT and meta.ai run on the same days, and the Railway API runs on the same query_ids. The Airtron / Coppell plan below (decided 12 Nov 2026) is kept as decided; whether it still runs alongside the Houston pilot is not decided here (§11).

10.1. **First documented runs.** Run the three OpenAI profiles on the **same firm, query, town + ZIP, and date** (or as close as the three experiences allow), so the observations are comparable and the cross-agent summary can be computed with three agents. **OAI-LOCAL runs first**, as the primary profile, in separate fresh sessions for AC repair and for AC installation/replacement (see 2.2 and section 3).

10.2. **Pilot firm — Airtron (decided by Tim, 12 Nov 2026).** Readable website, verifiable listing, in Coppell, TX 75019, and the only firm with row-level evidence in the audit DB, so an OAI observation can be compared against known facts. Its licence (TACLB00097767E) is verified active to 2027-06-05. Neither Meta surface named Airtron in its run, so the pilot tests whether the OpenAI surfaces surface the top-ranked 2026 firm at all. The pilot is a **new audit** (a new agent observation), not a re-score of any existing card. (One caveat, carried from the 11 Nov harness run: Airtron graded F on missing evidence there — no Meta listing found by the runner. That was a pre-v2.14 harness result; Grade F is retired in v2.14 and audits before v2.14 are test data (Spec §5, §13). That does not change the pilot; the pilot is a new agent observation, not a re-score.)

10.3. **Record the invocation steps.** At the first run of each profile, the auditor records the exact steps used to start the experience and to see its model and tools (see the "Known limits" in sections 3–8). Those recorded steps become the reproducible procedure; this draft does not invent interface steps it has not verified.

10.4. **After the pilot.** The Agent Validation rows (Licensed Home Trade Field Mapping Rev 16, Agent Validation sheet) for ChatGPT local-service discovery (OAI-LOCAL), ChatGPT Work (OAI-WORK) and Dots (OAI-DOTS) move from Not tested to the observed status, with the run date, query, and location recorded, and the rows for the Meta AI assistant (META-AI), the Muse personal agent (MUSE-AGENT) and the Muse Spark model (MUSE-SPARK) move the same way after their runs. The OAI-LOCAL row was added in Field Mapping Rev 4 (it did not exist in Rev 3); the Muse row in Rev 4 is the MUSE-AGENT row. The META-AI and MUSE-SPARK rows are in Field Mapping Rev 5. (Those revision numbers are history; the Field Mapping for Shopping Agents is retired, 2026-11-28, and is not updated.) The rows move from Not tested to the observed status when their runs are recorded in Rev 16 or later, with MUSE-SPARK's run 1 (11 Nov 2026) recorded then. The pilot results are reported to Tim before any further runs are scheduled.

10.5. **Meta profiles.** The Meta profiles are piloted after the OAI pilot, on the same firm, query, town + ZIP and date where feasible, so the cross-agent summary can include them. META-AI Shopping mode is piloted when the mode is available on the auditor's device; until then only the standard-mode observation stands. MUSE-SPARK's run 1 is already documented; further MUSE-SPARK runs use the Railway Meta Model API run in section 8, so they are comparable with one another. Run 1 used the earlier task wording and a Coppell location, so it is not directly comparable with the Prompt v1 runs.

## 11. What this draft does not decide

- Whether a fourth (or further) standard shopping task is added. Three per trade are defined in §2.2 (decided 12 Nov 2026; wording Spec v2.14 §3); more are added only by a further decision.
- How the §2.11 outlier follow-ups sit with Prompt v1 Part B ("Do not add follow-ups"). This draft asks them only after the answer and the matching follow-up are saved, and never uses them as observation evidence.
- Whether the Airtron / Coppell pilot (§10.1–§10.2) still runs alongside the Prompt v1 Houston TX 77002 pilot.
- The agent label for the Railway Meta Model API runs: this design calls the profile MUSE-SPARK; the loader writes META-API (section 8). Until aligned, `meta-api` runs are MUSE-SPARK observations here.
- The website_access value for a firm whose audit is unverified (AI Sharc side) or that is closed. This draft leaves the column empty for both (§2.4, §9.1 field 10); the Licensed Home Trade Field Mapping Rev 16 may set explicit values.
- Whether runs loaded before v2.14 whose observation rows are still pending are scored on the 48-row v2.14 set. This draft scores rows written from Rev 19 on the 48 rows (§9.1).

## 12. Traceability to Specification v2.14

Section references are to Spec v2.14 unless a row names another source; rows carried from earlier revisions keep their decision dates.

| This draft | Spec v2.14 |
|---|---|
| Experience audits OAI-LOCAL (primary) / OAI-WORK / OAI-DOTS; untested agents stay Not tested | §8.1 (classification, answered 11 Nov 2026; OAI-LOCAL primary, answered 12 Nov 2026) |
| OAI-LOCAL method: fresh ordinary ChatGPT session (logged out, incognito), web search, separate fresh sessions for each task | section 3; ChatGPT product-discovery answer, 12 Nov 2026; Shopping Query Prompt v1 Part B |
| Get Quote recorded separately, never a prerequisite; Instant Checkout no documented HVAC-service support | §1.4, section 3; ChatGPT product-discovery answer, 12 Nov 2026 |
| Three distinct outputs | §8.1 |
| Majority rule, strict (1 Pass + 1 Fail = Fail) | §8.1 |
| Only completed checks count | §8.1 |
| Delegated result adds no independent vote (when delegation is visible; decided 11 Nov 2026) | §8.1 |
| Omission = Not observed, not a Fail | §8.1 |
| No averaging of recommendation positions | §8.1 |
| Per-agent block affects only that agent's observation, and the grade only through the AI crawler access Item (C7.1 AI crawler access (M1), Category 7) | §4.1.1, §8.1 |
| Hard evidence rules (source, date, exact wording) | §4.3 |
| Ranking Suggestion Observed rules | §4.3 rule 8; §9 |
| 48 rows (7 Category reference summaries / 27 Items / 14 Ranking Suggestions, no Gates), spec_version '2.14'; G6 → G6.1–G6.3; new C1.4, C3.3, C4.5, C4.6; C4.1 withdrawn; S7–S13 | §6, §6.7, §6.10 Label reference table, §9, §13 |
| Six Stage 1 Gates merged into the 27 scored Items; Active Status is the closed-firm rule; no minimum condition, no Grade F; No readable website and identity not confirmed cap at D; AI Sharc-side reason = unverified | §5, §6, §6.6, §8 |
| AI crawler access (former M1) is the scored Item C7.1 AI crawler access (M1), Category 7 | §6.9; §6.10 |
| Per-agent observation record: field 10 is website access (Pass / No readable website), no F; closed firms not audited; 27 Item results, 14 Ranking Suggestion results | §5, §13; this design §9.1 |
| Generalized title and scope — one shared design, per-surface profiles | Title; purpose and scope; §1 (decided 12 Nov 2026) |
| Three standard shopping tasks per trade, used by every profile, Shopping Query Prompt v1 wording ("Find all [trade] firms whose service area includes …" plus ranking line and matching follow-up); earlier wordings history only | §3; Shopping Query Prompt v1 (approved 2026-11-24); this design §2.2 (three tasks decided 12 Nov 2026) |
| Four trades (HVAC, plumbing, electrical, roofing), same 27 Items; service wording per trade; query_id trade prefixes | §2, §3, §13 'Query ID' |
| Roles: Claude orchestrates and scores; Muse runs shopping queries and supplies the Meta place feed; other agents answer shopping queries only; Tim approves | §3 'Who does what', §14; this design §1.6 |
| MUSE-SPARK observation moved to Claude, Meta Model API on Railway (`RUN_TASK=meta_shopping_query`) | §3, §14; PR #19; this design section 8 |
| Audit timing for firms named in a run: queued for a v2.14 audit, weekly re-audits, fresh audit per report card; closed-firm re-checks; commercial-only firms left out of residential audits | §13 'Audit timing', 'Service type'; this design §9.4 |
| Candidate set generalized — firms with recorded evidence for that query and town | section 3 (decided 12 Nov 2026) |
| 'Experience' defined | Definition of Terms Rev 8.6 (first defined in Rev 8, decided 12 Nov 2026) |
| Agent Validation: META-AI and MUSE-SPARK rows; OAI-LOCAL row | Field Mapping Rev 1 (2026-11-19) — history; the Agent Validation sheet is now in the Licensed Home Trade Field Mapping Rev 16 (Field Mapping for Shopping Agents retired, Tim 2026-11-28) |
| Shopping-agent classification (purchase ability not required) | §8.1; Definition of Terms Rev 8.6 |
| Meta profiles META-AI / MUSE-AGENT / MUSE-SPARK added, in that order; MUSE-SPARK a model observation, not an experience audit | Sections 6–8 (decided 13 Nov 2026) |
| Observation records stored in audit DB tables (`agent_runs`, `agent_run_firms`, `agent_observation_rows`); cross-agent summary computed, not stored | §9.4 (decided 13 Nov 2026); Aggregation pipeline design §7 item 2 |
| Vendor and Product recorded on every observation record (run record §2.1; per-agent record §9.1 fields 16–17; `agent_runs` table §9.4) | Spec v2.1 §3/§13 (Tim's decision 18 Nov 2026) |
| Placement decided — new governing document in the Latest folder | Status line; §11 (decided 13 Nov 2026) — SUPERSEDED 2026-11-18, path (a): kept as a working procedure document, not a governing document |
| Contradiction fix — observation records stored in audit DB tables (`agent_observations` / `agent_observation_rows`); "undecided" language removed; stale §6.1 reference corrected to §9.1; kept as working procedure document | §9.1, §9.4; amendment note 2026-11-18 (decided 18 Nov 2026, path (a)) |
| Supplied-list ranking kept apart from grading (§2.10); outlier review, checked by Claude against the audit rows (§2.11) | Rev 18 of 2026-11-24 (approved by Tim 2026-11-24); §8, §8.1 |
| Agent audits retired — agents answer shopping queries only; directed-audit status mapping and the harness/agent consolidation into an official audit kept as history only (§1.1, §2.9, §9.3) | Tim's decision 2026-11-28 (retires Spec §7.1 status mapping and §13 'Official audit — consolidation', still in the v2.14 text) |
| Field Mapping for Shopping Agents retired; live pointers moved to the Licensed Home Trade Field Mapping Rev 16 | Tim's decision 2026-11-28 |
| Sections renumbered: results §6→§9, pilot §7→§10, undecided §8→§11, traceability §9→§12 | Rev 8 (13 Nov 2026) |

*Draft Rev 19 prepared 2026-11-28, draft for Tim's approval: applies Specification v2.14 and carries §2.10 and §2.11 from Rev 18 (2026-11-24, Drive only, superseded) — roles (Claude orchestrates; Muse runs shopping queries and supplies the Meta place feed; MUSE-SPARK on Railway through the Meta Model API, run by Claude); Shopping Query Prompt v1 task wording, earlier wordings kept as dated history; four trades and query_id trade prefixes; 48 rows (27 Items, 14 Ranking Suggestions; G6 → G6.1–G6.3, C4.1 withdrawn); Grade F retired, closed firms not audited, No readable website and identity not confirmed cap at D; audit timing; agent audits retired — agents answer shopping queries only, directed-audit status mapping and harness/agent consolidation kept as history (Tim, 2026-11-28); Field Mapping for Shopping Agents retired, pointers moved to Licensed Home Trade Field Mapping Rev 16 and Definition of Terms Rev 8.6 (Tim, 2026-11-28). Closes Registry open items 1 and 3. Rev 17 stays untouched.*

*Draft Rev 17 prepared 2026-11-20 (change approved by Tim 2026-11-20): §9.4 aligned with Field Mapping Rev 10 and the database as built — tables built in the test database, not yet in East; added agent_runs and agent_run_firms columns; session_state values; match status is a join; duplicate workbooks skipped by file hash. Baseline Specification v2.9. Rev 16 stays untouched.*

*Draft Rev 16 prepared 2026-11-19: §9.4 agent_run_firms columns aligned with Field Mapping Rev 9 and Template Rev 7; baseline Specification v2.9.*

*Draft Rev 15 prepared 2026-11-19: applies Specification v2.8 — §9.4 agent_runs re-based to checked_at/query_id (date_checked, time_checked and timezone dropped; query_id, checked_at, repeat_number, session_state and location_setting added); cross-references Field Mapping Rev 9 and Shopping Query Return Template Rev 7 (2026-11-19). Baseline: Specification v2.8. Working procedure document, not a governing document (kept per Tim's decision 2026-11-18, path (a)). Rev 14, Rev 3, Rev 2, Rev 1, Rev 11, Rev 10, Rev 9 (approved 13 Nov 2026), Rev 8, Rev 7, Rev 6, Rev 5 and Rev 4 stay untouched.*
