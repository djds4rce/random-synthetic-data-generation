import json
import csv
import sys
from pathlib import Path

INPUT_FILE = Path("output") / "mermaid_data.jsonl"
OUTPUT_FILE = Path("output") / "mermaid_data.csv"


def main():
    if not INPUT_FILE.exists():
        print(f"Error: {INPUT_FILE} not found.")
        sys.exit(1)

    samples = []
    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                samples.append(json.loads(line))

    print(f"Loaded {len(samples)} samples")

    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["system", "user", "assistant"])
        for s in samples:
            msgs = {m["role"]: m["content"] for m in s["messages"]}
            writer.writerow(
                [
                    msgs.get("system", ""),
                    msgs.get("user", ""),
                    msgs.get("assistant", ""),
                ]
            )

    print(f"Wrote {len(samples)} rows to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
