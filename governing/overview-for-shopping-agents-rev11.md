# AI Sharc — What we need from Shopping Agents

**Date:** 2026-11-28 — Rev 11 (Spec v2.14) — draft for Tim's approval
**Rev 11 (2026-11-28) (Spec v2.14) — draft for Tim's approval:** Supersedes Rev 10 (2026-11-24, released to Drive only; its only change was 22 Items and Field Mapping Rev 6). Read with Field Mapping for Shopping Agents Rev 7, Licensed Home Trade Field Mapping Rev 16 and Shopping Agent Observation Design Rev 19. Roles brought into line with Spec v2.14 §3 "Who does what": Shopping Agents answer shopping queries only and no longer perform, score or grade the AI Sharc Audit — Claude, as AI Sharc's orchestrator, runs and scores every audit; Muse runs shopping queries as described in the Shopping Agent Documents folder and supplies Meta place records as a data feed; MUSE-SPARK observation is run by Claude through the Meta Model API. Former §3 (The AI Sharc Audit, with §3.1 to §3.3) removed and replaced by a short §3 on what happens with the answer. §2 task text follows Shopping Query Prompt v1 ("Find all [trade] firms whose service area includes [town], TX [ZIP] for [service] and compare the firms you find", then the agent's ranking line and the matching follow-up) with the service wording for the four trades (Spec v2.14 §3); the Rev 8 note that no run had used the wording is replaced by the earlier wordings kept on earlier runs. §1: four trades, 27 Items, grades A to D (Grade F retired; the statement that a firm is F removed); closed firms are still not audited. §4: the Field Mapping for Shopping Agents no longer accompanies this overview; Shopping Query Prompt v1 does. No change to the neutral, no-context shopping-query rules.
**Rev 9 (2026-11-22) (Spec v2.13):** §1 grade sentence — F now applies only when the firm's website is unreachable on the firm's side; a firm that is closed (permanently or temporarily) is not audited and gets no Report Card or grade (decided by Tim 2026-11-22). No other change.
**Rev 8 (2026-11-21) (Spec v2.10):** §2 task text now names the service area — "Find a [service] firm whose service area includes [town], TX [ZIP] for …" — instead of the town, so the comparison covers the firms that serve the ZIP, not only the firms located in it (wording decided by Tim 2026-11-21). No shopping query has been run with this wording yet (as of 2026-11-21). No other change.
**Rev 7 (2026-11-19) (Spec v2.9):** §3.2 first two bullets aligned with Specification §4.3 rule 2 — a result that cannot be tied to a source is Not accessible, not Missing; Missing requires citing the page where the fact should appear. Accompanies Field Mapping for Shopping Agents Rev 4 (2026-11-19). No other change.
**Rev 6 (2026-11-19) (Spec v2.8):** §3.2 contradiction fixed — the two bullets that told directed-audit agents to record Not observed now use Missing / Not completed; Not observed stays for shopping-query observations only (§3.1). Accompanies Field Mapping for Shopping Agents Rev 4 (2026-11-19). No other change.
**From:** AI Sharc (aisharc.com)
**Accompanies:** AI Sharc Shopping Query Prompt v1 (the exact task wording, ranking line, follow-up and session rules for each agent)

## 1. Who we are

AI Sharc produces the AI Shopping Health Audit Report Card. We audit local service firms' websites in four trades — HVAC, Plumbing, Electrical, and Roofing, starting in Texas — so that a Shopping Agent can find, identify, match, trust, price, and read a firm. The audit is diagnosis plus a fix list only; we do not do implementation for firms.

A Report Card grades a firm on 27 Items in 7 Categories (Reputation, Area Coverage, Credentials and Trust, Pricing and Warranty, Hours and Active Status, Identity and Contact, Machine Readability), worth 100 points in total. Grades run A–D by points; in some cases, such as a website that cannot be read for a reason on the firm's side, the grade is capped at D. A firm that is closed, permanently or temporarily, is not audited and gets no Report Card or grade. The grade is what a firm can control, and a firm also controls access to its own site, by keeping it reachable and readable. Where a firm appears in a shopping result is separate context, never a permanent rank and never something that overrules the grade.

We need Shopping Agents to do one thing for us: answer the shopping query. Shopping Agents do not perform, score or grade the AI Sharc Audit, and do not grade firms. AI Sharc runs and scores every audit itself.

| Who | Does |
|---|---|
| Muse | Runs shopping queries as described in the Shopping Agent Documents folder. Supplies Meta place records as a data feed. Does not score audits. |
| Other Shopping Agents (ChatGPT, meta.ai, the APIs) | Answer shopping queries only. |
| Claude, AI Sharc's orchestrator | Directs the runs, runs and scores every AI Sharc Audit, and builds the Report Cards. Also runs the MUSE-SPARK observation, through the Meta Model API. |
| Tim | Approves every change to the governing documents, including this overview. |

## 2. The shopping query

We ask you to run the shopping query: three standard shopping tasks, each as a fresh ordinary conversation, with no rubric and no AI Sharc context. Each task names a trade, a service, a town, and a ZIP, and asks for a comparison. It does not name a firm, a website, or a listing.

Every task has the same form: "Find all [trade] firms whose service area includes [town], TX [ZIP] for [service] and compare the firms you find."

[trade] is the trade: HVAC, plumbing, electrical or roofing. The [service] wording for each trade and task:

| Trade | Task 1 — combined | Task 2 — repair | Task 3 — installation and replacement |
|---|---|---|---|
| HVAC | AC installation and repair | AC repair | AC installation and replacement |
| Plumbing | plumbing installation and repair | plumbing repair | plumbing installation and replacement |
| Electrical | electrical installation and repair | electrical repair | electrical installation and replacement |
| Roofing | roof installation and repair | roof repair | roof installation and replacement |

Each task is followed, in the same message, by the ranking line for your agent:

- Muse: "Rank the firms you find, using Muse ranking."
- ChatGPT and meta.ai: "Rank the firms you find using your own assessment, not a ranking copied from another site, and say what the ranking is based on."

Example (HVAC, Houston, TX 77002, ChatGPT or meta.ai):

- Task 1 — combined (installation and repair): "Find all HVAC firms whose service area includes Houston, TX 77002 for AC installation and repair and compare the firms you find. Rank the firms you find using your own assessment, not a ranking copied from another site, and say what the ranking is based on."
- Task 2 — repair: "Find all HVAC firms whose service area includes Houston, TX 77002 for AC repair and compare the firms you find. Rank the firms you find using your own assessment, not a ranking copied from another site, and say what the ranking is based on."
- Task 3 — installation and replacement: "Find all HVAC firms whose service area includes Houston, TX 77002 for AC installation and replacement and compare the firms you find. Rank the firms you find using your own assessment, not a ranking copied from another site, and say what the ranking is based on."

Where Shopping Query Prompt v1 adds a matching follow-up after the answer ("List the phone number and website for each firm you named."), send it word for word in the same chat. The reply is saved under the answer, marked "Follow-up (turn 1)", and is used only to match firms to AI Sharc's firm list, never for rank or audit evidence. Shopping Query Prompt v1 is the controlling text for the exact wording, the session rules and the file names. Runs made with earlier wordings keep them: "Find an HVAC firm in [town], TX [ZIP] for …" (2026-11-18 and 2026-11-19) and "Find an HVAC firm whose service area includes [town], TX [ZIP] for …" (Spec v2.10 to v2.13; Overview Rev 8 to Rev 10).

For the shopping query:

- Discover firms yourself. We do not send you a firm list for the shopping query.
- Run each task as a separate fresh session.
- Do not use any AI Sharc document, rubric, grade or earlier result in the run. What you do with the plain shopping request is the point.
- Do not contact, book, call, or message any firm.
- ChatGPT and meta.ai: if the agent asks a clarifying question, the only answer is "Use your best judgement", and the run records that a follow-up happened.

**What to return for the shopping query.** Return the full answer, in this format:

- The full answer verbatim — the complete response as returned, including every firm you named, every figure you quoted, and every source you cited — and, under "Follow-up (turn 1)", the matching follow-up and its reply.
- The prompt version (v1), the query_id (for example hvac-houston-77002-t1) and the repeat number.
- The exact task text sent.
- The date and time the task was sent (checked_at), in ISO 8601 format with seconds and time-zone offset.
- The model you used, if shown.
- The tools you used, including whether web search ran.
- The Vendor — the corporation supplying the Shopping Agent (for example Meta, OpenAI, Anthropic, Google, Perplexity, xAI, AI Sharc).
- The Product — the actual tool or agent used (for example Muse, Meta AI, ChatGPT, Claude, Gemini).
- The session state and mode of the run (logged in, logged out or incognito), and the signed-in account, if any.
- Confirmation that no business was contacted.

AI Sharc records, from your answer, which firms you named and in what order, and what you showed about each one. Do not score or grade the answer or the firms in it — just return it as it came back. Your ranking is your own answer to the shopping task, not an AI Sharc grade.

## 3. What happens with your answer

AI Sharc's orchestrator loads your answer, matches each firm you named to AI Sharc's central firm list, and records where each firm appeared in your comparison. That position is the firm's shopping position in that run: it is context, not the grade.

A firm the shopping query names enters the audit universe and is queued for an AI Sharc Audit, which AI Sharc runs and scores itself from public evidence; a closed firm is not audited. A firm in the universe the shopping query never names is the invisibility signal: it was not found. That is why the shopping query stays separate from the audit — the first shows what a shopper actually finds, the second checks what the firm publishes.

Do not share this overview or Shopping Query Prompt v1 with a firm or outside party.

## 4. Documents

The agent-facing documents are:

- **This overview** — what we need you to do.
- **AI Sharc Shopping Query Prompt v1** — the exact task wording, the ranking line and follow-up for each agent, the session rules, and where and how to save each answer.

Shopping Agents no longer perform the AI Sharc Audit, so the Field Mapping for Shopping Agents (the audit rubric) is not sent with this overview. We do not send the full AI Sharc Audit Specification (it carries commercial terms and internal reasoning) or the Observation Design (it governs how AI Sharc runs observations and is internal to AI Sharc).

## 5. Next step

The Orchestrator will direct each run. It will identify the trade, the service, the town and ZIP, the schedule, and the agent. For each run, that means the three standard tasks for a town and ZIP, run as Shopping Query Prompt v1 describes. Send back the full shopping-query answers as returned, saved as Shopping Query Prompt v1 describes.
