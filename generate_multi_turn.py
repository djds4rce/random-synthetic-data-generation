import asyncio
import aiohttp
import json
import random
import sys
from pathlib import Path

MODEL = "Qwen3_5-9B-Q8_0"
API_URL = "http://127.0.0.1:1337/v1/chat/completions"
MAX_CONCURRENT = 5
MAX_RETRIES = 5
INITIAL_BACKOFF = 1.0
MAX_BACKOFF = 60.0
TEMPERATURE = 0.7
MAX_TOKENS = 2048
LOG_EVERY = 50
MIN_EDIT_TURNS = 1
MAX_EDIT_TURNS = 3

INPUT_FILE = Path("output") / "mermaid_data.jsonl"
OUTPUT_FILE = Path("output") / "mermaid_multi_data.jsonl"
CHECK_SCRIPT = Path(__file__).parent / "mermaid_check.js"

EDIT_SYSTEM_SUFFIX = (
    "\n\nWhen the user asks you to modify the diagram, "
    "output the COMPLETE updated diagram inside a ```mermaid code block. "
    "Do NOT output only the changes. Output the full diagram every time. "
    "No explanations."
)

DIAGRAM_KEYWORDS_MAP = {
    "graph ": ["graph TD", "graph LR", "graph TB", "graph RL", "graph BT"],
    "flowchart ": ["flowchart TD", "flowchart LR", "flowchart TB", "flowchart RL"],
    "sequenceDiagram": ["sequenceDiagram"],
    "classDiagram": ["classDiagram"],
    "stateDiagram": ["stateDiagram-v2"],
    "erDiagram": ["erDiagram"],
    "gantt": ["gantt"],
    "pie": ["pie"],
    "gitGraph": ["gitGraph"],
    "mindmap": ["mindmap"],
}

ALL_KEYWORDS = list(DIAGRAM_KEYWORDS_MAP.keys())

EDIT_TEMPLATES = {
    "flowchart": [
        "Add a new node called '{label}' connected from {node}",
        "Add a new node called '{label}' that connects to {node}",
        "Remove the {node} node",
        "Rename {node} to '{label}'",
        "Add a connection from {node} to a new node '{label}'",
        "Change the label on {node} to '{label}'",
        "Add a decision diamond '{label}' between {node} and the next step",
        "Add an error handling branch from {node} going to a new node '{label}'",
        "Merge {node} into a single node called '{label}'",
        "Add a parallel path from {node} to a new node '{label}'",
        "Move {node} to connect directly to {node2} instead",
        "Add a feedback loop from {node} back to {node2}",
        "Simplify by removing {node} and connecting its inputs directly to its outputs",
    ],
    "sequenceDiagram": [
        "Add a new participant called '{label}'",
        "Add a message from {node} to {label} saying '{text}'",
        "Remove the message between {node} and {node2}",
        "Add an alt/else block where {node} checks {text}",
        "Add a loop where {node} retries sending to {node2} up to 3 times",
        "Add a note over {node} saying '{text}'",
        "Add an activation box for {node} when it receives a message from {node2}",
        "Change the message from {node} to {node2} to say '{text}'",
        "Add a delay of 5 seconds after {node} sends to {node2}",
    ],
    "classDiagram": [
        "Add a new class called '{label}' with a method called '{text}'",
        "Add an inheritance relationship where {label} extends {node}",
        "Add a composition relationship from {node} to '{label}'",
        "Add a new attribute '{text}' to {node}",
        "Remove {node} from the diagram",
        "Add an interface called '{label}' that {node} implements",
        "Add an association from {node} to a new class '{label}'",
        "Add a method '{text}' to {node}",
        "Rename {node} to '{label}'",
    ],
    "stateDiagram": [
        "Add a new state called '{label}'",
        "Add a transition from {node} to '{label}' triggered by '{text}'",
        "Remove the {node} state",
        "Rename {node} to '{label}'",
        "Add a transition from {node} back to {node2}",
        "Add a guard condition '{text}' on the transition from {node} to {node2}",
        "Split {node} into two sub-states '{label}' and '{text}'",
        "Add a final state after {node}",
    ],
    "erDiagram": [
        "Add a new entity called '{label}'",
        "Add a one-to-many relationship from {node} to '{label}'",
        "Add a new attribute '{text}' to {node}",
        "Remove the {node} entity",
        "Add a many-to-many relationship between {node} and '{label}'",
        "Rename {node} to '{label}'",
        "Add a foreign key '{text}' in {node} referencing {node2}",
    ],
    "gantt": [
        "Add a new task called '{label}' in {node} section starting after the previous task for 5 days",
        "Remove the {node} task",
        "Rename {node} to '{label}'",
        "Change {node} task duration to 10 days",
        "Add a milestone called '{label}' after {node}",
        "Add a new section called '{label}' with a task '{text}'",
        "Make {node} depend on {node2} instead",
        "Split {node} into two tasks '{label}' and '{text}'",
    ],
    "pie": [
        "Add a new slice called '{label}' with value {value}",
        "Remove the {label} slice",
        "Change the value of {label} to {value}",
        "Rename '{label}' to '{text}'",
        "Merge '{label}' and '{text}' into a single slice",
    ],
    "gitGraph": [
        "Add a new commit on the current branch with message '{text}'",
        "Create a new branch called '{label}' from the current position",
        "Merge {node} into the current branch",
        "Add a tag called '{label}' on the latest commit",
        "Add two more commits on {node}",
        "Cherry-pick the latest commit from {node} onto the current branch",
    ],
    "mindmap": [
        "Add a new child node '{label}' under {node}",
        "Remove the {node} branch",
        "Rename {node} to '{label}'",
        "Add a sibling node '{label}' next to {node}",
        "Move {node} to be a child of {node2}",
        "Add a deeper subtopic '{text}' under {node}",
    ],
}

LABEL_WORDS = [
    "Validation",
    "Error Handler",
    "Logger",
    "Cache",
    "Queue",
    "Auth",
    "Backup",
    "Monitor",
    "Retry",
    "Timeout",
    "Notification",
    "Admin",
    "Report",
    "Analytics",
    "Scheduler",
    "Filter",
    "Encoder",
    "Parser",
    "Config",
    "Middleware",
    "Gateway",
    "Proxy",
    "Handler",
    "Listener",
    "Tracker",
    "Inspector",
    "Manager",
    "Builder",
    "Converter",
    "Registry",
]

ACTION_PHRASES = [
    "Processing complete",
    "Data received",
    "Request sent",
    "Check status",
    "Initialize",
    "Shutdown",
    "Validate input",
    "Process response",
    "Handle exception",
    "Return result",
    "Start sequence",
    "End sequence",
    "Send notification",
    "Log event",
    "Update record",
    "Fetch data",
]

NODE_NAMES = [
    "Start",
    "End",
    "Process",
    "Check",
    "Validate",
    "Submit",
    "Review",
    "Approve",
    "Reject",
    "Complete",
    "Initialize",
    "Finish",
    "Handle",
    "Send",
    "Receive",
    "Update",
    "Create",
    "Delete",
    "Read",
    "Write",
]


def detect_diagram_type(code):
    for kw in ALL_KEYWORDS:
        if kw in code:
            return kw.strip()
    return None


def extract_nodes(code):
    nodes = set()
    for line in code.split("\n"):
        line = line.strip()
        if not line or line.startswith("%%") or line.startswith("title"):
            continue
        for pattern in [
            r"([A-Z][A-Za-z0-9_]*)\[",
            r"([A-Z][A-Za-z0-9_]*)\{",
            r"([A-Z][A-Za-z0-9_]*)\(",
            r"([A-Z][A-Za-z0-9_]*)>",
        ]:
            import re

            for m in re.finditer(pattern, line):
                nodes.add(m.group(1))
    for line in code.split("\n"):
        line = line.strip()
        if ":" in line and not line.startswith("%%"):
            parts = line.split(":")
            if len(parts) >= 2:
                task_id = parts[1].strip().split(",")[0].strip()
                if task_id and task_id[0].isalpha():
                    nodes.add(task_id)
    return list(nodes)


def extract_sections(code):
    sections = []
    for line in code.split("\n"):
        stripped = line.strip()
        if stripped.startswith("section "):
            sections.append(stripped[8:].strip())
    return sections


def extract_participants(code):
    participants = []
    for line in code.split("\n"):
        stripped = line.strip()
        if stripped.startswith("participant "):
            parts = stripped.split(" as ")
            name = parts[-1].strip() if " as " in stripped else stripped[12:].strip()
            participants.append(name)
        elif "->" in stripped or "--" in stripped:
            for token in (
                stripped.replace("->>", " ")
                .replace("-->>", " ")
                .replace("->", " ")
                .replace("--", " ")
                .replace(":", " ")
                .split()
            ):
                if token and token[0].isupper() and len(token) < 20:
                    participants.append(token)
    return list(dict.fromkeys(participants))


def extract_class_names(code):
    names = []
    for line in code.split("\n"):
        stripped = line.strip()
        if stripped.startswith("class ") and "{" not in stripped[:8]:
            names.append(stripped[6:].strip().rstrip(" {"))
    return list(dict.fromkeys(names))


def extract_entity_names(code):
    names = []
    for line in code.split("\n"):
        stripped = line.strip()
        if stripped and stripped[0].isupper() and not stripped.startswith("%%"):
            for word in stripped.split():
                if word.isupper() and len(word) > 1 and word not in ("PK", "FK", "UK"):
                    names.append(word)
    return list(dict.fromkeys(names))


def extract_task_ids(code):
    ids = []
    for line in code.split("\n"):
        stripped = line.strip()
        if ":" in stripped and not stripped.startswith(
            ("title", "dateFormat", "axisFormat", "%%")
        ):
            parts = stripped.split(":", 1)
            if len(parts) == 2:
                after_colon = parts[1].strip()
                first_part = after_colon.split(",")[0].strip()
                if first_part and (first_part[0].isalpha() or first_part[0] == "~"):
                    task_name = parts[0].strip()
                    ids.append(task_name if task_name else first_part)
    return list(dict.fromkeys(ids))


def extract_pie_labels(code):
    labels = []
    for line in code.split("\n"):
        stripped = line.strip()
        if stripped.startswith('"') and ":" in stripped:
            label = stripped.split(":")[0].strip().strip('"')
            if label:
                labels.append(label)
    return labels


def extract_branch_names(code):
    branches = []
    for line in code.split("\n"):
        stripped = line.strip()
        if stripped.startswith("branch "):
            branches.append(stripped[7:].strip())
        elif stripped.startswith("checkout "):
            branches.append(stripped[9:].strip())
    return list(dict.fromkeys(branches))


def extract_mindmap_nodes(code):
    nodes = []
    for line in code.split("\n"):
        stripped = line.strip()
        if (
            stripped
            and not stripped.startswith("mindmap")
            and not stripped.startswith("root")
        ):
            clean = stripped
            for ch in "((":
                clean = clean.split(ch)[0]
            clean = clean.strip()
            if clean and not clean.startswith("%%"):
                nodes.append(clean)
    return nodes


def extract_state_names(code):
    states = []
    for line in code.split("\n"):
        stripped = line.strip()
        if stripped and not stripped.startswith(("[*", "stateDiagram", "%%")):
            if "-->" in stripped:
                parts = stripped.split("-->")
                for p in parts:
                    p = p.split(":")[0].strip()
                    if p and p != "[*]":
                        states.append(p)
            elif ":" not in stripped and stripped[0].isupper():
                states.append(stripped)
    return list(dict.fromkeys(states))


def generate_edit_prompt(diagram_type, code):
    templates = EDIT_TEMPLATES.get(diagram_type, EDIT_TEMPLATES["flowchart"])
    template = random.choice(templates)

    label = random.choice(LABEL_WORDS)
    text = random.choice(ACTION_PHRASES)
    value = str(random.randint(5, 50))

    if diagram_type in ("graph", "flowchart"):
        nodes = extract_nodes(code)
        node = random.choice(nodes) if nodes else "A"
        node2 = random.choice([n for n in nodes if n != node] or nodes or ["B"])
        return template.format(node=node, node2=node2, label=label, text=text)
    elif diagram_type == "sequenceDiagram":
        participants = extract_participants(code)
        node = random.choice(participants) if participants else "Alice"
        node2 = random.choice(
            [p for p in participants if p != node] or participants or ["Bob"]
        )
        return template.format(
            node=node,
            node2=node2,
            label=label,
            text=text,
        )
    elif diagram_type == "classDiagram":
        classes = extract_class_names(code)
        node = random.choice(classes) if classes else "Base"
        node2 = random.choice([c for c in classes if c != node] or classes or ["Child"])
        return template.format(node=node, node2=node2, label=label, text=text)
    elif diagram_type in ("stateDiagram", "stateDiagram-v2"):
        states = extract_state_names(code)
        node = random.choice(states) if states else "Start"
        node2 = random.choice([s for s in states if s != node] or states or ["End"])
        return template.format(node=node, node2=node2, label=label, text=text)
    elif diagram_type == "erDiagram":
        entities = extract_entity_names(code)
        node = random.choice(entities) if entities else "USER"
        node2 = random.choice(
            [e for e in entities if e != node] or entities or ["ORDER"]
        )
        return template.format(node=node, node2=node2, label=label, text=text)
    elif diagram_type == "gantt":
        tasks = extract_task_ids(code)
        sections = extract_sections(code)
        node = random.choice(tasks) if tasks else "Task 1"
        node2 = random.choice(tasks or ["Task 2"])
        section = random.choice(sections) if sections else "Phase 1"
        return template.format(
            node=node,
            node2=node2,
            label=label,
            text=text,
            section=section,
        )
    elif diagram_type == "pie":
        labels = extract_pie_labels(code)
        node = random.choice(labels) if labels else "Other"
        return template.format(label=node, text=text, value=value)
    elif diagram_type == "gitGraph":
        branches = extract_branch_names(code)
        node = random.choice(branches) if branches else "main"
        return template.format(node=node, label=label, text=text)
    elif diagram_type == "mindmap":
        nodes = extract_mindmap_nodes(code)
        node = random.choice(nodes) if nodes else "Topic A"
        node2 = random.choice([n for n in nodes if n != node] or nodes or ["Topic B"])
        return template.format(node=node, node2=node2, label=label, text=text)
    else:
        node = random.choice(NODE_NAMES)
        node2 = random.choice([n for n in NODE_NAMES if n != node])
        return template.format(node=node, node2=node2, label=label, text=text)


class MermaidChecker:
    def __init__(self):
        self.proc = None

    async def start(self):
        if not CHECK_SCRIPT.exists():
            print(f"Warning: {CHECK_SCRIPT} not found. Skipping verification.")
            return False
        try:
            self.proc = await asyncio.create_subprocess_exec(
                "node",
                str(CHECK_SCRIPT),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            print("Mermaid checker subprocess started.")
            return True
        except FileNotFoundError:
            print("Warning: Node.js not found. Skipping verification.")
            return False

    async def check(self, code):
        if self.proc is None:
            return True
        req = json.dumps({"id": 1, "code": code}) + "\n"
        self.proc.stdin.write(req.encode("utf-8"))
        await self.proc.stdin.drain()
        line = await self.proc.stdout.readline()
        if not line:
            return True
        try:
            result = json.loads(line.decode("utf-8").strip())
            return result.get("valid", False)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return True

    async def stop(self):
        if self.proc and self.proc.returncode is None:
            self.proc.stdin.close()
            await self.proc.wait()


def extract_mermaid_code(response_text):
    if "```mermaid" in response_text:
        start = response_text.index("```mermaid") + len("```mermaid")
        if "```" in response_text[start:]:
            end = response_text.index("```", start)
            return response_text[start:end].strip()
    if "```" in response_text:
        start = response_text.index("```") + 3
        first_newline = response_text.find("\n", start)
        if first_newline != -1:
            start = first_newline + 1
        if "```" in response_text[start:]:
            end = response_text.index("```", start)
            return response_text[start:end].strip()
    return response_text.strip()


UNICODE_REPLACEMENTS = {
    "\u2010": "-",
    "\u2011": "-",
    "\u2012": "-",
    "\u2013": "-",
    "\u2014": "-",
    "\u2015": "-",
    "\u2212": "-",
    "\ufe58": "-",
    "\ufe63": "-",
    "\uff0d": "-",
    "\u2018": "'",
    "\u2019": "'",
    "\u201a": "'",
    "\u201b": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u201e": '"',
    "\u201f": '"',
    "\u00ab": '"',
    "\u00bb": '"',
    "\u2032": "'",
    "\u2033": '"',
    "\u300c": '"',
    "\u300d": '"',
    "\u300e": '"',
    "\u300f": '"',
    "\u00a0": " ",
    "\u202f": " ",
    "\u2002": " ",
    "\u2003": " ",
    "\u2009": " ",
    "\u200a": " ",
    "\u2026": "...",
    "\u00b7": ".",
    "\u2022": "*",
    "\u2023": ">",
    "\u25cf": "*",
    "\u25cb": "o",
    "\u00ae": "(R)",
    "\u2122": "(TM)",
    "\u00a9": "(C)",
    "\u00b0": "deg",
    "\u00b1": "+/-",
    "\u00d7": "x",
    "\u00f7": "/",
    "\u2264": "<=",
    "\u2265": ">=",
    "\u2260": "!=",
}


def sanitize_mermaid_code(code):
    for char, replacement in UNICODE_REPLACEMENTS.items():
        code = code.replace(char, replacement)
    lines = code.split("\n")
    cleaned = []
    for line in lines:
        line = line.replace("&", "and")
        cleaned.append("".join(ch for ch in line if ord(ch) < 128))
    return "\n".join(cleaned)


def count_existing_samples():
    if not OUTPUT_FILE.exists():
        return 0
    count = 0
    with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
        for _ in f:
            count += 1
    return count


async def call_api(session, messages, semaphore):
    async with semaphore:
        backoff = INITIAL_BACKOFF
        for attempt in range(MAX_RETRIES):
            try:
                headers = {"Content-Type": "application/json"}
                payload = {
                    "model": MODEL,
                    "messages": messages,
                    "temperature": TEMPERATURE,
                    "max_tokens": MAX_TOKENS,
                }
                async with session.post(
                    API_URL,
                    headers=headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=180),
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        content = (
                            data.get("choices", [{}])[0]
                            .get("message", {})
                            .get("content", "")
                        )
                        if content:
                            return content
                        return None
                    else:
                        body = await resp.text()
                        print(
                            f"  API error {resp.status} (attempt {attempt + 1}/{MAX_RETRIES}): {body[:200]}"
                        )
                        await asyncio.sleep(backoff)
                        backoff = min(backoff * 2, MAX_BACKOFF)
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                print(f"  Connection error (attempt {attempt + 1}/{MAX_RETRIES}): {e}")
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, MAX_BACKOFF)
        return None


def load_single_turn_samples():
    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        samples = []
        for line in f:
            line = line.strip()
            if line:
                samples.append(json.loads(line))
    return samples


async def generate_multi_turn(session, base_sample, semaphore, checker):
    base_messages = base_sample["messages"]

    system_msg = next(m for m in base_messages if m["role"] == "system")
    user_msg = next(m for m in base_messages if m["role"] == "user")
    assistant_msg = next(m for m in base_messages if m["role"] == "assistant")

    original_code = extract_mermaid_code(assistant_msg["content"])
    diagram_type = detect_diagram_type(original_code)
    if not diagram_type:
        return None

    multi_system = {
        "role": "system",
        "content": system_msg["content"] + EDIT_SYSTEM_SUFFIX,
    }

    conversation = [
        multi_system,
        {"role": "user", "content": user_msg["content"]},
        {"role": "assistant", "content": assistant_msg["content"]},
    ]

    current_code = original_code
    num_edits = random.randint(MIN_EDIT_TURNS, MAX_EDIT_TURNS)

    for edit_num in range(num_edits):
        edit_prompt = generate_edit_prompt(diagram_type, current_code)
        conversation.append({"role": "user", "content": edit_prompt})

        response = await call_api(session, conversation, semaphore)
        if not response:
            return None

        new_code = extract_mermaid_code(response)
        new_code = sanitize_mermaid_code(new_code)

        is_valid = await checker.check(new_code)
        if not is_valid:
            conversation.pop()
            continue

        current_code = new_code
        conversation.append(
            {
                "role": "assistant",
                "content": f"```mermaid\n{new_code}\n```",
            }
        )

    has_edits = sum(1 for m in conversation if m["role"] == "user") > 1
    if not has_edits:
        return None

    return {"messages": conversation}


async def main():
    if not INPUT_FILE.exists():
        print(f"Error: {INPUT_FILE} not found.")
        print("Run generate_data.py first to create single-turn samples.")
        sys.exit(1)

    samples = load_single_turn_samples()
    print(f"Loaded {len(samples)} single-turn samples from {INPUT_FILE}")

    checker = MermaidChecker()
    checker_started = await checker.start()

    existing = count_existing_samples()
    print(f"Existing multi-turn samples: {existing}")
    print(f"Target: {len(samples)} multi-turn samples")
    print(f"API: {API_URL}")
    print(f"Model: {MODEL}")
    print(f"Edits per sample: {MIN_EDIT_TURNS}-{MAX_EDIT_TURNS}")
    print(f"Concurrency: {MAX_CONCURRENT}")
    print(f"Output: {OUTPUT_FILE}")
    print()

    random.shuffle(samples)
    if existing > 0:
        samples = samples[existing:]

    semaphore = asyncio.Semaphore(MAX_CONCURRENT)
    total_generated = 0
    total_failed = 0

    async with aiohttp.ClientSession() as session:
        batch_size = MAX_CONCURRENT
        for i in range(0, len(samples), batch_size):
            batch = samples[i : i + batch_size]
            tasks = [generate_multi_turn(session, s, semaphore, checker) for s in batch]
            results = await asyncio.gather(*tasks, return_exceptions=True)

            for result in results:
                if isinstance(result, Exception) or result is None:
                    total_failed += 1
                else:
                    with open(OUTPUT_FILE, "a", encoding="utf-8") as f:
                        f.write(json.dumps(result, ensure_ascii=False) + "\n")
                    total_generated += 1

            current_total = existing + total_generated
            if current_total % LOG_EVERY < batch_size:
                pct = (current_total / (existing + len(samples))) * 100
                print(
                    f"Progress: {current_total}/{existing + len(samples)} ({pct:.1f}%) | "
                    f"Generated: {total_generated} | Failed: {total_failed}"
                )

    await checker.stop()

    final_count = count_existing_samples()
    print(f"\nDone! Total multi-turn samples: {final_count}")
    print(f"  Generated this run: {total_generated}")
    print(f"  Failed: {total_failed}")


if __name__ == "__main__":
    asyncio.run(main())
