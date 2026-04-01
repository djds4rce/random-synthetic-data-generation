import asyncio
import aiohttp
import json
import random
import subprocess
import sys
from pathlib import Path

MODEL = "Qwen3_5-9B-Q8_0"
API_URL = "http://127.0.0.1:1337/v1/chat/completions"
TARGET_SAMPLES = 2000
MAX_CONCURRENT = 1
MAX_RETRIES = 5
INITIAL_BACKOFF = 1.0
MAX_BACKOFF = 60.0
TEMPERATURE = 0.7
MAX_TOKENS = 2048
LOG_EVERY = 50
MAX_REGENERATIONS = 3

OUTPUT_DIR = Path("output")
OUTPUT_FILE = OUTPUT_DIR / "mermaid_data.jsonl"
CHECK_SCRIPT = Path(__file__).parent / "mermaid_check.js"

SYSTEM_PROMPT = (
    "You are a Mermaid.js diagram code generator. Given a description, output ONLY a valid Mermaid.js diagram inside a ```mermaid code block. No explanations.\n\n"
    "CRITICAL SYNTAX RULES:\n"
    "- Use ONLY plain ASCII. No Unicode dashes (use - only), no smart quotes (use \" only), no & (use 'and')\n"
    "- Every diagram MUST start with the correct keyword on line 1\n"
    "- Do NOT mix syntax from different diagram types\n"
    "- Node IDs must be alphanumeric (A-Z, a-z, 0-9). Use brackets for labels: A[Label Text]\n"
    "- All tasks in gantt charts need a task name followed by a colon, then either a start date and duration, or 'after <id>' and a duration\n\n"
    "VALID DIAGRAM TYPES AND SYNTAX:\n\n"
    "FLOWCHART - starts with 'graph TD' or 'graph LR' or 'flowchart TD':\n"
    "```mermaid\n"
    "graph TD\n"
    "    A[Start] --> B{Decision}\n"
    "    B -->|Yes| C[Action 1]\n"
    "    B -->|No| D[Action 2]\n"
    "    C --> E[End]\n"
    "    D --> E\n"
    "```\n\n"
    "SEQUENCE DIAGRAM - starts with 'sequenceDiagram':\n"
    "```mermaid\n"
    "sequenceDiagram\n"
    "    participant A as Alice\n"
    "    participant B as Bob\n"
    "    A->>B: Hello\n"
    "    B-->>A: Hi there\n"
    "    A-)B: Note this\n"
    "```\n\n"
    "CLASS DIAGRAM - starts with 'classDiagram':\n"
    "```mermaid\n"
    "classDiagram\n"
    "    class Animal {\n"
    "        +String name\n"
    "        +makeSound()\n"
    "    }\n"
    "    class Dog {\n"
    "        +fetch()\n"
    "    }\n"
    "    Dog --|> Animal\n"
    "```\n\n"
    "STATE DIAGRAM - starts with 'stateDiagram-v2':\n"
    "```mermaid\n"
    "stateDiagram-v2\n"
    "    [*] --> Idle\n"
    "    Idle --> Processing : start\n"
    "    Processing --> Done : finish\n"
    "    Done --> [*]\n"
    "```\n\n"
    "ER DIAGRAM - starts with 'erDiagram':\n"
    "```mermaid\n"
    "erDiagram\n"
    "    CUSTOMER ||--o{ ORDER : places\n"
    "    CUSTOMER {\n"
    "        int id PK\n"
    "        string name\n"
    "    }\n"
    "    ORDER {\n"
    "        int id PK\n"
    "        string status\n"
    "    }\n"
    "```\n\n"
    "GANTT CHART - starts with 'gantt':\n"
    "```mermaid\n"
    "gantt\n"
    "    title Project Plan\n"
    "    dateFormat YYYY-MM-DD\n"
    "    section Phase 1\n"
    "    Task A               :a1, 2024-01-01, 10d\n"
    "    Task B               :a2, after a1, 5d\n"
    "    section Phase 2\n"
    "    Task C               :b1, after a2, 7d\n"
    "```\n\n"
    "PIE CHART - starts with 'pie':\n"
    "```mermaid\n"
    "pie title Market Share\n"
    '    "Company A" : 40\n'
    '    "Company B" : 30\n'
    '    "Company C" : 20\n'
    '    "Other" : 10\n'
    "```\n\n"
    "GIT GRAPH - starts with 'gitGraph':\n"
    "```mermaid\n"
    "gitGraph\n"
    "    commit\n"
    "    commit\n"
    "    branch develop\n"
    "    checkout develop\n"
    "    commit\n"
    "    commit\n"
    "    checkout main\n"
    "    merge develop\n"
    "    commit\n"
    "```\n\n"
    "MINDMAP - starts with 'mindmap':\n"
    "```mermaid\n"
    "mindmap\n"
    "  root((Central Topic))\n"
    "    Topic A\n"
    "      Subtopic A1\n"
    "      Subtopic A2\n"
    "    Topic B\n"
    "      Subtopic B1\n"
    "```\n"
)

PHRASING_TEMPLATES = [
    "Create a {diagram_type} that shows {description}",
    "Generate a {diagram_type} diagram for {description}",
    "Draw a {diagram_type} illustrating {description}",
    "I need a {diagram_type} for {description}",
    "Can you make a {diagram_type} showing {description}",
    "Design a {diagram_type} that represents {description}",
    "Build a {diagram_type} diagram depicting {description}",
    "Write Mermaid.js code for a {diagram_type} showing {description}",
    "Produce a {diagram_type} that visualizes {description}",
    "Create a {diagram_type} with {description}",
    "Make me a {diagram_type} about {description}",
    "Show a {diagram_type} for {description}",
    "Visualize {description} as a {diagram_type}",
    "Represent {description} using a {diagram_type}",
    "Sketch a {diagram_type} for {description}",
    "Construct a {diagram_type} that maps out {description}",
    "Develop a {diagram_type} diagram for {description}",
    "Please create a {diagram_type} of {description}",
    "I want a {diagram_type} diagram that demonstrates {description}",
    "Draft a {diagram_type} showing {description}",
    "Illustrate {description} with a {diagram_type}",
    "Model {description} as a {diagram_type}",
    "Create a {diagram_type} to represent {description}",
    "Build a {diagram_type} that outlines {description}",
    "Help me create a {diagram_type} for {description}",
]

DIAGRAM_TYPES = {
    "flowchart": {
        "display_name": "flowchart",
        "keyword_hint": "graph TD",
        "keywords": ["graph ", "flowchart "],
        "weight": 25,
        "descriptions": {
            "simple": [
                "a simple decision process with yes/no outcomes",
                "the steps to make a cup of tea",
                "a basic login flow with username and password check",
                "a simple file upload process with success and failure",
                "the workflow for sending an email",
                "a temperature check flow with hot, warm, and cold outcomes",
                "a simple calculator operation flow for add, subtract, multiply",
                "the steps to reset a password via email link",
                "a basic search flow: enter query, show results or no results",
                "a simple approval flow with approve or reject",
            ],
            "medium": [
                "a user registration process with email verification, profile setup, and welcome email",
                "an e-commerce checkout flow from cart to order confirmation with payment options",
                "a customer support escalation process from ticket creation to resolution",
                "a CI/CD pipeline from code commit through build, test, staging, and production deployment",
                "a document approval workflow with multiple reviewer levels",
                "a student course enrollment process with prerequisites check and payment",
                "an employee leave request approval chain with manager and HR steps",
                "a bug triage process from report to assignment to resolution and verification",
                "a data import pipeline with validation, transformation, and loading steps",
                "a hotel booking flow from search to reservation to check-in",
                "an insurance claim process from filing to investigation to settlement",
                "a content publishing workflow from draft to review to publish",
            ],
            "complex": [
                "a microservices architecture with service discovery, load balancing, circuit breakers, retry logic, and health checks",
                "a multi-tenant SaaS onboarding flow with plan selection, team setup, integration config, data migration, and training",
                "a disaster recovery process with failover detection, traffic rerouting, data sync, and rollback procedures",
                "a comprehensive order fulfillment system with inventory check, warehouse selection, packaging, shipping carrier assignment, tracking, and delivery confirmation",
                "a KYC verification process with document upload, OCR extraction, biometric matching, AML screening, and risk scoring",
                "a real-time bidding system with bid request parsing, user profiling, ad selection, price optimization, and bid response",
            ],
        },
    },
    "sequence": {
        "display_name": "sequence diagram",
        "keyword_hint": "sequenceDiagram",
        "keywords": ["sequenceDiagram"],
        "weight": 20,
        "descriptions": {
            "simple": [
                "a basic HTTP request and response between client and server",
                "a user login sequence with username/password validation",
                "a simple ping-pong message exchange between two services",
                "a database read query from application to database",
                "a file download sequence from client to CDN",
                "a DNS lookup sequence from browser to DNS server",
                "a simple email send flow from client to SMTP server",
                "a token validation sequence between client and auth server",
            ],
            "medium": [
                "an OAuth2 authentication flow between client, auth server, resource server, and user",
                "an API gateway routing sequence with rate limiting, authentication, and backend service calls",
                "a payment processing flow involving customer, merchant, payment gateway, bank, and fraud detection",
                "a WebSocket connection establishment with handshake, messaging, and close",
                "a cache invalidation protocol between application, cache layer, and database",
                "a service-to-service communication for order processing with inventory, payment, and notification services",
                "a real-time chat message flow with typing indicators and read receipts",
                "a file upload sequence with chunked upload, progress tracking, and completion notification",
                "a distributed transaction with two-phase commit across multiple databases",
                "a user registration flow with email verification and welcome sequence",
            ],
            "complex": [
                "a comprehensive microservice choreography for an e-commerce order with cart service, inventory service, payment service, shipping service, notification service, and event broker",
                "a Kubernetes pod startup sequence with API server, etcd, scheduler, kubelet, container runtime, and health probes",
                "a distributed saga pattern for travel booking with flight, hotel, car rental compensations and orchestrator",
                "a multi-region database replication sequence with primary, secondaries, conflict resolution, and consistency checks",
            ],
        },
    },
    "class": {
        "display_name": "class diagram",
        "keyword_hint": "classDiagram",
        "keywords": ["classDiagram"],
        "weight": 15,
        "descriptions": {
            "simple": [
                "a basic Animal hierarchy with Dog and Cat subclasses",
                "a simple Shape class with Circle, Rectangle, and Triangle",
                "a Vehicle class with Car and Bicycle subclasses",
                "a basic User and Role relationship",
                "a simple File system with File and Directory",
                "a Logger interface with FileLogger and ConsoleLogger",
            ],
            "medium": [
                "an e-commerce domain with Product, Category, Cart, Order, Customer, and Payment classes",
                "a university system with Student, Professor, Course, Department, Enrollment, and Grade",
                "a library management system with Book, Member, Loan, Reservation, and Fine",
                "a social media platform with User, Post, Comment, Like, Follow, and Notification",
                "a banking system with Account, Customer, Transaction, Loan, and Branch",
                "a project management tool with Project, Task, Team, Member, Sprint, and Milestone",
                "a restaurant system with Menu, MenuItem, Order, Table, Waiter, and Bill",
                "a hospital system with Patient, Doctor, Appointment, Prescription, and Department",
            ],
            "complex": [
                "a comprehensive e-commerce platform with Product, ProductVariant, Category, Inventory, Cart, CartItem, Order, OrderItem, Customer, Address, Payment, PaymentMethod, Shipment, ShipmentItem, Review, and Coupon classes with full relationships",
                "a full software development ecosystem with Project, Repository, Branch, Commit, PullRequest, Review, Issue, Label, Milestone, CI/CD Pipeline, Build, TestSuite, TestCase, Deployment, Environment, Team, and Member",
            ],
        },
    },
    "state": {
        "display_name": "state diagram",
        "keyword_hint": "stateDiagram-v2",
        "keywords": ["stateDiagram"],
        "weight": 10,
        "descriptions": {
            "simple": [
                "a traffic light cycling through red, yellow, and green",
                "a door that can be open or closed with lock/unlock",
                "a simple toggle switch with on and off states",
                "a document with draft, published, and archived states",
                "a basic task with todo, in-progress, and done states",
                "a light bulb with on and off states controlled by a switch",
            ],
            "medium": [
                "an order lifecycle from created through payment, processing, shipped, delivered, and completed with cancel at any point",
                "a TCP connection state machine with closed, listen, syn-sent, syn-received, established, fin-wait, close-wait, and time-wait",
                "a git branch states: local commits, pushed, behind remote, ahead of remote, diverged, merged, and deleted",
                "a bug lifecycle from new, assigned, in-progress, code-review, testing, verified, closed, and reopened",
                "a user account states: unverified, active, suspended, deactivated, and deleted with transitions",
                "a payment transaction through initiated, processing, authorized, captured, settled, failed, and refunded",
                "a job application pipeline: applied, screening, interview, technical, offer, accepted, rejected, withdrawn",
            ],
            "complex": [
                "a comprehensive order fulfillment state machine with sub-states for payment verification, fraud check, warehouse allocation, packing, quality check, carrier handoff, in-transit tracking, out-for-delivery, delivery attempt, delivered, and return processing",
                "a Kubernetes pod lifecycle with pending, container-creating, running, succeeded, failed, crashloop-backoff, and all init-container and probe sub-states",
            ],
        },
    },
    "er": {
        "display_name": "ER diagram",
        "keyword_hint": "erDiagram",
        "keywords": ["erDiagram"],
        "weight": 10,
        "descriptions": {
            "simple": [
                "a simple blog with users and posts",
                "a basic todo app with users and tasks",
                "a simple library with books and authors",
                "a basic student and course enrollment",
                "a minimal e-commerce with products and orders",
                "a simple messaging app with users and messages",
            ],
            "medium": [
                "an e-commerce database with users, products, categories, orders, order_items, payments, and reviews",
                "a university database with students, professors, courses, departments, enrollments, grades, and classrooms",
                "a social media database with users, posts, comments, likes, follows, messages, and notifications",
                "a hospital management database with patients, doctors, departments, appointments, prescriptions, medications, and billing",
                "a project management database with projects, teams, members, tasks, sprints, comments, and attachments",
                "a music streaming database with users, artists, albums, tracks, playlists, playlists_tracks, and listening_history",
                "a real estate database with properties, agents, buyers, sellers, listings, offers, and transactions",
            ],
            "complex": [
                "a comprehensive e-commerce platform with users, addresses, products, product_variants, categories, product_images, inventory, shopping_carts, cart_items, orders, order_items, payments, payment_methods, shipments, shipment_tracking, reviews, review_images, coupons, coupon_usage, wishlists, wishlist_items, and returns",
                "a full banking system with customers, accounts, account_types, transactions, transaction_types, cards, card_transactions, loans, loan_payments, branches, employees, audit_logs, and fraud_alerts",
            ],
        },
    },
    "gantt": {
        "display_name": "Gantt chart",
        "keyword_hint": "gantt",
        "keywords": ["gantt"],
        "weight": 5,
        "descriptions": {
            "simple": [
                "a 2-week sprint with planning, development, testing, and review",
                "a simple project with research, design, and implementation phases",
                "a basic website launch plan with design, content, and deployment",
                "a short training program with introduction, practice, and assessment",
                "a weekend home renovation schedule",
            ],
            "medium": [
                "a 6-month software development project timeline with requirements, design, development, testing, UAT, and deployment",
                "a marketing campaign timeline from strategy through creative, production, launch, and analysis",
                "a product launch schedule with market research, product development, beta testing, marketing, and go-to-market",
                "an office construction project from permits to foundation, framing, electrical, plumbing, finishing, and inspection",
                "an academic semester plan with lectures, assignments, midterms, projects, and finals",
                "a data migration project with assessment, planning, mapping, testing, execution, and validation",
            ],
            "complex": [
                "a comprehensive enterprise software implementation with discovery, requirements, architecture design, infrastructure setup, data migration planning, module development, integration testing, UAT, training, pilot rollout, full deployment, and post-go-live support spanning 18 months",
            ],
        },
    },
    "pie": {
        "display_name": "pie chart",
        "keyword_hint": "pie",
        "keywords": ["pie"],
        "weight": 5,
        "descriptions": {
            "simple": [
                "a simple pie chart showing favorite pizza toppings",
                "a basic breakdown of daily time allocation",
                "a simple chart of pet ownership statistics",
                "a basic pie chart of transportation mode usage",
                "a simple breakdown of favorite programming languages",
                "a basic chart of email types received",
            ],
            "medium": [
                "a company budget allocation across departments: engineering, marketing, sales, operations, HR, and R&D",
                "a website traffic source breakdown: organic search, paid search, social media, direct, referral, and email",
                "a household monthly expense breakdown: housing, food, transport, utilities, entertainment, savings, and other",
                "a smartphone market share distribution among major brands",
                "a project time distribution across phases: planning, development, testing, deployment, and maintenance",
                "an energy consumption breakdown by source: solar, wind, hydro, nuclear, natural gas, and coal",
                "a student grade distribution across A, B, C, D, and F",
            ],
            "complex": [
                "a detailed cloud infrastructure cost breakdown: compute (EC2, Lambda, ECS), storage (S3, EBS, EFS), database (RDS, DynamoDB, ElastiCache), networking (VPC, CloudFront, Route53), monitoring (CloudWatch, X-Ray), security (WAF, Shield, KMS), and management tools",
            ],
        },
    },
    "gitgraph": {
        "display_name": "Git graph",
        "keyword_hint": "gitGraph",
        "keywords": ["gitGraph"],
        "weight": 5,
        "descriptions": {
            "simple": [
                "a simple feature branch workflow with main and one feature branch merged back",
                "a basic hotfix flow: branch from main, fix, merge back",
                "a simple two-branch workflow with main and develop",
                "a basic release flow with a release branch merged to main",
                "a simple fork and merge workflow",
            ],
            "medium": [
                "a GitFlow workflow with main, develop, feature, release, and hotfix branches",
                "a GitHub Flow with main, multiple feature branches, pull requests, and merges",
                "a release branching strategy with main, release branches, and hotfix branches",
                "a trunk-based development workflow with short-lived feature branches and main",
                "a collaborative workflow with main, develop, two feature branches, and a release branch",
                "a release train model with scheduled release branches from develop to main",
            ],
            "complex": [
                "a comprehensive enterprise Git workflow with main, develop, multiple feature branches, release branches for v1, v2, hotfix on v1, cherry-pick to develop, merge to main, tagging, and multiple contributor commits across all branches",
            ],
        },
    },
    "mindmap": {
        "display_name": "mindmap",
        "keyword_hint": "mindmap",
        "keywords": ["mindmap"],
        "weight": 5,
        "descriptions": {
            "simple": [
                "a simple mindmap of a healthy lifestyle with exercise, diet, and sleep",
                "a basic mindmap of a software project with frontend, backend, and database",
                "a simple mindmap of learning a language with reading, writing, speaking, and listening",
                "a basic mindmap of a business plan with product, market, and finance",
                "a simple mindmap of a vacation plan with destination, activities, and packing",
                "a basic mindmap of a computer system with hardware, software, and networking",
            ],
            "medium": [
                "a detailed mindmap of software architecture topics: frontend (React, Vue, Angular), backend (Node, Python, Java), databases (SQL, NoSQL), DevOps (CI/CD, containers, monitoring), and security",
                "a comprehensive mindmap of a marketing strategy: branding, digital marketing (SEO, SEM, social, email), content strategy, analytics, and budget",
                "a detailed mindmap of machine learning: supervised learning (classification, regression), unsupervised (clustering, dimensionality reduction), deep learning (CNN, RNN, transformers), and MLOps",
                "a mindmap of a product launch: market research, product development, pricing, marketing channels, sales strategy, and customer support",
                "a detailed mindmap of cloud computing: IaaS, PaaS, SaaS, serverless, containers, microservices, and security",
                "a mindmap of a startup ecosystem: founders, investors, mentors, accelerators, legal, and operations",
            ],
            "complex": [
                "a comprehensive mindmap of a full-stack web development curriculum covering HTML/CSS, JavaScript (ES6+, DOM, async), frontend frameworks (React hooks, Redux, Next.js, Vue, Angular), backend (Node.js, Express, Python/Django, Java/Spring), databases (PostgreSQL, MongoDB, Redis), APIs (REST, GraphQL, WebSockets), DevOps (Docker, Kubernetes, AWS, CI/CD, Terraform), testing (Jest, Cypress, TDD), security (OWASP, JWT, OAuth), and soft skills",
            ],
        },
    },
}


class MermaidChecker:
    def __init__(self):
        self.proc = None

    async def start(self):
        if not CHECK_SCRIPT.exists():
            print(
                f"Warning: {CHECK_SCRIPT} not found. Skipping real-time verification."
            )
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
            print("Warning: Node.js not found. Skipping real-time verification.")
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


def pick_diagram_type():
    types = list(DIAGRAM_TYPES.keys())
    weights = [DIAGRAM_TYPES[t]["weight"] for t in types]
    return DIAGRAM_TYPES[random.choices(types, weights=weights, k=1)[0]]


def pick_complexity():
    return random.choices(["simple", "medium", "complex"], weights=[30, 50, 20], k=1)[0]


def generate_prompt():
    diagram = pick_diagram_type()
    complexity = pick_complexity()
    desc = random.choice(diagram["descriptions"][complexity])
    template = random.choice(PHRASING_TEMPLATES)
    base_prompt = template.format(
        diagram_type=diagram["display_name"], description=desc
    )
    user_prompt = f"{base_prompt}\n\nUse the '{diagram['keyword_hint']}' diagram type."
    return {
        "diagram_key": diagram["display_name"],
        "keywords": diagram["keywords"],
        "complexity": complexity,
        "user_prompt": user_prompt,
    }


def generate_all_prompts(n):
    prompts = []
    for _ in range(n):
        prompts.append(generate_prompt())
    return prompts


def validate_mermaid_keywords(text, keywords):
    for kw in keywords:
        if kw in text:
            return True
    return False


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
    "\u2190": "<-",
    "\u2192": "->",
    "\u2194": "<->",
    "\u21d0": "<=",
    "\u21d2": "=>",
    "\u00ab": "<<",
    "\u00bb": ">>",
    "\u00e2\u0080\u0099": "'",
    "\u00e2\u0080\u009c": '"',
    "\u00e2\u0080\u009d": '"',
    "\u00e2\u0080\u0093": "-",
    "\u00e2\u0080\u0094": "-",
}


def sanitize_mermaid_code(code):
    for char, replacement in UNICODE_REPLACEMENTS.items():
        code = code.replace(char, replacement)
    lines = code.split("\n")
    cleaned = []
    for line in lines:
        line = line.replace("&", "and")
        result = []
        for ch in line:
            if ord(ch) < 128:
                result.append(ch)
        cleaned.append("".join(result))
    return "\n".join(cleaned)


def count_existing_samples():
    if not OUTPUT_FILE.exists():
        return 0
    count = 0
    with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
        for _ in f:
            count += 1
    return count


async def call_api(session, prompt_data, semaphore):
    async with semaphore:
        backoff = INITIAL_BACKOFF
        for attempt in range(MAX_RETRIES):
            try:
                headers = {"Content-Type": "application/json"}
                payload = {
                    "model": MODEL,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": prompt_data["user_prompt"]},
                    ],
                    "temperature": TEMPERATURE,
                    "max_tokens": MAX_TOKENS,
                }
                async with session.post(
                    API_URL,
                    headers=headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=120),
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
                    elif resp.status == 429:
                        wait = backoff + random.uniform(0, 1)
                        print(
                            f"  Rate limited (attempt {attempt + 1}/{MAX_RETRIES}), waiting {wait:.1f}s..."
                        )
                        await asyncio.sleep(wait)
                        backoff = min(backoff * 2, MAX_BACKOFF)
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


async def process_batch(session, batch, semaphore, checker):
    tasks = [call_api(session, p, semaphore) for p in batch]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    validated = []
    retry_slots = []

    for prompt_data, result in zip(batch, results):
        if isinstance(result, Exception) or result is None:
            retry_slots.append(prompt_data)
            continue

        mermaid_code = extract_mermaid_code(result)
        mermaid_code = sanitize_mermaid_code(mermaid_code)

        if not validate_mermaid_keywords(mermaid_code, prompt_data["keywords"]):
            retry_slots.append(prompt_data)
            continue

        is_valid = await checker.check(mermaid_code)
        if is_valid:
            sample = {
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt_data["user_prompt"]},
                    {
                        "role": "assistant",
                        "content": f"```mermaid\n{mermaid_code}\n```",
                    },
                ]
            }
            validated.append(sample)
        else:
            retry_slots.append(prompt_data)

    return validated, retry_slots


async def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    checker = MermaidChecker()
    checker_started = await checker.start()

    existing = count_existing_samples()
    needed = TARGET_SAMPLES - existing
    if needed <= 0:
        print(f"Already have {existing} samples. Target of {TARGET_SAMPLES} reached.")
        await checker.stop()
        return 0

    print(f"Existing samples: {existing}")
    print(f"Samples needed:   {needed}")
    print(f"API:              {API_URL}")
    print(f"Model:            {MODEL}")
    print(f"Concurrency:      {MAX_CONCURRENT}")
    print(f"Verify real-time: {checker_started}")
    print(f"Output:           {OUTPUT_FILE}")
    print()

    prompts = generate_all_prompts(needed)
    semaphore = asyncio.Semaphore(MAX_CONCURRENT)
    total_generated = 0
    total_discarded = 0

    async with aiohttp.ClientSession() as session:
        pending = list(prompts)
        batch_size = MAX_CONCURRENT

        while pending and total_generated < needed:
            batch = pending[:batch_size]
            pending = pending[batch_size:]

            validated, retry_slots = await process_batch(
                session, batch, semaphore, checker
            )

            if validated:
                with open(OUTPUT_FILE, "a", encoding="utf-8") as f:
                    for s in validated:
                        f.write(json.dumps(s, ensure_ascii=False) + "\n")
                total_generated += len(validated)

            for prompt_data in retry_slots:
                prompt_data["_retries"] = prompt_data.get("_retries", 0) + 1
                if prompt_data["_retries"] <= MAX_REGENERATIONS:
                    new_prompt = generate_prompt()
                    new_prompt["_retries"] = prompt_data["_retries"]
                    pending.append(new_prompt)
                    total_discarded += 1
                else:
                    total_discarded += 1

            current_total = existing + total_generated
            if (
                current_total % LOG_EVERY < batch_size
                or current_total == existing + total_generated
            ):
                pct = (current_total / TARGET_SAMPLES) * 100
                print(
                    f"Progress: {current_total}/{TARGET_SAMPLES} ({pct:.1f}%) | "
                    f"Validated: {total_generated} | Discarded: {total_discarded} | "
                    f"Pending: {len(pending)}"
                )

    await checker.stop()

    final_count = count_existing_samples()
    print(f"\nDone! Total samples in file: {final_count}")
    print(f"Discarded (invalid mermaid): {total_discarded}")
    if final_count < TARGET_SAMPLES:
        print(
            f"Note: {TARGET_SAMPLES - final_count} more samples needed. Re-run to generate more."
        )
    return final_count


def run_verification(input_file=None):
    verify_script = Path(__file__).parent / "verify.js"
    if not verify_script.exists():
        print("verify.js not found, skipping verification.")
        return
    cmd = ["node", str(verify_script)]
    if input_file:
        cmd.append(str(input_file))
    print("\nRunning Mermaid.js syntax verification...")
    try:
        subprocess.run(cmd, check=False)
    except FileNotFoundError:
        print("Node.js not found. Install Node.js to enable verification.")
    except Exception as e:
        print(f"Verification failed: {e}")


if __name__ == "__main__":
    if "--verify-only" in sys.argv:
        idx = sys.argv.index("--verify-only")
        f = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else None
        run_verification(f)
    else:
        count = asyncio.run(main())
        if "--verify" in sys.argv and count > 0:
            run_verification()
