import json
import sys
from pathlib import Path
from datasets import Dataset

INPUT_FILE = Path("output") / "mermaid_data.jsonl"


def load_jsonl(path):
    samples = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                samples.append(json.loads(line))
    return samples


def main():
    if len(sys.argv) < 2:
        print("Usage: python upload_to_hf.py <repo_id> [split_name]")
        print("Example: python upload_to_hf.py username/mermaid-diagrams train")
        sys.exit(1)

    repo_id = sys.argv[1]
    split = sys.argv[2] if len(sys.argv) > 2 else "train"

    if not INPUT_FILE.exists():
        print(f"Error: {INPUT_FILE} not found.")
        sys.exit(1)

    print(f"Loading {INPUT_FILE}...")
    samples = load_jsonl(INPUT_FILE)
    print(f"Loaded {len(samples)} samples")

    messages_list = [s["messages"] for s in samples]

    dataset = Dataset.from_dict({"messages": messages_list})
    print(f"Dataset features: {dataset.features}")
    print(f"Dataset size: {len(dataset)}")

    print(f"\nPushing to {repo_id} (split: {split})...")
    dataset.push_to_hub(repo_id, split=split)
    print("Done!")


if __name__ == "__main__":
    main()
