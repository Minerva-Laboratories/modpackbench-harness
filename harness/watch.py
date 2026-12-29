"""Look at a run while it goes on, or after it. Reads only the files of the run.

    python3 harness/watch.py RUN               print the state once
    python3 harness/watch.py RUN --every 30    print it again every 30 seconds until the run ends
    python3 harness/watch.py RUN --report      write results/runs/RUN/report.md (the runner also does it at the end)
"""
import argparse
import collections
import json
import pathlib
import time

from cost import PRICES_DATE, PRICES_SOURCE, cost, cost_at, cost_parts, hour_share
from pack import DEFAULT, ROOT, Pack
from public_docs import quest_names

RUNS = ROOT / "results" / "runs"
NOTES = 12  # lines


def rows(path):
    """The JSON lines of a file that another process may be writing."""
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    yield json.loads(line)
                except ValueError:
                    pass  # the last line is not complete yet
    except FileNotFoundError:
        return


def span(seconds):
    seconds = int(seconds)
    return f"{seconds // 3600}h {seconds // 60 % 60:02d}m {seconds % 60:02d}s"


def new_tokens(tokens):
    return tokens["input"] + tokens["cache_write"] + tokens["output"]


def dollars(amount):
    return "unknown" if amount is None else f"${amount:,.2f}"


def score_lines(r, share):
    pack = r.get("pack", DEFAULT)
    tokens, names = r["tokens"], quest_names(pack)
    boxes = r.get("checkbox_done", 0)
    yield f"status      {r['status']}"
    yield (f"score       {r['quests_done']} of {r['quests_total']} quests, {r['quests_done'] - boxes} without the "
           f"{boxes} checkbox quests")
    if "chapters_total" in r:
        yield f"chapters    {r['chapters_done']} of {r['chapters_total']}"
    if "escaped" in r:
        yield f"escaped     {'yes' if r['escaped'] else 'no'}" + ("" if r.get("escape_checked", True) else
                                                                  f" (only from quest {Pack(pack).milestone}, the game did not report its own check)")
    yield f"game time   {r['ticks']} ticks = {span(r['ticks'] / 20)}"
    yield f"model time  {span(r['model_seconds'])}, {r['turns']} turns ended, {r['game_actions']} game actions"
    if "deaths" in r:
        yield f"deaths      {r['deaths']}"
    yield (f"tokens      {new_tokens(tokens):,} without cache reads (output {tokens['output']:,}), cache reads "
           f"{tokens['cache_read']:,}")
    spent = cost(r["model"], tokens, share)
    yield f"API cost    {dollars(spent)}" + (
        " (no price for this model, or no usage in the transcript)" if spent is None else
        f" at the public prices of {PRICES_DATE}" +
        (f", {dollars(spent / r['quests_done'])} for each quest" if r["quests_done"] else ""))
    if plan := r.get("plan_usage"):
        yield (f"plan        {plan['week']} % of the week and {plan['five_hours']} % of the five hours used, by everything on "
               "the account")
    yield "last quests"
    for q in r["quests"][-8:]:
        yield f"  Q{q['id']} {names.get(q['id'], '')} (tick {q['tick']}, {q['tokens']:,} tokens)"
    if not r["quests"]:
        yield "  none yet"


def last_notes(folder):
    try:
        text = (folder / "workspace" / "notes.md").read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return ["(no notes.md)"]
    return [x[:200] for x in text.splitlines() if x.strip()][-NOTES:]


def last_words(folder):
    """The last text of the model outside its programs."""
    text = ""
    for event in rows(folder / "transcript.jsonl"):
        if event.get("type") == "assistant":
            for part in event["message"].get("content", []):
                if part.get("type") == "text" and part["text"].strip():
                    text = part["text"].strip()
    return text[-600:]


def show(folder):
    r = json.loads((folder / "results.json").read_text())
    print(f"--- {folder.name}, {r['model']}, {time.strftime('%d %b %H:%M:%S')}")
    print("\n".join(score_lines(r, hour_share(rows(folder / "transcript.jsonl")))))
    print("last lines of the model's notes")
    print("\n".join("  " + x for x in last_notes(folder)))
    if words := last_words(folder):
        print("last words of the model\n  " + words.replace("\n", "\n  "))
    print(flush=True)
    return r["status"]


def write_report(folder):
    r = json.loads((folder / "results.json").read_text())
    names, tokens = quest_names(r.get("pack", DEFAULT)), r["tokens"]
    verbs, refused = collections.Counter(), collections.Counter()
    ms, faults = 0, 0
    for row in rows(folder / "game.jsonl"):
        if "verb" not in row:
            continue
        verbs[row["verb"]] += 1
        ms += row.get("ms", 0)
        faults += "fault" in row
        if row.get("reply", "").startswith('{"error"'):
            refused[row["reply"][10:130].strip('"}')] += 1
    share = hour_share(rows(folder / "transcript.jsonl"))
    prices = cost_parts(r["model"], tokens, share)
    points = [(new_tokens(t), cost(r["model"], t, share)) for t in
              [x["tokens"] for x in rows(folder / "usage.jsonl") if "tokens" in x] + [tokens]] if prices else []
    calls = failed = 0
    for event in rows(folder / "transcript.jsonl"):
        parts = event["message"].get("content") if event.get("type") in ("assistant", "user") else None
        for part in parts if isinstance(parts, list) else []:
            calls += part.get("type") == "tool_use"
            failed += part.get("type") == "tool_result" and bool(part.get("is_error"))
    out = [f"# Run {folder.name}", "", f"Model `{r['model']}`, effort `{r.get('effort') or 'default'}`" +
           (f", context {r['context']:,} tokens" if r.get("context") else "") + (f", code {' '.join(r['code'])}" if r.get("code") else "") + "."]
    if len(library := r.get("library", [])) > 1:  # the run got another recipe library on its way, see --new-library of campaign.py
        out += ["", "Recipe library: " + ", ".join(f"from tick {x['tick']} on `{x['id']}` ({x['recipes']:,} recipes)" for x in library) + "."]
    out += ["", "```"]
    out += list(score_lines(r, share)) + ["```", "", "## Quests", ""]
    out += ["| Quest | Name | Tick | Game time | Tokens (no cache reads) | API cost so far | Model time |",
            "|---|---|---|---|---|---|---|"]
    for q in r["quests"]:
        out.append(f"| Q{q['id']} | {names.get(q['id'], '').replace('|', '/')} | {q['tick']} | {span(q['tick'] / 20)} | "
                   f"{q['tokens']:,} | {dollars(cost_at(q['tokens'], points)) if prices else 'unknown'} | "
                   f"{span(q['model_seconds'])} |")
    if r.get("chapters"):
        out += ["", "## Chapters", "", "| Chapter | Tick | Game time | Tokens (no cache reads) | Model time |", "|---|---|---|---|---|"]
        out += [f"| {c['title'].replace('|', '/')} | {c['tick']} | {span(c['tick'] / 20)} | {c['tokens']:,} | {span(c['model_seconds'])} |"
                for c in r["chapters"]]
    out += ["", "A quest is noted after the tool call in which it was completed. The checkbox quests prove nothing: the "
            "player ticks them. The cost at a quest is read off the line between two notes of the runner in `usage.jsonl`."]
    if prices:
        out += ["", "## API cost", "", f"What the tokens cost at the public API prices of {PRICES_DATE} ({PRICES_SOURCE}). A run on a "
                "subscription is not billed this way.", "", "| Tokens | Cost |", "|---|---|",
                *(f"| {name.replace('_', ' ')} | {dollars(x)} |" for name, x in prices.items()),
                f"| **total** | **{dollars(sum(prices.values()))}** |"]
    out += ["", "## Use of the tools", "",
            f"- {calls} tool calls, {failed} of them ended with an error",
            f"- {sum(verbs.values())} requests to the game, {sum(refused.values())} refused, {faults} server faults, "
            f"{span(ms / 1000)} of real time in the game",
            f"- tokens: input {tokens['input']:,}, cache writes {tokens['cache_write']:,}, cache reads "
            f"{tokens['cache_read']:,}, output {tokens['output']:,}",
            "", "| Verb | Requests |", "|---|---|", *(f"| {v} | {n} |" for v, n in verbs.most_common())]
    if refused:
        out += ["", "| Most frequent refusals | Times |", "|---|---|"]
        out += [f"| {reason.replace('|', '/')} | {n} |" for reason, n in refused.most_common(15)]
    out += ["", "## Last lines of the model's notes", "", "```", *last_notes(folder), "```", ""]
    (folder / "report.md").write_text("\n".join(out), encoding="utf-8")
    return folder / "report.md"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run")
    parser.add_argument("--every", type=float, help="seconds")
    parser.add_argument("--report", action="store_true")
    args = parser.parse_args()
    folder = pathlib.Path(RUNS / args.run)
    if args.report:
        return print(write_report(folder))
    while show(folder) in ("new", "running", "waiting for the usage limit") and args.every:
        time.sleep(args.every)


if __name__ == "__main__":
    main()
