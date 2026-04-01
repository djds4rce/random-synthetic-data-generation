import json
import sys
from pathlib import Path

INPUT_FILE = Path("output") / "mermaid_data.jsonl"
OUTPUT_FILE = Path("output") / "mermaid_data_fixed.jsonl"

STRIP_SUFFIX = " Output ONLY valid Mermaid.js syntax inside a ```mermaid code block."


def fix_user_message(content):
    if content.endswith(STRIP_SUFFIX):
        content = content[: -len(STRIP_SUFFIX)].rstrip()
    return content


def main():
    if not INPUT_FILE.exists():
        print(f"Error: {INPUT_FILE} not found.")
        sys.exit(1)

    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        lines = f.readlines()

    print(f"Processing {len(lines)} samples...")

    fixed_count = 0
    out_lines = []

    for i, line in enumerate(lines):
        sample = json.loads(line)
        changed = False

        for msg in sample["messages"]:
            if msg["role"] == "user" and STRIP_SUFFIX in msg["content"]:
                msg["content"] = fix_user_message(msg["content"])
                changed = True

        if changed:
            fixed_count += 1

        out_lines.append(json.dumps(sample, ensure_ascii=False) + "\n")

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.writelines(out_lines)

    print(f"Fixed {fixed_count}/{len(lines)} samples.")
    print(f"Output: {OUTPUT_FILE}")
    print(f"\nRun this to replace the original:")
    print(f'  copy /Y "{OUTPUT_FILE}" "{INPUT_FILE}"')
    print(f'  del "{OUTPUT_FILE}"')


if __name__ == "__main__":
    main()
