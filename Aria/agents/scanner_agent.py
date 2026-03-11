"""
agents/scanner_agent.py (ARIA v2)
----------------------------------
Agent 1 — The Codebase Scanner (UPGRADED)

OLD way: 1 Groq call per file = 11 API calls for 11 files
NEW way: AST parser reads everything = ZERO Groq calls during scan
         Groq called ONCE at the end to write the human report

This is what makes ARIA a REAL agent — it understands code
using actual code analysis tools, not by asking an LLM to guess.
"""

import os
import ast
import re
import json
import logging
from typing import Dict, List, Tuple
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, SystemMessage
from memory.knowledge_base import KnowledgeBase
from config.settings import (
    GROQ_API_KEY, LLM_MODEL, LLM_TEMPERATURE,
    SUPPORTED_EXTENSIONS, SKIP_FOLDERS, KNOWLEDGE_BASE_DIR
)
from state.aria_state import ARIAState

logger = logging.getLogger(__name__)

# Groq is only used ONCE at the very end for the human report
llm = ChatGroq(
    api_key     = GROQ_API_KEY,
    model_name  = LLM_MODEL,
    temperature = LLM_TEMPERATURE,
    max_tokens  = 2000
)

# ════════════════════════════════════════════════════════════════
#  TOOL 1 — AST ANALYSER
#  Reads Python file structure without any LLM
# ════════════════════════════════════════════════════════════════

def ast_analyse_file(file_path: str, content: str) -> Dict:
    """
    Uses Python AST to extract real code structure.
    ZERO Groq calls. Reads actual code.
    """
    result = {
        "functions":   [],
        "classes":     [],
        "imports":     [],
        "has_tests":   False,
        "complexity":  1,
        "line_count":  len(content.splitlines()),
        "description": ""
    }

    try:
        # Sanitise content (remove null bytes that break ast.parse on Windows/certain encodings)
        clean_content = content.replace("\x00", "")
        tree = ast.parse(clean_content)

        # Extract all function names
        result["functions"] = [
            node.name for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef)
        ]

        # Extract all class names
        result["classes"] = [
            node.name for node in ast.walk(tree)
            if isinstance(node, ast.ClassDef)
        ]

        # Extract all imports
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    result["imports"].append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    result["imports"].append(node.module)

        # Check if this is a test file
        result["has_tests"] = (
            "test" in file_path.lower() or
            any(f.startswith("test_") for f in result["functions"])
        )

        # Cyclomatic complexity — counts decision points
        for node in ast.walk(tree):
            if isinstance(node, (
                ast.If, ast.While, ast.For,
                ast.ExceptHandler, ast.With,
                ast.Assert, ast.comprehension
            )):
                result["complexity"] += 1

        # Build description from what we found — NO Groq needed
        parts = []
        if result["classes"]:
            parts.append(f"Classes: {', '.join(result['classes'][:3])}")
        if result["functions"]:
            parts.append(f"Functions: {', '.join(result['functions'][:5])}")
        if result["imports"]:
            parts.append(f"Uses: {', '.join(result['imports'][:4])}")
        result["description"] = " | ".join(parts) if parts else f"File with {result['line_count']} lines"

    except SyntaxError:
        # Non-Python or invalid syntax — describe based on content
        result["description"] = f"File with {result['line_count']} lines"
    except Exception as e:
        logger.error(f"AST error for {file_path}: {e}")

    return result


# ════════════════════════════════════════════════════════════════
#  TOOL 2 — SECURITY SCANNER
#  Finds real security issues using regex. ZERO Groq calls.
# ════════════════════════════════════════════════════════════════

SECRET_PATTERNS = [
    (r'api_key\s*=\s*["\'][a-zA-Z0-9_\-]{20,}["\']',     "Hardcoded API Key"),
    (r'password\s*=\s*["\'][^"\']{6,}["\']',               "Hardcoded Password"),
    (r'secret\s*=\s*["\'][^"\']{8,}["\']',                 "Hardcoded Secret"),
    (r'SECRET_KEY\s*=\s*["\'][^"\']{8,}["\']',             "Hardcoded Secret Key"),
    (r'sk_live_[a-zA-Z0-9]+',                               "Stripe Live Key"),
    (r'sk_test_[a-zA-Z0-9]+',                               "Stripe Test Key"),
    (r'AKIA[0-9A-Z]{16}',                                   "AWS Access Key"),
    (r'token\s*=\s*["\'][a-zA-Z0-9_\-\.]{20,}["\']',       "Hardcoded Token"),
    (r'eval\s*\(',                                          "Dangerous eval()"),
    (r'exec\s*\(',                                          "Dangerous exec()"),
    (r'subprocess\.call\s*\(',                              "Shell injection risk"),
    (r'shell\s*=\s*True',                                   "Shell=True risk"),
    (r'SELECT.+FROM.+WHERE.+["\'].*\+',                     "SQL injection risk"),
    # ── NEW: f-string SQL injection ─────────────────
    (r'f["\'].*(?:SELECT|INSERT|UPDATE|DELETE).*\{',        "SQL injection (f-string)"),
    (r'\.execute\(f["\']',                                  "SQL injection via execute(f-string)"),
    # ── NEW: Weak hashing ───────────────────────────
    (r'hashlib\.md5\(',                                     "Weak MD5 hashing (use bcrypt)"),
    (r'hashlib\.sha1\(',                                    "Weak SHA1 hashing"),
    # ── NEW: Hardcoded credentials ──────────────────
    (r'(?:postgresql|mysql|mongodb)://\w+:\w+@',            "Hardcoded database credentials"),
    (r'AWS_SECRET_ACCESS_KEY\s*=\s*["\']',                  "AWS Secret Key exposed"),
]


def scan_security(file_path: str, content: str) -> List[Dict]:
    """
    Scans for real security vulnerabilities using regex patterns.
    ZERO Groq calls. Finds actual issues not guesses.
    """
    findings = []
    lines    = content.splitlines()

    for pattern, issue_type in SECRET_PATTERNS:
        for i, line in enumerate(lines, 1):
            if re.search(pattern, line, re.IGNORECASE):
                findings.append({
                    "file":    file_path,
                    "line":    i,
                    "issue":   issue_type,
                    "code":    line.strip()[:80],
                    "severity": "HIGH" if "Key" in issue_type or "Password" in issue_type else "MEDIUM"
                })

    return findings


# ════════════════════════════════════════════════════════════════
#  TOOL 3 — DEPENDENCY MAPPER
#  Maps which files import which. ZERO Groq calls.
# ════════════════════════════════════════════════════════════════

def map_dependencies(files_data: List[Dict]) -> Dict:
    """
    Builds a dependency graph from import analysis.
    ZERO Groq calls. Uses AST import data already collected.
    """
    dependency_map = {}

    for file_data in files_data:
        file_path = file_data["path"]
        imports   = file_data.get("ast_data", {}).get("imports", [])

        dependency_map[file_path] = {
            "imports":    imports,
            "imported_by": [],
            "is_critical": False
        }

    # Find which files are imported by others
    for file_path, data in dependency_map.items():
        module_name = os.path.basename(file_path).replace(".py", "")
        for other_path, other_data in dependency_map.items():
            if other_path != file_path:
                if any(module_name in imp for imp in other_data["imports"]):
                    dependency_map[file_path]["imported_by"].append(other_path)

    # Mark critical files — imported by 2 or more files
    for file_path, data in dependency_map.items():
        if len(data["imported_by"]) >= 2:
            dependency_map[file_path]["is_critical"] = True

    return dependency_map


def calculate_blast_radius(changed_files: List[str], dependency_map: Dict) -> Dict:
    """
    ARCHITECTURAL BLAST RADIUS
    For a list of changed files, calculates the FULL ripple effect:
      Layer 0 = the changed file itself
      Layer 1 = files that directly import the changed file
      Layer 2 = files that import Layer 1 files
      ... and so on until no more affected files

    Returns a dict with:
      - layers: {0: [changed], 1: [direct], 2: [indirect], ...}
      - total_affected: int
      - risk_level: "LOW" / "MEDIUM" / "HIGH" / "CRITICAL"
      - per_file: {file: {"layer": int, "affected_by": str}}

    ZERO AI calls. Pure graph traversal.
    """
    layers = {0: list(changed_files)}
    visited = set(changed_files)
    per_file = {f: {"layer": 0, "affected_by": "CHANGED"} for f in changed_files}
    current_layer = 0

    while True:
        current_layer += 1
        next_layer = []

        for fp in layers[current_layer - 1]:
            # Find every file that imports fp
            if fp in dependency_map:
                for dependent in dependency_map[fp].get("imported_by", []):
                    if dependent not in visited:
                        visited.add(dependent)
                        next_layer.append(dependent)
                        per_file[dependent] = {
                            "layer": current_layer,
                            "affected_by": fp.replace("\\", "/").split("/")[-1]
                        }

            # Also check by module name matching
            fp_module = fp.replace("\\", "/").split("/")[-1].replace(".py", "")
            for other_fp, other_info in dependency_map.items():
                if other_fp not in visited:
                    if any(fp_module in imp for imp in other_info.get("imports", [])):
                        visited.add(other_fp)
                        next_layer.append(other_fp)
                        per_file[other_fp] = {
                            "layer": current_layer,
                            "affected_by": fp.replace("\\", "/").split("/")[-1]
                        }

        if not next_layer:
            break
        layers[current_layer] = next_layer

    total = len(visited) - len(changed_files)  # Exclude the changed files themselves
    total_in_project = len(dependency_map)
    pct = (total / max(total_in_project, 1)) * 100

    if pct >= 50:
        risk = "CRITICAL"
    elif pct >= 30:
        risk = "HIGH"
    elif pct >= 15:
        risk = "MEDIUM"
    else:
        risk = "LOW"

    return {
        "layers": layers,
        "total_affected": total,
        "total_files": total_in_project,
        "percent_affected": round(pct, 1),
        "risk_level": risk,
        "per_file": per_file,
        "depth": current_layer - 1  # How many layers deep the impact goes
    }



# ════════════════════════════════════════════════════════════════
#  TOOL 4 — TEST COVERAGE CHECKER
#  Finds untested modules. ZERO Groq calls.
# ════════════════════════════════════════════════════════════════

def check_test_coverage(repo_path: str, files_data: List[Dict]) -> Dict:
    """
    Finds which modules have tests and which don't.
    ZERO Groq calls.
    """
    tested   = []
    untested = []

    for file_data in files_data:
        if "test" in file_data["path"].lower():
            continue

        module_name = os.path.basename(file_data["path"]).replace(".py", "")
        test_paths  = [
            os.path.join(repo_path, f"tests/test_{module_name}.py"),
            os.path.join(repo_path, f"test_{module_name}.py"),
            os.path.join(repo_path, f"tests/{module_name}_test.py"),
        ]

        if any(os.path.exists(p) for p in test_paths):
            tested.append(file_data["path"])
        else:
            untested.append(file_data["path"])

    return {
        "tested":          tested,
        "untested":        untested,
        "coverage_percent": round(len(tested) / max(len(tested) + len(untested), 1) * 100)
    }


# ════════════════════════════════════════════════════════════════
#  AGENT REASONING — combines all findings, makes decisions
#  This is the REAL intelligence. ZERO Groq calls.
# ════════════════════════════════════════════════════════════════

def agent_reason_and_prioritise(
    files_data:      List[Dict],
    security_issues: List[Dict],
    dependency_map:  Dict,
    test_coverage:   Dict,
    modules_list:    List[Dict]
) -> Dict:
    """
    The agent REASONS across all findings.
    Makes autonomous decisions about risk and priority.
    ZERO Groq calls — this is pure agent intelligence.
    """

    # Find most complex files
    complex_files = sorted(
        files_data,
        key=lambda x: x.get("ast_data", {}).get("complexity", 0),
        reverse=True
    )[:5]

    # Find critical files (imported by many)
    critical_files = [
        path for path, data in dependency_map.items()
        if data["is_critical"]
    ]

    # Count security severity
    high_severity   = [i for i in security_issues if i["severity"] == "HIGH"]
    medium_severity = [i for i in security_issues if i["severity"] == "MEDIUM"]

    # Agent autonomously decides overall risk level
    if len(high_severity) > 0:
        overall_risk = "HIGH"
    elif len(medium_severity) > 2:
        overall_risk = "MEDIUM"
    elif test_coverage["coverage_percent"] < 30:
        overall_risk = "MEDIUM"
    else:
        overall_risk = "LOW"

    # Agent decides what new developer should learn first
    learning_priority = []
    for f in critical_files[:3]:
        learning_priority.append(f"⚠️ CRITICAL: {f} — imported by multiple files, understand this first")
    for f in [x["path"] for x in complex_files[:2]]:
        learning_priority.append(f"🔴 COMPLEX: {f} — high complexity, read carefully")
    if test_coverage["untested"]:
        learning_priority.append(f"⚡ UNTESTED: {len(test_coverage['untested'])} files have no tests — be careful modifying these")

    return {
        "overall_risk":       overall_risk,
        "critical_files":     critical_files,
        "complex_files":      [f["path"] for f in complex_files],
        "high_security":      len(high_severity),
        "medium_security":    len(medium_severity),
        "security_details":   security_issues[:10],
        "coverage_percent":   test_coverage["coverage_percent"],
        "untested_files":     test_coverage["untested"][:5],
        "learning_priority":  learning_priority,
        "total_functions":    sum(len(f.get("ast_data", {}).get("functions", [])) for f in files_data),
        "total_classes":      sum(len(f.get("ast_data", {}).get("classes", [])) for f in files_data),
    }


# ════════════════════════════════════════════════════════════════
#  GROQ CALLED ONCE — writes the human readable report
#  All the thinking is already done. Groq just writes the summary.
# ════════════════════════════════════════════════════════════════

def generate_codebase_report(
    repo_name:    str,
    total_files:  int,
    modules_list: List[Dict],
    reasoning:    Dict
) -> str:
    """
    Calls Groq ONCE to write a human-readable report.
    All analysis already done by the agent above.
    Groq just explains findings in plain English.
    """
    module_list = "\n".join([
        f"- {m['name']}: {len(m.get('files', []))} files"
        for m in modules_list[:8]
    ])

    security_summary = f"{reasoning['high_security']} HIGH, {reasoning['medium_security']} MEDIUM severity issues"
    learning_text    = "\n".join(reasoning["learning_priority"][:5])

    response = llm.invoke([
        SystemMessage(content="""You are a senior developer writing a codebase health report.
You have been given REAL analysis data from code tools — AST parsing, security scanning, dependency mapping.
Write a clear, professional report in 200 words maximum.
Be specific. Use the data provided. Do not make things up."""),
        HumanMessage(content=f"""
Repository: {repo_name}
Total files: {total_files}
Total functions found: {reasoning['total_functions']}
Total classes found: {reasoning['total_classes']}
Overall risk: {reasoning['overall_risk']}
Security issues: {security_summary}
Test coverage: {reasoning['coverage_percent']}%
Critical files (imported by multiple modules): {', '.join(reasoning['critical_files'][:3]) or 'None found'}

Modules:
{module_list}

Priority areas for new developers:
{learning_text}

Write a professional codebase health report based on this REAL analysis data.
""")
    ])


# ════════════════════════════════════════════════════════════════
#  VISUAL REPORT GENERATOR — Mermaid diagrams + Risk Heatmap
# ════════════════════════════════════════════════════════════════

def generate_visual_report(
    modules_list:    List[Dict],
    dependency_map:  Dict,
    security_issues: List[Dict],
    reasoning:       Dict
) -> str:
    """
    Generates visual output from the scanner data:
    1. Module Map (Mermaid)
    2. Dependency Graph (Mermaid)
    3. Risk Heatmap (ASCII table)
    ZERO Groq calls — pure data formatting.
    """
    sections = []

    # ── 1. Module Map ─────────────────────────────────
    sections.append("## Module Map")
    mermaid_lines = ["```mermaid", "graph TD"]
    for mod in modules_list[:10]:
        name = mod["name"].replace("-", "_").replace(".", "_").replace("/", "_")
        file_count = len(mod.get("files", []))
        mermaid_lines.append(f'    {name}["{mod["name"]} ({file_count} files)"]')
    # Connect modules to a central "Project" node
    mermaid_lines.append('    Project(("Codebase"))')
    for mod in modules_list[:10]:
        name = mod["name"].replace("-", "_").replace(".", "_").replace("/", "_")
        mermaid_lines.append(f'    Project --> {name}')
    mermaid_lines.append("```")
    sections.append("\n".join(mermaid_lines))

    # ── 2. Dependency Graph ───────────────────────────
    sections.append("\n## Dependency Graph")
    dep_lines = ["```mermaid", "graph LR"]
    edges_added = set()
    for file_path, info in list(dependency_map.items())[:20]:
        short = file_path.replace("\\", "/").split("/")[-1].replace(".", "_")
        deps = info.get("depends_on", [])
        for dep in deps[:3]:
            dep_short = dep.replace("\\", "/").split("/")[-1].replace(".", "_")
            edge = f"{short}-->{dep_short}"
            if edge not in edges_added:
                dep_lines.append(f'    {short} --> {dep_short}')
                edges_added.add(edge)
        if info.get("is_critical"):
            dep_lines.append(f'    style {short} fill:#f96,stroke:#333,stroke-width:4px')
    dep_lines.append("```")
    if len(edges_added) > 0:
        sections.append("\n".join(dep_lines))
    else:
        sections.append("No cross-file dependencies detected.")

    # ── 3. Risk Heatmap ──────────────────────────────
    sections.append("\n## Risk Heatmap")
    heatmap = []
    heatmap.append(f"{'File':<45} {'Complexity':<12} {'Security':<10} {'Risk':<8}")
    heatmap.append("-" * 75)

    # Build per-file risk from security issues
    sec_by_file = {}
    for s in security_issues:
        f = s.get("file", "unknown")
        sec_by_file[f] = sec_by_file.get(f, 0) + 1

    critical = reasoning.get("critical_files", [])

    for f, info in list(dependency_map.items())[:15]:
        complexity = info.get("complexity", 1)
        sec_count = sec_by_file.get(f, 0)
        is_crit = f in critical

        if sec_count > 0 or is_crit:
            risk = "!! HIGH"
        elif complexity > 5:
            risk = "!  MED"
        else:
            risk = "   LOW"

        heatmap.append(f"{f:<45} {complexity:<12} {sec_count:<10} {risk:<8}")

    sections.append("```\n" + "\n".join(heatmap) + "\n```")

    # ── 4. Summary Stats ─────────────────────────────
    sections.append("\n## Quick Stats")
    sections.append(f"- **Overall Risk**: {reasoning.get('overall_risk', 'UNKNOWN')}")
    sections.append(f"- **Test Coverage**: {reasoning.get('coverage_percent', 0)}%")
    sections.append(f"- **Critical Files**: {len(critical)}")
    sections.append(f"- **Security Issues**: {reasoning.get('high_security', 0)} HIGH, {reasoning.get('medium_security', 0)} MEDIUM")

    return "\n".join(sections)


# ════════════════════════════════════════════════════════════════
#  MAIN SCANNER AGENT — LangGraph Node
# ════════════════════════════════════════════════════════════════

def scan_codebase_locally(repo_path: str) -> List[Dict]:
    """
    Scans a local repository and returns a list of AST-analyzed file data.
    ZERO Groq calls. Pure local structure analysis.
    """
    files_data = []
    
    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [d for d in dirs if not any(s in d for s in SKIP_FOLDERS)]

        for file in files:
            file_path = os.path.join(root, file)
            _, ext    = os.path.splitext(file)

            if ext not in SUPPORTED_EXTENSIONS:
                continue
            if any(s in file_path for s in SKIP_FOLDERS):
                continue

            try:
                with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()

                if len(content.strip()) < 10:
                    continue

                rel_path = os.path.relpath(file_path, repo_path)
                
                # Tool 1 — AST analysis (ZERO Groq)
                ast_data = ast_analyse_file(rel_path, content) if ext == ".py" else {
                    "functions": [], "classes": [], "imports": [],
                    "complexity": 1, "line_count": len(content.splitlines()),
                    "description": f"{ext} file with {len(content.splitlines())} lines"
                }

                files_data.append({
                    "path":     rel_path,
                    "ast_data": ast_data,
                    "content":  content
                })

            except Exception as e:
                logger.error(f"Error scanning {file_path}: {e}")
                
    return files_data

def scanner_agent(state: ARIAState) -> ARIAState:
    """
    LangGraph Node: Scanner Agent v2
    """
    logger.info(f"🔍 Scanner Agent v2 starting — REAL code analysis, minimal Groq")
    state["current_step"] = "scanning"
    state["messages"].append("Scanner Agent v2 started — AST analysis, security scanning, dependency mapping...")

    kb        = KnowledgeBase(persist_dir=KNOWLEDGE_BASE_DIR)
    repo_path = state["repo_path"]

    # Phase 1: Local Scan (AST + Content)
    files_data_raw = scan_codebase_locally(repo_path)
    
    modules_data     = {}
    all_security     = []
    total_files      = len(files_data_raw)
    key_files        = []
    files_data_processed = []

    logger.info(f"  📊 Analyzed {total_files} files in Phase 1 (AST)")

    # Phase 2: Security & Knowledge Base Storage
    for f_data in files_data_raw:
        rel_path = f_data["path"]
        content  = f_data["content"]
        ast_data = f_data["ast_data"]
        
        module_name = rel_path.replace("\\", "/").split("/")[0] if "/" in rel_path.replace("\\", "/") else "root"
        
        # Security scan (ZERO Groq)
        security_issues = scan_security(rel_path, content)
        all_security.extend(security_issues)
        if security_issues:
            logger.warning(f"  🔒 Security issues found in {rel_path}: {len(security_issues)}")

        # Store in ChromaDB
        kb.store_file(
            file_path   = rel_path,
            content     = content,
            description = ast_data["description"],
            module      = module_name
        )

        # Track modules
        if module_name not in modules_data:
            modules_data[module_name] = {"name": module_name, "files": [], "description": ""}
        modules_data[module_name]["files"].append(rel_path)

        # Track key files
        if any(k in rel_path.lower() for k in ["main", "app", "route", "service", "model", "agent"]):
            key_files.append({"path": rel_path, "description": ast_data["description"]})

        files_data_processed.append({
            "path":            rel_path,
            "module":          module_name,
            "ast_data":        ast_data,
            "security_issues": security_issues
        })

    # ── Tool 3 — Dependency mapping (ZERO Groq) ──────
    logger.info("  🔗 Phase 2: Dependency Mapping (ZERO Groq calls)")
    dependency_map = map_dependencies(files_data_processed)

    # ── Tool 4 — Test coverage (ZERO Groq) ───────────
    logger.info("  🧪 Phase 3: Test Coverage Check (ZERO Groq calls)")
    test_coverage = check_test_coverage(repo_path, files_data_processed)

    # ── Build modules list ────────────────────────────
    modules_list = []
    for module_name, module_data in modules_data.items():
        kb.store_module(
            module_name = module_name,
            description = f"Module with {len(module_data['files'])} files",
            files       = module_data["files"],
            purpose     = f"Contains: {', '.join(module_data['files'][:3])}"
        )
        modules_list.append({
            "name":  module_name,
            "files": module_data["files"],
            "description": f"{len(module_data['files'])} files"
        })

    # ── Agent reasoning (ZERO Groq) ───────────────────
    logger.info("  🧠 Phase 4: Agent Reasoning (ZERO Groq calls)")
    reasoning = agent_reason_and_prioritise(
        files_data      = files_data_processed,
        security_issues = all_security,
        dependency_map  = dependency_map,
        test_coverage   = test_coverage,
        modules_list    = modules_list
    )

    # Store security findings in knowledge base
    for issue in all_security:
        kb.store_file(
            file_path   = f"security:{issue['file']}:{issue['line']}",
            content     = issue["code"],
            description = f"{issue['issue']} at line {issue['line']}",
            module      = "security_findings"
        )

    # ── ONE Groq call — write the human report ────────
    logger.info("  ✍️  Phase 5: Generating report (1 Groq call)")
    codebase_summary = generate_codebase_report(
        repo_name    = state["repo_name"],
        total_files  = total_files,
        modules_list = modules_list,
        reasoning    = reasoning
    )

    # ── Phase 6: Generating Visual Report (Mermaid) ──
    logger.info("  📊 Phase 6: Generating Mermaid Visual Report")
    visual_report = generate_visual_report(
        modules_list    = modules_list,
        dependency_map  = dependency_map,
        security_issues = all_security,
        reasoning       = reasoning
    )

    # ── Phase 7: Real PNG Visuals (Delegated to Visualiser Agent) ──
    logger.info("  🎨 Phase 7: Data ready for Visualiser Agent")

    logger.info(f"✅ Scanner v2 complete:")
    logger.info(f"   Files: {total_files}")
    logger.info(f"   Security issues: {len(all_security)}")
    logger.info(f"   Critical files: {len(reasoning['critical_files'])}")
    logger.info(f"   Test coverage: {reasoning['coverage_percent']}%")
    logger.info(f"   Groq calls: 1 (just for the report)")

    # ── Update state ──────────────────────────────────
    state["scan_complete"]           = True
    state["knowledge_base_path"]     = KNOWLEDGE_BASE_DIR
    state["codebase_summary"]        = codebase_summary
    state["modules_found"]           = modules_list
    state["total_files"]             = total_files
    state["key_files"]               = key_files[:10]
    state["security_issues"]         = all_security
    state["dependency_map"]          = dependency_map
    state["risk_level"]              = reasoning["overall_risk"]
    state["reasoning"]               = reasoning
    state["codebase_visual_report"]  = visual_report
    state["current_step"]            = "scan_complete"
    state["messages"].append(
        f"Scanner v2 complete — {total_files} files, "
        f"{len(all_security)} security issues, "
        f"risk: {reasoning['overall_risk']}, "
        f"1 Groq call used"
    )

    return state
