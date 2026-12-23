#!/usr/bin/env python3
"""Run the Prompt v1 shopping queries through an OpenAI-compatible Responses API with web search.

Providers:
  openai  OpenAI API (agent prefix openai-api), key OPENAI_API_KEY, https://api.openai.com/v1
  meta    Meta Model API (agent prefix meta-api), key META_MODEL_API_KEY, https://api.meta.ai/v1

For each task: turn 0 sends the exact Prompt v1 task text (default ranking line); turn 1 sends the matching
follow-up from document revision 2 in the same conversation. Both turns are stored in staging.api_returns
(test database); Claude extracts them into Shopping Query Returns.

If a provider refuses the approximate user_location (the query's town) on the web_search tool, the run is retried without
it and the stored location says so. If it refuses previous_response_id, turn 1 resends the conversation instead.

Settings:
  PROVIDER         optional: openai (default) or meta
  MODEL            optional; otherwise the first available of the provider's preferred models
                   (OPENAI_MODEL is still read for the openai provider)
  QUERY_IDS        optional, comma separated (default: hvac-houston-77002-t1,t2,t3). The everyday-wording
                   variants t4-t6 (Prompt v1 revision 4) run when named here, for example
                   hvac-houston-77002-t4,hvac-houston-77002-t5,hvac-houston-77002-t6. t1-t4 carry the town as the
                   approximate user_location ("near me" needs it); t5 and t6 name the place in the words and
                   carry no location. QUERY_IDS=rotation runs tonight's ZIP (loader/rotation.py, Central
                   date), tasks 1-6 (task 5 where the ZIP has an area name).
Keys are never printed.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "loader"))

import build_return_bundle as prompts  # noqa: E402  (task wording lives in one place)
import meta_access  # noqa: E402
import rotation  # noqa: E402

PROVIDERS = {
    "openai": {"api": "https://api.openai.com/v1", "key": "OPENAI_API_KEY", "agent": "openai-api",
               "models": ["gpt-5.5", "gpt-5.2", "gpt-5.1", "gpt-5", "gpt-4.1", "gpt-4o"]},
    "meta": {"api": "https://api.meta.ai/v1", "key": "META_MODEL_API_KEY", "agent": "meta-api",
             "models": ["muse-spark-1.3", "muse-spark-1.2", "muse-spark-1.1"]},
}
FOLLOW_UP = "List the phone number and website for each firm you named."
CENTRAL = timezone(timedelta(hours=-6))


def location_for(qid):
    """The query's own town as the approximate user_location."""
    return {"type": "approximate", "country": "US", "region": "Texas", "city": prompts.town_zip(qid)[0]}


def chosen_query_ids(setting, today):
    if setting.strip().lower() == "rotation":
        return rotation.query_ids(today)
    return [q.strip() for q in setting.split(",") if q.strip()] or \
        ["hvac-houston-77002-t1", "hvac-houston-77002-t2", "hvac-houston-77002-t3"]


class ApiError(RuntimeError):
    def __init__(self, code, detail):
        super().__init__("HTTP %d: %s" % (code, detail))
        self.code, self.detail = code, detail


def call(cfg, method, path, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(cfg["api"] + path, data=data, method=method, headers={
        "Authorization": "Bearer " + os.environ[cfg["key"]], "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ApiError(exc.code, exc.read().decode("utf-8", "replace")[:500])


def config(provider):
    cfg = dict(PROVIDERS[provider])
    # META_API_BASE / OPENAI_API_BASE override the endpoint (Meta support, 15 Dec: the key's API may be
    # https://api.llama.com/v1 rather than https://api.meta.ai/v1; keys are not interchangeable).
    base = os.environ.get("%s_API_BASE" % provider.upper(), "").strip().rstrip("/")
    if base:
        cfg["api"] = base
    return cfg


def pick_model(cfg, provider):
    chosen = os.environ.get("MODEL") or (os.environ.get("OPENAI_MODEL") if provider == "openai" else None)
    if chosen:
        return chosen
    try:
        ids = {m.get("id") for m in call(cfg, "GET", "/models").get("data", [])}
        # The model list this key can see (ids only; never the key), so a "model not found" can be traced.
        print("%s %s/models: %d model(s): %s" % (provider, cfg["api"], len(ids), ", ".join(sorted(i for i in ids if i)) or "none"))
    except (ApiError, urllib.error.URLError) as exc:
        print("%s %s/models could not be read: %s" % (provider, cfg["api"], str(exc)[:300]))
        ids = set()
    for m in cfg["models"]:
        if m in ids or any(i and i.endswith("/" + m) for i in ids):
            return m
    if not ids:
        return cfg["models"][-1]
    raise RuntimeError("none of %s is available to this key" % cfg["models"])


def next_model(cfg, model, exc):
    """The next model in the provider's list after one the API refused as model_not_found; None otherwise."""
    if not (isinstance(exc, ApiError) and exc.code == 404 and "model_not_found" in (exc.detail or "")):
        return None
    models = cfg["models"]
    i = models.index(model) if model in models else -1
    return models[i + 1] if 0 <= i < len(models) - 1 else None


def text_and_citations(resp):
    texts, cites = [], []
    for item in resp.get("output", []):
        if item.get("type") != "message":
            continue
        for part in item.get("content", []):
            if part.get("type") == "output_text":
                texts.append(part.get("text", ""))
                for a in part.get("annotations", []) or []:
                    if a.get("type") == "url_citation":
                        cites.append({"url": a.get("url"), "title": a.get("title")})
    if not texts and resp.get("output_text"):
        texts.append(resp["output_text"])
    return "\n".join(texts), cites


def refused(exc, word):
    return isinstance(exc, ApiError) and exc.code in (400, 422) and word in exc.detail


def ask(cfg, model, text, history, prev, location):
    """One turn. location: the user_location, or None. Returns (response, location used, used_prev)."""
    tool = {"type": "web_search"}
    if location:
        tool["user_location"] = location
    body = {"model": model, "tools": [tool]}
    if prev:
        body.update(input=text, previous_response_id=prev)
    else:
        body["input"] = history + [{"role": "user", "content": text}] if history else text
    try:
        return call(cfg, "POST", "/responses", body), location, bool(prev)
    except ApiError as exc:
        if location and refused(exc, "location"):
            return ask(cfg, model, text, history, prev, None)
        if prev and refused(exc, "previous_response"):
            return ask(cfg, model, text, history, None, location)
        raise


def main():
    from db import connect
    provider = os.environ.get("PROVIDER", "openai").strip() or "openai"
    cfg = config(provider)
    if provider == "meta":      # where the run connects from, and the models Meta lists for it (23 Dec 2026)
        with connect() as con:
            meta_access.record(cfg, call, con, "shopping queries")
    model = pick_model(cfg, provider)
    qids = chosen_query_ids(os.environ.get("QUERY_IDS", ""), datetime.now(CENTRAL).date())
    print("%s shopping query run: model %s, %d tasks: %s" % (provider, model, len(qids), ", ".join(qids)))
    failures = 0
    with connect() as con:
        for qid in qids:
            task, rank_line = prompts.expected_task(cfg["agent"], qid)
            prompt = task + " " + rank_line
            started = datetime.now(CENTRAL).replace(microsecond=0)
            run_id = "%s__%s__r1__%s" % (cfg["agent"], qid, started.strftime("%Y%m%dT%H%M%S%z"))
            prev, history = None, []
            use_location = location_for(qid) if int(qid[-1]) <= 4 else None
            for turn, text in ((0, prompt), (1, FOLLOW_UP)):
                at = datetime.now(CENTRAL).replace(microsecond=0)
                out, cites, resp, err = None, None, None, None
                try:
                    # 22 Dec 2026: the Meta key listed muse-spark-1.2 and 1.3 but answered model_not_found
                    # for both, while muse-spark-1.1 worked. A listed model that is refused gives way to the
                    # next one in the provider's list, for this and the remaining tasks.
                    while True:
                        try:
                            resp, use_location, _ = ask(cfg, model, text, history, prev, use_location)
                            break
                        except ApiError as exc:
                            nxt = next_model(cfg, model, exc)
                            if nxt is None or turn != 0:
                                raise
                            print("%s refused model %s (model_not_found); using %s" % (provider, model, nxt))
                            model = nxt
                    out, cites = text_and_citations(resp)
                    prev = resp.get("id")
                    history += [{"role": "user", "content": text}, {"role": "assistant", "content": out or ""}]
                except Exception as exc:  # noqa: BLE001 — record the failure and carry on
                    err = str(exc)[:1000]
                    failures += 1
                location = (dict(use_location) if use_location else
                            {"type": "none", "note": "no location by design (Prompt v1 rev 4, task %s)" % qid[-1]}
                            if int(qid[-1]) > 4 else {"type": "none", "note": "provider refused user_location"})
                with con.cursor() as cur:
                    cur.execute(
                        "insert into staging.api_returns (run_id, agent, query_id, turn, requested_at, model, location, "
                        "prompt, output_text, citations, response, error) values (%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s,%s::jsonb,%s::jsonb,%s) "
                        "on conflict (run_id, turn) do nothing",
                        (run_id, cfg["agent"], qid, turn, at.isoformat(), model, json.dumps(location), text, out,
                         json.dumps(cites), json.dumps(resp) if resp else None, err))
                con.commit()
                print("%s turn %d: %s" % (run_id, turn, "ERROR " + err if err else "%d chars, %d citations" % (len(out or ""), len(cites or []))))
                if err:
                    break
    print("done, %d failures" % failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
