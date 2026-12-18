"""AI Mock Interview & Skill Verification Chat service.

Supports Anthropic/OpenAI evaluation when AI_API_KEY is configured, with strict
JSON validation and a deterministic rubric-based fallback when no API key is set
or if the AI call fails.
"""
import re

import requests

from config import Config
from database.db_connection import log_progress, query, transaction
from models import career as career_model
from models import skill as skill_model
from services import ai_recommender
from services.skill_analyzer import DIFFICULTIES, combine_levels
from services.skill_playbook import GENERIC, PLAYBOOK
from utils import clean_text

TOTAL_QUESTIONS = 3

# skill name -> {difficulty: [(question, [expected_concepts])]}
INTERVIEW_BANK = {
    "HTML": {
        "easy": ("What is semantic HTML and why should we prefer <header>, <nav>, and <main> over plain <div> tags?",
                 ["accessibility", "screen reader", "seo", "meaning", "structure", "landmark"]),
        "medium": ("How do you build an accessible HTML form with proper labels, input types, and client-side validation?",
                   ["label", "for", "required", "type", "aria", "validation", "placeholder"]),
        "hard": ("Explain how the browser builds the DOM and Accessibility Tree, and what happens when you misuse ARIA roles.",
                 ["dom", "accessibility tree", "screen reader", "aria", "native", "semantics", "keyboard"]),
    },
    "CSS": {
        "easy": ("Explain the CSS Box Model and the difference between margin, border, and padding.",
                 ["content", "padding", "border", "margin", "box-sizing", "width"]),
        "medium": ("When would you choose CSS Grid over Flexbox in a real layout, and how do they complement each other?",
                   ["1d", "one-dimensional", "2d", "two-dimensional", "row", "column", "alignment", "layout"]),
        "hard": ("How does CSS specificity work, and how do CSS custom properties (variables) help maintain large stylesheets?",
                 ["specificity", "id", "class", "inline", "cascade", "variables", "theme", "reuse"]),
    },
    "JavaScript": {
        "easy": ("What is the difference between let, const, and var in JavaScript?",
                 ["scope", "block", "hoisting", "reassign", "const", "let", "var"]),
        "medium": ("Explain how Promises and async/await work together, and how you handle errors in async code.",
                   ["promise", "async", "await", "try", "catch", "reject", "resolve", "asynchronous"]),
        "hard": ("Explain closures and the JavaScript event loop (call stack, microtask queue, and callback queue).",
                   ["closure", "lexical", "scope", "event loop", "call stack", "microtask", "promise", "macrotask"]),
    },
    "Responsive Design": {
        "easy": ("What does mobile-first design mean and why is the viewport meta tag necessary?",
                 ["mobile", "viewport", "width", "media query", "scale", "progressive"]),
        "medium": ("How do fluid units (%, rem, vw) and CSS media queries work together to adapt layouts?",
                   ["rem", "em", "percentage", "breakpoint", "media", "grid", "flexbox"]),
        "hard": ("How do you optimize responsive images and avoid layout shifts (CLS) across phone and desktop viewports?",
                 ["srcset", "sizes", "picture", "aspect-ratio", "cls", "width", "height", "performance"]),
    },
    "React": {
        "easy": ("What is the difference between props and state in a React component?",
                 ["props", "parent", "immutable", "state", "internal", "re-render"]),
        "medium": ("How do useState and useEffect work, and why is the dependency array important in useEffect?",
                   ["hook", "dependency", "side effect", "cleanup", "re-render", "infinite loop"]),
        "hard": ("How does React reconciliation use keys, and how do you avoid unnecessary re-renders in large component trees?",
                 ["virtual dom", "key", "reconciliation", "memo", "usememo", "usecallback", "state"]),
    },
    "Web Security": {
        "easy": ("What is Cross-Site Scripting (XSS) and how do template engines like Jinja2 help prevent it?",
                 ["script", "escape", "sanitize", "input", "html", "xss"]),
        "medium": ("Explain SQL Injection and CSRF, and how parameterized queries and CSRF tokens stop them.",
                   ["parameterized", "placeholder", "prepared", "csrf", "token", "session", "cookie"]),
        "hard": ("Describe a secure authentication & session architecture (password hashing, cookies, HTTPS, and rate limiting).",
                 ["bcrypt", "argon2", "salt", "httponly", "samesite", "secure", "https", "rate limit"]),
    },
    "Git & GitHub": {
        "easy": ("Walk through the basic Git workflow from modifying a file to pushing changes to GitHub.",
                 ["status", "add", "commit", "push", "branch", "remote"]),
        "medium": ("What is a merge conflict, why does it happen, and how do you resolve it cleanly?",
                 ["branch", "same line", "conflict", "markers", "merge", "commit", "test"]),
        "hard": ("Compare git merge vs git rebase, and explain how pull requests and code reviews improve team quality.",
                 ["history", "commit", "linear", "merge", "rebase", "pull request", "review"]),
    },
    "REST APIs": {
        "easy": ("Explain the main HTTP methods (GET, POST, PUT/PATCH, DELETE) and common status codes (200, 201, 400, 404).",
                 ["get", "post", "put", "delete", "status", "resource", "json"]),
        "medium": ("How do you design clean REST endpoints and handle authentication and input validation on the server?",
                   ["noun", "plural", "token", "header", "status code", "validation", "error"]),
        "hard": ("What makes an API idempotent, and how would you handle pagination, rate limiting, and versioning?",
                 ["idempotent", "retry", "pagination", "cursor", "offset", "rate limit", "version"]),
    },
    "SQL": {
        "easy": ("What is the difference between WHERE and HAVING, and between INNER JOIN and LEFT JOIN?",
                 ["row", "group", "aggregate", "inner", "left", "null", "match"]),
        "medium": ("What is database normalization (1NF, 2NF, 3NF) and why are foreign keys important?",
                   ["redundancy", "integrity", "foreign key", "dependency", "table", "normal"]),
        "hard": ("How do B-tree indexes speed up queries, when can an index hurt write performance, and what is the leftmost prefix rule?",
                 ["index", "b-tree", "lookup", "insert", "update", "composite", "leftmost", "scan"]),
    },
    "Python Basics": {
        "easy": ("Explain the difference between a list, tuple, set, and dictionary in Python and when to use each.",
                 ["mutable", "immutable", "unique", "key", "value", "order", "hash"]),
        "medium": ("How do list comprehensions, generators, and try/except error handling work in Python?",
                   ["comprehension", "yield", "generator", "memory", "try", "except", "exception"]),
        "hard": ("Explain Python's mutable default argument pitfall and how decorators work under the hood.",
                 ["default", "definition", "none", "decorator", "wrapper", "function", "closure"]),
    },
    "OOP": {
        "easy": ("Explain the four core pillars of OOP: encapsulation, abstraction, inheritance, and polymorphism.",
                 ["encapsulation", "abstraction", "inheritance", "polymorphism", "class", "object"]),
        "medium": ("When should you prefer composition over inheritance when designing classes?",
                   ["composition", "has-a", "is-a", "coupling", "flexible", "inheritance"]),
        "hard": ("Explain two SOLID principles (such as Single Responsibility and Liskov Substitution) with a practical example.",
                 ["single responsibility", "liskov", "interface", "subclass", "maintainable", "change"]),
    },
    "Flask": {
        "easy": ("How does routing work in Flask, and how do Jinja2 templates separate logic from presentation?",
                 ["route", "blueprint", "render_template", "jinja", "view", "url"]),
        "medium": ("Why do we use Flask Blueprints and the application factory pattern (create_app)?",
                   ["blueprint", "modular", "factory", "config", "testing", "circular"]),
        "hard": ("Walk through the request lifecycle in Flask (app context, request context, g, session, and error handlers).",
                 ["context", "g", "session", "before_request", "after_request", "wsgi", "errorhandler"]),
    },
    "Unit Testing": {
        "easy": ("What is the Arrange-Act-Assert pattern and why write unit tests instead of testing everything manually?",
                 ["arrange", "act", "assert", "isolation", "regression", "fast", "automated"]),
        "medium": ("How do pytest fixtures and parametrized tests make a test suite cleaner?",
                   ["fixture", "setup", "parametrize", "reuse", "edge case", "clean"]),
        "hard": ("How do you test code that calls a database or external AI API without making real network calls?",
                 ["mock", "stub", "monkeypatch", "dependency", "deterministic", "offline", "assert"]),
    },
    "Excel": {
        "easy": ("Explain the difference between relative ($A1 vs A1) and absolute ($A$1) cell references in Excel.",
                 ["absolute", "relative", "dollar", "lock", "copy", "formula"]),
        "medium": ("How do PivotTables and XLOOKUP/VLOOKUP help analyze a raw sales table?",
                   ["pivottable", "aggregate", "group", "lookup", "column", "match"]),
        "hard": ("Why is INDEX/MATCH or XLOOKUP safer than VLOOKUP in shared reporting workbooks?",
                 ["left", "insert column", "index", "match", "xlookup", "break", "exact"]),
    },
    "Pandas & NumPy": {
        "easy": ("What is the difference between a pandas Series, a DataFrame, and a NumPy ndarray?",
                 ["1d", "2d", "label", "index", "vectorized", "dtype", "table"]),
        "medium": ("How do you filter rows, handle missing values, and compute group aggregations with groupby()?",
                 ["boolean", "loc", "fillna", "dropna", "groupby", "agg", "mean"]),
        "hard": ("Why are vectorized NumPy/pandas operations much faster than Python for-loops, and how do you avoid SettingWithCopyWarning?",
                 ["c", "vectorized", "loop", "loc", "copy", "view", "chained"]),
    },
    "Statistics": {
        "easy": ("When is the median a better summary of center than the mean?",
                 ["outlier", "skewed", "middle", "average", "robust", "distribution"]),
        "medium": ("Explain what a p-value and a confidence interval tell you in hypothesis testing.",
                   ["null hypothesis", "significance", "0.05", "reject", "interval", "probability"]),
        "hard": ("Explain Type I vs Type II errors and why correlation does not imply causation.",
                 ["false positive", "false negative", "alpha", "power", "confounding", "causation"]),
    },
    "Data Visualization": {
        "easy": ("How do you decide between a bar chart, a line chart, and a scatter plot?",
                 ["category", "time", "trend", "correlation", "numeric", "comparison"]),
        "medium": ("What makes a dashboard chart misleading or hard to read, and how do you fix it?",
                   ["axis", "zero", "label", "clutter", "color", "pie", "scale"]),
        "hard": ("How do you design an executive dashboard that tells a clear story for non-technical stakeholders?",
                 ["audience", "kpi", "hierarchy", "context", "annotation", "actionable"]),
    },
    "Data Cleaning": {
        "easy": ("What are the most common data quality issues you check first in a new dataset?",
                 ["missing", "null", "duplicate", "type", "format", "outlier"]),
        "medium": ("How do you decide whether to drop missing rows vs. impute them with mean, median, or a flag?",
                   ["missing", "percentage", "bias", "median", "mean", "category", "domain"]),
        "hard": ("Explain why fitting scalers or imputers before a train/test split causes data leakage.",
                 ["leakage", "test set", "train", "fit", "transform", "validation", "inflate"]),
    },
    "Power BI": {
        "easy": ("What is Power Query used for compared to the Report View in Power BI?",
                 ["etl", "transform", "clean", "load", "visual", "chart"]),
        "medium": ("Explain star schema modeling (fact vs dimension tables) and why it matters in Power BI.",
                   ["star schema", "fact", "dimension", "relationship", "one-to-many", "performance"]),
        "hard": ("Explain the difference between a DAX calculated column and a measure, including filter context.",
                 ["row context", "filter context", "refresh", "dynamic", "memory", "dax", "calculate"]),
    },
    "Data Structures & Algorithms": {
        "easy": ("Compare arrays and linked lists in terms of memory layout, indexing, and insertion cost.",
                 ["contiguous", "o(1)", "index", "pointer", "o(n)", "insert"]),
        "medium": ("How does a hash map achieve O(1) average lookup, and when should you use a stack vs a queue?",
                   ["hash", "collision", "lifo", "fifo", "stack", "queue", "o(1)"]),
        "hard": ("Compare BFS and DFS on a graph, and explain how Big-O time/space trade-offs guide algorithm choice.",
                 ["bfs", "dfs", "shortest path", "queue", "recursion", "visited", "complexity"]),
    },
    "System Design": {
        "easy": ("Walk through what happens from the moment a user types a URL in the browser to receiving a response.",
                 ["dns", "tcp", "http", "load balancer", "server", "database", "response"]),
        "medium": ("How do caching (e.g. Redis) and load balancing improve latency and availability?",
                   ["cache", "hit", "latency", "load balancer", "horizontal", "replica", "ttl"]),
        "hard": ("Design a URL shortener at scale: discuss hashing/ID generation, database sharding, caching, and bottlenecks.",
                 ["base62", "collision", "read-heavy", "cache", "shard", "redirect", "rate limit"]),
    },
    "Figma": {
        "easy": ("What is the difference between a Group and a Frame in Figma, and why use Auto Layout?",
                 ["frame", "constraints", "auto layout", "responsive", "spacing", "padding"]),
        "medium": ("How do Components and Variants speed up UI design and keep screens consistent?",
                   ["master", "instance", "variant", "override", "reuse", "consistency"]),
        "hard": ("How do you structure Figma Variables and component properties for a clean developer handoff?",
                 ["variables", "tokens", "theme", "light", "dark", "properties", "dev mode"]),
    },
    "Wireframing": {
        "easy": ("What is the difference between a low-fidelity wireframe, a high-fidelity mockup, and a prototype?",
                 ["structure", "layout", "visual", "interactive", "flow", "fast"]),
        "medium": ("How do information architecture and user flows guide your wireframing process?",
                   ["navigation", "hierarchy", "user flow", "entry", "edge case", "task"]),
        "hard": ("How do you validate a wireframe with stakeholders and iterate before committing to visual design?",
                 ["feedback", "goal", "edge case", "error state", "empty state", "iteration"]),
    },
    "User Research": {
        "easy": ("Compare qualitative vs quantitative user research methods with an example of each.",
                 ["interview", "why", "survey", "analytics", "how many", "behavior"]),
        "medium": ("How do you synthesize user interview notes into personas and journey maps?",
                   ["pattern", "pain point", "goal", "persona", "empathy", "journey"]),
        "hard": ("How do you avoid leading questions and confirmation bias during discovery interviews?",
                 ["open-ended", "past behavior", "bias", "listen", "follow-up", "hypothesis"]),
    },
    "Typography & Color": {
        "easy": ("How do you establish clear typographic hierarchy on a content-heavy screen?",
                 ["size", "weight", "contrast", "line-height", "heading", "spacing"]),
        "medium": ("What is the 60-30-10 color rule and how do you check WCAG contrast compliance?",
                   ["primary", "accent", "neutral", "4.5:1", "contrast", "wcag"]),
        "hard": ("Why must semantic UI states (error, warning, success) never rely on color alone?",
                 ["color blind", "icon", "text", "accessible", "redundant", "screen reader"]),
    },
    "Design Systems": {
        "easy": ("What is a design system and what problems does it solve for designers and developers?",
                 ["component", "token", "consistency", "documentation", "reuse", "speed"]),
        "medium": ("What are design tokens and how are they named semantically?",
                   ["color", "spacing", "semantic", "primary", "surface", "variable"]),
        "hard": ("How do you govern component updates, versioning, and deprecation in a growing design system?",
                 ["versioning", "breaking change", "adoption", "documentation", "review", "accessibility"]),
    },
    "Usability Testing": {
        "easy": ("How do you plan a usability test and write unbiased task scenarios for participants?",
                 ["goal", "scenario", "task", "realistic", "unbiased", "success"]),
        "medium": ("What is think-aloud testing and how do you prioritize usability issues by severity?",
                   ["think-aloud", "observe", "friction", "severity", "frequency", "impact"]),
        "hard": ("How do you distinguish between a participant's preference and an actual usability failure during analysis?",
                 ["behavior", "completion", "error", "observation", "sample", "recommendation"]),
    },
    "Accessibility": {
        "easy": ("What are the four WCAG POUR principles (Perceivable, Operable, Understandable, Robust)?",
                 ["perceivable", "operable", "understandable", "robust", "wcag"]),
        "medium": ("How do keyboard navigation, focus order, and alt text make a web app accessible?",
                   ["tab", "focus", "alt", "label", "heading", "keyboard"]),
        "hard": ("How would you audit a dynamic web component (like a modal or dropdown) for screen reader & keyboard accessibility?",
                 ["focus trap", "escape", "aria-expanded", "role", "focus-visible", "announce"]),
    },
    "Linux & Shell Scripting": {
        "easy": ("What do file permission bits (rwx) and the chmod command control in Linux?",
                 ["read", "write", "execute", "owner", "group", "chmod"]),
        "medium": ("How do pipes (|) and tools like grep, awk, or sed work together in Bash?",
                   ["pipe", "stdout", "stdin", "grep", "filter", "stream"]),
        "hard": ("Why use 'set -euo pipefail' in production Bash scripts and how do you handle temporary files safely?",
                 ["exit", "unset", "pipefail", "trap", "mktemp", "error"]),
    },
    "Docker & Containers": {
        "easy": ("What is the difference between a Docker image and a Docker container?",
                 ["image", "template", "container", "running", "instance", "isolated"]),
        "medium": ("How do Docker layer caching and .dockerignore speed up image builds?",
                   ["layer", "cache", "copy", "dependencies", "dockerignore", "rebuild"]),
        "hard": ("Why use multi-stage Dockerfiles and non-root users for production containers?",
                 ["multi-stage", "size", "attack surface", "non-root", "security", "build"]),
    },
    "CI/CD Pipelines": {
        "easy": ("What is Continuous Integration (CI) and why run automated tests on every pull request?",
                 ["commit", "build", "test", "merge", "early", "regression"]),
        "medium": ("How would you structure stages in a CI/CD pipeline (lint, test, build, deploy)?",
                   ["lint", "unit test", "artifact", "stage", "fail fast", "deploy"]),
        "hard": ("Compare rolling, blue-green, and canary deployments in terms of rollback speed and risk.",
                 ["blue-green", "canary", "traffic", "rollback", "downtime", "monitor"]),
    },
    "Cloud Fundamentals": {
        "easy": ("Explain the difference between IaaS, PaaS, and SaaS with a concrete example of each.",
                 ["iaas", "paas", "saas", "infrastructure", "platform", "managed"]),
        "medium": ("Why is IAM least privilege important, and how do security groups protect cloud resources?",
                   ["iam", "least privilege", "role", "firewall", "port", "access"]),
        "hard": ("How do multi-AZ deployments, auto-scaling, and object storage combine to create a resilient architecture?",
                 ["availability zone", "load balancer", "auto-scaling", "redundancy", "failover", "stateless"]),
    },
    "Machine Learning": {
        "easy": ("What is the difference between supervised and unsupervised learning?",
                 ["labeled", "unlabeled", "classification", "regression", "clustering", "target"]),
        "medium": ("How do you detect overfitting and evaluate an imbalanced classification model?",
                   ["validation", "overfitting", "precision", "recall", "f1", "accuracy"]),
        "hard": ("Explain bias-variance trade-off and how cross-validation and regularization address it.",
                 ["bias", "variance", "cross-validation", "regularization", "l1", "l2"]),
    },
    "Deep Learning": {
        "easy": ("Why do neural networks need non-linear activation functions like ReLU?",
                 ["non-linear", "relu", "layer", "complex", "linear", "activation"]),
        "medium": ("How do backpropagation and gradient descent update network weights during training?",
                   ["loss", "gradient", "chain rule", "learning rate", "weights", "optimizer"]),
        "hard": ("What causes vanishing/exploding gradients in deep networks and how do ResNet skip connections or normalization help?",
                 ["vanishing", "gradient", "skip connection", "residual", "batch norm", "layer norm"]),
    },
    "Natural Language Processing": {
        "easy": ("What are tokenization and embeddings in NLP?",
                 ["token", "subword", "vector", "embedding", "meaning", "similarity"]),
        "medium": ("How does self-attention in Transformers improve over older RNN sequence models?",
                   ["attention", "context", "parallel", "long-range", "transformer", "sequence"]),
        "hard": ("Explain how Retrieval-Augmented Generation (RAG) works and how you evaluate its output quality.",
                 ["retrieval", "vector", "context", "hallucination", "grounding", "evaluation"]),
    },
    "TypeScript": {
        "easy": ("How does TypeScript catch bugs earlier than plain JavaScript?",
                 ["static", "compile", "type", "interface", "runtime", "ide"]),
        "medium": ("Compare 'any', 'unknown', and union types with type narrowing in TypeScript.",
                   ["any", "unknown", "union", "narrowing", "typeof", "safe"]),
        "hard": ("How do TypeScript generics and utility types (Partial, Pick, Record) improve reusable APIs?",
                 ["generic", "constraint", "partial", "pick", "type safety", "reusable"]),
    },
    "Node.js & Express": {
        "easy": ("How does Express middleware work in the request-response lifecycle?",
                 ["req", "res", "next", "pipeline", "middleware", "route"]),
        "medium": ("Why can synchronous CPU-heavy tasks hurt Node.js throughput, and how do you avoid blocking the event loop?",
                   ["single-threaded", "event loop", "blocking", "async", "worker", "i/o"]),
        "hard": ("How do you structure validation, centralized async error handling, and graceful shutdown in an Express service?",
                 ["next", "error middleware", "validation", "sigterm", "graceful", "connections"]),
    },
    "Mobile App Development": {
        "easy": ("Why use virtualized list components (like FlatList or ListView.builder) for long mobile lists?",
                 ["memory", "scroll", "render", "visible", "performance", "recycle"]),
        "medium": ("How do you manage state and store sensitive auth tokens securely on iOS and Android?",
                   ["state", "keychain", "keystore", "encrypted", "token", "storage"]),
        "hard": ("How would you design offline-first data synchronization with conflict handling in a mobile app?",
                 ["cache", "queue", "retry", "sync", "conflict", "idempotent"]),
    },
    "Network Security & Cryptography": {
        "easy": ("What does TLS/HTTPS protect against on public networks?",
                 ["encryption", "eavesdropping", "tampering", "certificate", "identity", "integrity"]),
        "medium": ("Compare symmetric encryption, asymmetric encryption, and cryptographic hashing.",
                   ["shared key", "public", "private", "one-way", "hash", "aes", "rsa"]),
        "hard": ("Explain how salted password hashing (Argon2/bcrypt) and defense-in-depth protect user credentials.",
                 ["salt", "rainbow table", "work factor", "bcrypt", "argon2", "defense"]),
    },
    "Product Management & Agile": {
        "easy": ("What makes a well-written Agile user story and acceptance criteria?",
                 ["user", "goal", "value", "acceptance criteria", "testable", "scope"]),
        "medium": ("How do frameworks like RICE or MoSCoW help prioritize a crowded product backlog?",
                   ["reach", "impact", "confidence", "effort", "trade-off", "priority"]),
        "hard": ("How do you combine qualitative user research with leading/lagging metrics to validate a product launch?",
                 ["hypothesis", "leading", "lagging", "retention", "interview", "experiment"]),
    },
}


def _bank_question(skill_name, difficulty, exclude_texts=None):
    exclude = set(exclude_texts or ())
    bank = INTERVIEW_BANK.get(skill_name)
    if bank:
        # Try target difficulty first, then fallback tiers
        order = [difficulty] + [d for d in ("medium", "easy", "hard") if d != difficulty]
        for d in order:
            q_text, concepts = bank[d]
            if q_text not in exclude:
                return d, q_text, list(concepts)

    topics, _ = PLAYBOOK.get(skill_name, GENERIC)
    prompts = [
        ("easy", f"Explain the core purpose of {skill_name} and key concepts like {', '.join(topics[:2])}.",
         [w.lower() for t in topics[:3] for w in re.findall(r"[A-Za-z0-9]+", t) if len(w) > 3]),
        ("medium", f"Describe a practical scenario where you applied {skill_name} ({', '.join(topics[1:4])}) and how you verified your work.",
         [w.lower() for t in topics for w in re.findall(r"[A-Za-z0-9]+", t) if len(w) > 3]),
        ("hard", f"What common mistakes or pitfalls happen when working with {skill_name}, especially around {topics[-1]}, and how do you prevent them?",
         [w.lower() for t in topics for w in re.findall(r"[A-Za-z0-9]+", t) if len(w) > 3]),
    ]
    for d, q_text, concepts in prompts:
        if d == difficulty and q_text not in exclude:
            return d, q_text, concepts[:8]
    for d, q_text, concepts in prompts:
        if q_text not in exclude:
            return d, q_text, concepts[:8]
    return difficulty, prompts[0][1], prompts[0][2]


def evaluate_with_rubric(answer, expected_concepts, difficulty="medium"):
    """Deterministic scoring rubric (1-5) when no AI API key is set or AI fails."""
    text = clean_text(answer, 2000)
    low = text.lower()
    words = re.findall(r"[A-Za-z0-9_+#.-]+", low)
    word_count = len(words)

    concepts = [c.lower() for c in (expected_concepts or []) if c]
    matched = [c for c in concepts if c in low]
    missing = [c for c in concepts if c not in low]

    if word_count < 5:
        return {
            "score": 1,
            "feedback": "Your answer is too brief to demonstrate understanding. Aim for 2–4 clear sentences explaining the concept and why it matters.",
            "strengths": "Attempted response" if word_count else "None noted",
            "missing_points": ", ".join(missing[:4]) if missing else "Core explanation and examples",
        }

    coverage = (len(matched) / len(concepts)) if concepts else min(1.0, word_count / 35.0)
    reasoning_markers = ("because", "therefore", "for example", "such as", "whereas", "instead", "helps", "prevents", "allows", "used to")
    has_reasoning = any(m in low for m in reasoning_markers)

    # Combine concept coverage + explanation depth
    raw = 1.5 + coverage * 2.6 + (0.6 if word_count >= 25 else 0.2 if word_count >= 12 else 0.0) + (0.4 if has_reasoning else 0.0)
    if difficulty == "hard" and coverage < 0.35:
        raw -= 0.4
    score = max(1, min(5, round(raw)))

    if score >= 4:
        feedback = "Strong answer! You covered key technical ideas clearly and explained how they work in practice."
    elif score == 3:
        feedback = "Good foundation. You touched on the main idea, though adding a concrete example and deeper technical detail would make it stronger."
    elif score == 2:
        feedback = "Partial understanding shown. Review the missing concepts below and practice explaining how and why they apply."
    else:
        feedback = "Needs improvement. Your answer missed the core concepts expected for this question."

    strengths = (
        f"Mentioned key concepts: {', '.join(matched[:4])}" if matched
        else "Provided a structured explanation" if word_count >= 15
        else "Gave an initial attempt"
    )
    missing_points = ", ".join(missing[:4]) if missing else "Add a brief real-world trade-off or code example to reach mastery."
    return {
        "score": score,
        "feedback": feedback,
        "strengths": strengths[:400],
        "missing_points": missing_points[:400],
    }


def _validate_ai_eval(data, need_next):
    if not isinstance(data, dict):
        raise ai_recommender.ValidationError("invalid AI response")
    score = data.get("score")
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not 1 <= score <= 5:
        raise ai_recommender.ValidationError("score must be 1-5")
    feedback = clean_text(data.get("feedback"), 800)
    if len(feedback) < 8:
        raise ai_recommender.ValidationError("feedback too short")
    strengths = data.get("strengths", "")
    if isinstance(strengths, list):
        strengths = ", ".join(clean_text(x, 120) for x in strengths[:4] if x)
    else:
        strengths = clean_text(strengths, 400)
    missing = data.get("missing_points", "")
    if isinstance(missing, list):
        missing = ", ".join(clean_text(x, 120) for x in missing[:4] if x)
    else:
        missing = clean_text(missing, 400)

    out = {
        "score": int(round(score)),
        "feedback": feedback,
        "strengths": strengths or "Clear attempt",
        "missing_points": missing or "None",
    }
    if need_next:
        nq = clean_text(data.get("next_question"), 700)
        nd = data.get("next_difficulty", "medium")
        if len(nq) < 10:
            raise ai_recommender.ValidationError("next_question too short")
        out["next_question"] = nq
        out["next_difficulty"] = nd if nd in DIFFICULTIES else "medium"
        concepts = data.get("next_expected_concepts", [])
        if isinstance(concepts, list):
            out["next_expected_concepts"] = ", ".join(clean_text(c, 50) for c in concepts[:6] if c)[:500]
        else:
            out["next_expected_concepts"] = clean_text(concepts, 500)
    return out


def _ai_evaluate_turn(skill_name, career_title, turn_num, total_q, question, user_answer, difficulty, asked_texts):
    need_next = turn_num < total_q
    system = (
        "You are a technical interviewer assessing a student's skill through a concise mock interview. "
        "Respond with ONE JSON object and nothing else (no markdown)."
    )
    shape = {
        "score": "integer 1 to 5 (1=wrong/blank, 3=basic understanding, 5=strong practical mastery)",
        "feedback": "2 concise constructive sentences",
        "strengths": "short phrase of what the student got right",
        "missing_points": "short phrase of key concepts missed or to deepen",
    }
    if need_next:
        shape.update({
            "next_difficulty": "easy|medium|hard (step up if score>=4, step down if score<=2)",
            "next_question": "one clear interview question on this skill not repeating previous questions",
            "next_expected_concepts": ["3-5 short keywords expected in a good answer"],
        })
    prompt = (
        f"Skill: {skill_name}\nTarget career: {career_title or 'General'}\n"
        f"Turn {turn_num} of {total_q} (difficulty: {difficulty})\n"
        f"Question asked: {question}\nStudent answer: {user_answer}\n"
        f"Already asked: {list(asked_texts)}\n\nReturn JSON in this exact shape:\n{shape}"
    )
    raw = ai_recommender._call_api(system, prompt)
    return _validate_ai_eval(ai_recommender.extract_json(raw), need_next=need_next)


def start_interview(user_id, skill_id, career_id=None):
    """Create a new 3-question mock interview session for a skill."""
    skill = query("SELECT id, name, category FROM skills WHERE id=?", (skill_id,), one=True)
    if not skill:
        raise ValueError("Selected skill was not found.")
    career = career_model.get(career_id) if career_id else None
    source = "ai" if ai_recommender.ai_configured() else "fallback"

    diff, q_text, concepts = _bank_question(skill["name"], "medium")
    if ai_recommender.ai_configured():
        try:
            system = "You are a technical interviewer. Return ONE JSON object with keys: question, expected_concepts (list)."
            user_prompt = (
                f"Ask an opening medium-difficulty conceptual/practical interview question for skill '{skill['name']}' "
                f"(target career: {career['title'] if career else 'Software/Tech'})."
            )
            data = ai_recommender.extract_json(ai_recommender._call_api(system, user_prompt))
            candidate = clean_text(data.get("question"), 700)
            if len(candidate) >= 12:
                q_text = candidate
                raw_c = data.get("expected_concepts", [])
                if isinstance(raw_c, list) and raw_c:
                    concepts = [clean_text(x, 50) for x in raw_c[:6] if x]
                source = "ai"
        except (requests.RequestException, ai_recommender.ValidationError, RuntimeError, KeyError, ValueError):
            source = "fallback"

    with transaction() as cur:
        cur.execute(
            "INSERT INTO mock_interviews (user_id, career_id, skill_id, source, status, total_questions) "
            "VALUES (?,?,?,?,'in_progress',?)",
            (user_id, career["id"] if career else None, skill["id"], source, TOTAL_QUESTIONS),
        )
        interview_id = cur.lastrowid
        cur.execute(
            "INSERT INTO mock_interview_turns (interview_id, turn_number, difficulty, question_text, expected_concepts) "
            "VALUES (?,1,?,?,?)",
            (interview_id, diff, q_text, ", ".join(concepts)[:500]),
        )
    return interview_id


def submit_turn_answer(user_id, interview_id, raw_answer):
    """Evaluate the student's current turn answer, save feedback, and advance or finish."""
    interview = query(
        "SELECT m.*, s.name AS skill_name, c.title AS career_title "
        "FROM mock_interviews m JOIN skills s ON s.id=m.skill_id "
        "LEFT JOIN careers c ON c.id=m.career_id "
        "WHERE m.id=? AND m.user_id=?",
        (interview_id, user_id),
        one=True,
    )
    if not interview:
        raise LookupError("Mock interview not found.")
    if interview["status"] == "completed":
        raise ValueError("This mock interview is already completed.")

    turn = query(
        "SELECT * FROM mock_interview_turns WHERE interview_id=? AND user_answer IS NULL "
        "ORDER BY turn_number LIMIT 1",
        (interview_id,),
        one=True,
    )
    if not turn:
        raise ValueError("No pending question found for this interview.")

    answer = clean_text(raw_answer, 2000)
    if len(answer) < 3:
        raise ValueError("Please write a short answer before submitting.")

    asked_rows = query("SELECT question_text FROM mock_interview_turns WHERE interview_id=?", (interview_id,))
    asked_texts = [r["question_text"] for r in asked_rows]
    need_next = turn["turn_number"] < interview["total_questions"]

    eval_data = None
    used_source = interview["source"]
    if ai_recommender.ai_configured():
        try:
            eval_data = _ai_evaluate_turn(
                interview["skill_name"],
                interview["career_title"],
                turn["turn_number"],
                interview["total_questions"],
                turn["question_text"],
                answer,
                turn["difficulty"],
                asked_texts,
            )
            used_source = "ai"
        except (requests.RequestException, ai_recommender.ValidationError, RuntimeError, KeyError, ValueError):
            eval_data = None
            used_source = "fallback"

    if eval_data is None:
        concepts = [c.strip() for c in (turn["expected_concepts"] or "").split(",") if c.strip()]
        eval_data = evaluate_with_rubric(answer, concepts, turn["difficulty"])
        if need_next:
            nxt_diff = "hard" if eval_data["score"] >= 4 else ("easy" if eval_data["score"] <= 2 else "medium")
            nd, nq, nc = _bank_question(interview["skill_name"], nxt_diff, exclude_texts=asked_texts)
            eval_data["next_difficulty"] = nd
            eval_data["next_question"] = nq
            eval_data["next_expected_concepts"] = ", ".join(nc)[:500]

    with transaction() as cur:
        cur.execute(
            "UPDATE mock_interview_turns SET user_answer=?, score=?, feedback=?, strengths=?, "
            "missing_points=?, answered_at=datetime('now','localtime') WHERE id=?",
            (
                answer,
                eval_data["score"],
                eval_data["feedback"][:800],
                eval_data["strengths"][:400],
                eval_data["missing_points"][:400],
                turn["id"],
            ),
        )
        next_turn = None
        summary_payload = None
        if need_next:
            cur.execute(
                "INSERT INTO mock_interview_turns (interview_id, turn_number, difficulty, question_text, expected_concepts) "
                "VALUES (?,?,?,?,?)",
                (
                    interview_id,
                    turn["turn_number"] + 1,
                    eval_data["next_difficulty"],
                    eval_data["next_question"][:700],
                    eval_data.get("next_expected_concepts", "")[:500],
                ),
            )
            next_turn = {
                "turn_number": turn["turn_number"] + 1,
                "difficulty": eval_data["next_difficulty"],
                "question_text": eval_data["next_question"],
            }
        else:
            cur.execute("SELECT score FROM mock_interview_turns WHERE interview_id=?", (interview_id,))
            scores = [int(r["score"]) for r in cur.fetchall() if r["score"] is not None]
            avg = round(sum(scores) / len(scores), 2) if scores else float(eval_data["score"])
            awarded = max(1, min(5, round(avg)))
            awarded_name = Config.LEVELS[awarded]
            summary = (
                f"Completed {interview['total_questions']}-question mock interview on {interview['skill_name']} "
                f"with an average score of {avg}/5. Verified interview level: {awarded_name}."
            )
            cur.execute(
                "UPDATE mock_interviews SET status='completed', source=?, avg_score=?, awarded_level=?, "
                "overall_summary=?, completed_at=datetime('now','localtime') WHERE id=?",
                (used_source, avg, awarded, summary[:800], interview_id),
            )
            existing = skill_model.user_levels(user_id).get(interview["skill_id"]) or {}
            blended = combine_levels(existing.get("self_level"), existing.get("quiz_level"), awarded)
            cur.execute(
                "INSERT INTO user_skills (user_id, skill_id, level, self_level, quiz_level, interview_level, assessed_at) "
                "VALUES (?,?,?,?,?,?,datetime('now','localtime')) "
                "ON CONFLICT(user_id, skill_id) DO UPDATE SET "
                "level=excluded.level, interview_level=excluded.interview_level, assessed_at=datetime('now','localtime')",
                (
                    user_id,
                    interview["skill_id"],
                    blended,
                    existing.get("self_level"),
                    existing.get("quiz_level"),
                    awarded,
                ),
            )
            log_progress(
                user_id,
                "mock_interview",
                f"Mock interview ({interview['skill_name']}): {awarded_name} ({avg}/5)",
                skill_id=interview["skill_id"],
                level=blended,
                cur=cur,
            )
            summary_payload = {
                "avg_score": avg,
                "awarded_level": awarded,
                "awarded_level_name": awarded_name,
                "blended_level": blended,
                "blended_level_name": Config.LEVELS[blended],
                "overall_summary": summary,
            }

    return {
        "turn": {
            "turn_number": turn["turn_number"],
            "score": eval_data["score"],
            "feedback": eval_data["feedback"],
            "strengths": eval_data["strengths"],
            "missing_points": eval_data["missing_points"],
        },
        "completed": not need_next,
        "next_turn": next_turn,
        "summary": summary_payload,
        "source": used_source,
    }


def get_interview(user_id, interview_id):
    row = query(
        "SELECT m.*, s.name AS skill_name, c.title AS career_title "
        "FROM mock_interviews m JOIN skills s ON s.id=m.skill_id "
        "LEFT JOIN careers c ON c.id=m.career_id "
        "WHERE m.id=? AND m.user_id=?",
        (interview_id, user_id),
        one=True,
    )
    if not row:
        return None
    row["turns"] = query(
        "SELECT * FROM mock_interview_turns WHERE interview_id=? ORDER BY turn_number",
        (interview_id,),
    )
    return row
