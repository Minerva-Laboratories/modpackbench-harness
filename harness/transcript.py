"""Print a run's transcript in a short form, to read how the model worked.

    python3 harness/transcript.py RUN [--from N] [--to N] [--width CHARS]

One numbered block per tool call: what the model wrote, its program, and the reply.
"""
import argparse
import json

from watch import RUNS, rows


def short(text, width):
    text = text.strip()
    return text if len(text) <= width else f"{text[:width * 2 // 3]}\n  [...{len(text) - width}...]\n{text[-width // 3:]}"


def text_of(content):
    if isinstance(content, str):
        return content
    return "\n".join(p.get("text", "") for p in content or [])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run")
    parser.add_argument("--from", dest="first", type=int, default=0)
    parser.add_argument("--to", type=int, default=10 ** 9)
    parser.add_argument("--width", type=int, default=900)
    args = parser.parse_args()
    number = 0
    for event in rows(RUNS / args.run / "transcript.jsonl"):
        out = []
        if event.get("type") == "runner":
            out.append("RUNNER " + event["message"])
        elif event.get("type") in ("assistant", "user") and isinstance(event["message"].get("content"), list):
            for part in event["message"]["content"]:
                kind = part.get("type")
                if kind == "text":
                    out.append("SAYS " + short(part["text"], args.width))
                elif kind == "tool_use":
                    number += 1
                    given = part["input"]
                    body = given.get("code") or given.get("content") or json.dumps(given)
                    out.append(f"--- {number} {part['name'].split('__')[-1]} {given.get('path', '')}\n" + short(body, args.width))
                elif kind == "tool_result":
                    out.append(("ERROR " if part.get("is_error") else "REPLY ") + short(text_of(part.get("content")), args.width))
        if args.first <= number <= args.to:
            for text in out:
                print(text)


if __name__ == "__main__":
    main()
