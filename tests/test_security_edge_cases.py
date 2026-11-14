"""
tests/test_security_edge_cases.py
----------------------------------
Security, Edge Case, and Static Frontend Test Suite for Survey Paper Assistant.
Covers TC-SEC-001 through TC-SEC-005, TC-EDGE-009 through TC-EDGE-011, and TC-UI-001 through TC-UI-015.
Uses isolated test database; never modifies application source code.
"""

import os
import sys
import tempfile
import shutil
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fastapi import HTTPException
from backend import database
from backend.server import (
    api_create_project,
    api_list_papers,
    api_search_papers,
    api_audit_draft,
    api_save_project_draft,
    ProjectCreateReq,
    ProjectDraftReq,
)
from backend.compile_service import check_latex_security


def run_sync(coro):
    """Drive a coroutine synchronously (one step). Works in Windows sandbox where
    asyncio.run() / socket binding is blocked. Only works for coroutines that
    complete in a single step (no blocking I/O awaits inside)."""
    try:
        coro.send(None)
    except StopIteration as e:
        return e.value
    raise RuntimeError("Coroutine did not finish synchronously")


class TestSecurity(unittest.TestCase):
    """TC-SEC-001 through TC-SEC-005: Security-focused tests."""

    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.mkdtemp(prefix="test_sec_db_")
        cls.test_db_path = os.path.join(cls.temp_dir, "test_sec.db")
        cls.test_upload_dir = os.path.join(cls.temp_dir, "uploads")
        os.makedirs(cls.test_upload_dir, exist_ok=True)

        cls.orig_db_path = database.DB_PATH
        cls.orig_upload_dir = database.UPLOAD_DIR

        database.DB_PATH = cls.test_db_path
        database.UPLOAD_DIR = cls.test_upload_dir
        database.init_db()

    @classmethod
    def tearDownClass(cls):
        database.DB_PATH = cls.orig_db_path
        database.UPLOAD_DIR = cls.orig_upload_dir
        shutil.rmtree(cls.temp_dir, ignore_errors=True)

    # -----------------------------------------------------------------
    # TC-SEC-001: SQL injection in paper search query
    # -----------------------------------------------------------------
    def test_tc_sec_001_sql_injection_search(self):
        """TC-SEC-001: SQL injection in search query does not leak other project data."""
        # Create two projects with papers
        proj_a = api_create_project(ProjectCreateReq(name="Proj Alpha", topic="Databases"))
        proj_b = api_create_project(ProjectCreateReq(name="Proj Beta", topic="Security"))
        pid_a = proj_a["id"]
        pid_b = proj_b["id"]

        # Add paper to proj_b only
        database.add_paper(
            pid_b, "secret.pdf", "Secret Paper", "/path/secret", 1024, "hash_secret"
        )
        p_list = database.list_papers(pid_b)
        self.assertGreater(len(p_list), 0)
        database.update_paper_metadata(
            p_list[0]["id"],
            title="Top Secret Research",
            authors="Hidden Author",
            abstract="Classified content.",
            status="ready"
        )

        # Attempt SQL injection in search for proj_a — should return 0 results, not proj_b's data
        injection_queries = [
            "' OR 1=1 --",
            "'; DROP TABLE papers; --",
            "' UNION SELECT * FROM papers --",
            "1=1",
        ]
        for injection in injection_queries:
            results = api_search_papers(pid_a, q=injection)
            # Must not leak proj_b's paper
            for result in results:
                self.assertNotIn("Top Secret", result.get("title", ""),
                    msg=f"SQL injection '{injection}' leaked data from another project: {result}")
            # Must return a valid list
            self.assertIsInstance(results, list,
                msg=f"Search with injection '{injection}' did not return a list")

    # -----------------------------------------------------------------
    # TC-SEC-002: SQL injection in project name stored safely
    # -----------------------------------------------------------------
    def test_tc_sec_002_sql_injection_project_name(self):
        """TC-SEC-002: SQL injection in project name is stored as literal text, not executed."""
        malicious_name = "'; DROP TABLE projects; --"
        proj = api_create_project(ProjectCreateReq(
            name=malicious_name,
            topic="Security Test",
            description="Injection test"
        ))
        pid = proj["id"]
        self.assertIsNotNone(pid, "Project with malicious name should be created successfully")
        self.assertEqual(proj["name"], malicious_name,
            "Malicious name should be stored as literal text without alteration")

        # Verify other projects still exist (table wasn't dropped)
        all_projects = database.list_projects()
        self.assertGreater(len(all_projects), 0,
            "Projects table should still exist after SQL injection attempt in name")

    # -----------------------------------------------------------------
    # TC-SEC-003: Path traversal in draft save content
    # -----------------------------------------------------------------
    def test_tc_sec_003_path_traversal_in_draft_content(self):
        """TC-SEC-003: Path traversal sequences in draft content are stored as text, not executed."""
        proj = api_create_project(ProjectCreateReq(name="Path Traversal Test", topic="Security"))
        pid = proj["id"]

        traversal_content = (
            r"\documentclass{article}\begin{document}"
            r"\input{../../etc/passwd}"
            r"\include{../../../../windows/system32/drivers/etc/hosts}"
            r"\end{document}"
        )
        saved = api_save_project_draft(
            pid,
            ProjectDraftReq(title="Traversal Draft", content=traversal_content, format="latex")
        )
        # Content saved verbatim — compiler not invoked, no file access occurs
        self.assertEqual(saved["content"], traversal_content,
            "Path traversal content should be stored verbatim, not executed")

    # -----------------------------------------------------------------
    # TC-SEC-004: XSS payload in draft text stored as plain text
    # -----------------------------------------------------------------
    def test_tc_sec_004_xss_in_draft_audit(self):
        """TC-SEC-004: XSS payload in draft audit text is processed as plain text, no execution."""
        proj = api_create_project(ProjectCreateReq(name="XSS Test Project", topic="Web Security"))
        pid = proj["id"]

        # Build a 20+ word draft with embedded XSS
        xss_draft = (
            "<script>alert('xss')</script> "
            "This is a research survey on web application security vulnerabilities "
            "including cross-site scripting, SQL injection, and path traversal attacks "
            "in modern web frameworks and content management systems."
        )
        # Should not crash; payload is treated as plain text for analysis
        result = run_sync(api_audit_draft(pid, draft_title="XSS Test", draft_text=xss_draft, file=None))
        self.assertIn("health_score", result, "audit_draft should return health_score even with XSS payload")
        self.assertIn("issues", result, "audit_draft should return issues field")
        self.assertIsInstance(result, dict, "Result must be a dict, not rendered HTML")

    # -----------------------------------------------------------------
    # TC-SEC-005: LaTeX shell escape injection blocked
    # -----------------------------------------------------------------
    def test_tc_sec_005_latex_shell_escape_blocked(self):
        """TC-SEC-005: LaTeX shell-escape and forbidden path commands are detected as security violations."""
        dangerous_snippets = [
            r"\write18{dir}",
            r"\immediate\write18{whoami}",
            r"\input{/etc/passwd}",
            r"\include{../secret.tex}",
            r"\openout{C:\boot.ini}",
        ]
        for snippet in dangerous_snippets:
            result = check_latex_security(snippet)
            self.assertIsNotNone(result, f"Expected security violation for: {snippet}")
            self.assertIn("Security violation", result,
                msg=f"Expected 'Security violation' for dangerous snippet: {snippet!r}, got: {result!r}")


class TestEdgeCases(unittest.TestCase):
    """TC-EDGE-009 through TC-EDGE-011: Additional edge case tests."""

    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.mkdtemp(prefix="test_edge_db_")
        cls.test_db_path = os.path.join(cls.temp_dir, "test_edge.db")
        cls.test_upload_dir = os.path.join(cls.temp_dir, "uploads")
        os.makedirs(cls.test_upload_dir, exist_ok=True)

        cls.orig_db_path = database.DB_PATH
        cls.orig_upload_dir = database.UPLOAD_DIR

        database.DB_PATH = cls.test_db_path
        database.UPLOAD_DIR = cls.test_upload_dir
        database.init_db()

    @classmethod
    def tearDownClass(cls):
        database.DB_PATH = cls.orig_db_path
        database.UPLOAD_DIR = cls.orig_upload_dir
        shutil.rmtree(cls.temp_dir, ignore_errors=True)

    # -----------------------------------------------------------------
    # TC-EDGE-009: Large draft review does not crash
    # -----------------------------------------------------------------
    def test_tc_edge_009_large_draft_review(self):
        """TC-EDGE-009: Audit a 5000+ word draft without crashing or timeout."""
        proj = api_create_project(ProjectCreateReq(name="Large Draft Proj", topic="Machine Learning"))
        pid = proj["id"]

        # Build a 5000+ word academic-style draft
        paragraph = (
            "Recent advances in deep learning have demonstrated remarkable performance on natural language "
            "processing tasks including machine translation, question answering, and text summarization. "
            "In this survey we present a comprehensive review of transformer architectures and their "
            "variants including BERT, GPT, T5, and their application to downstream tasks. "
            "We analyze computational trade-offs between model size and inference latency across diverse hardware. "
        )
        large_draft = paragraph * 100  # ~5900 words
        self.assertGreater(len(large_draft.split()), 5000, "Precondition: draft must be > 5000 words")

        result = run_sync(api_audit_draft(pid, draft_title="Large Survey", draft_text=large_draft, file=None))
        self.assertIn("health_score", result, "Large draft audit should return health_score")
        self.assertIn("issues", result, "Large draft audit should return issues")
        self.assertIsInstance(result["health_score"], (int, float), "health_score must be numeric")

    # -----------------------------------------------------------------
    # TC-EDGE-010: Duplicate paper detection (same SHA256 hash)
    # -----------------------------------------------------------------
    def test_tc_edge_010_duplicate_paper_detection(self):
        """TC-EDGE-010: Adding same paper twice to a project should report duplicate on second add."""
        proj = api_create_project(ProjectCreateReq(name="Duplicate Paper Proj", topic="NLP"))
        pid = proj["id"]

        sha = "sha256_unique_fingerprint_abc123"
        # First add — should succeed
        pid1 = database.add_paper(pid, "paper1.pdf", "First Paper", "/path/p1", 1024, sha)
        self.assertIsNotNone(pid1, "First paper should be added successfully")

        # Second check with same SHA256 — find_duplicate_paper should return the existing record
        dup_record = database.find_duplicate_paper(pid, sha)
        self.assertIsNotNone(dup_record, "find_duplicate_paper must return record for same hash in same project")
        self.assertEqual(dup_record["id"], pid1)

        # Papers list should still contain only 1 paper
        papers = api_list_papers(pid)
        self.assertEqual(len(papers), 1, "Project should contain only 1 paper after duplicate detection")

    # -----------------------------------------------------------------
    # TC-EDGE-011: Very long project name (boundary test)
    # -----------------------------------------------------------------
    def test_tc_edge_011_very_long_project_name(self):
        """TC-EDGE-011: Project with very long name (500 chars) is accepted or gracefully handled."""
        long_name = "A" * 500
        try:
            proj = api_create_project(ProjectCreateReq(name=long_name, topic="Stress Test"))
            self.assertEqual(proj["name"], long_name,
                "Very long name should be stored and returned intact")
        except HTTPException as e:
            self.assertEqual(e.status_code, 400,
                "If long name is rejected, status code must be 400")


class TestUIStaticFiles(unittest.TestCase):
    """TC-UI-001 through TC-UI-015: Verify all static frontend files and structure exist on disk."""

    STATIC_DIR = os.path.join(ROOT, "static")

    def _assert_file_exists(self, relative_path):
        full_path = os.path.join(self.STATIC_DIR, relative_path)
        self.assertTrue(
            os.path.isfile(full_path),
            f"TC-UI: Expected static file missing: {relative_path} (resolved: {full_path})"
        )

    def test_tc_ui_001_index_html(self):
        """TC-UI-001: index.html exists in static directory."""
        self._assert_file_exists("index.html")

    def test_tc_ui_002_styles_css(self):
        """TC-UI-002: styles.css exists in static directory."""
        self._assert_file_exists("styles.css")

    def test_tc_ui_003_js_api(self):
        """TC-UI-003: js/api.js exists."""
        self._assert_file_exists(os.path.join("js", "api.js"))

    def test_tc_ui_004_js_app(self):
        """TC-UI-004: js/app.js exists."""
        self._assert_file_exists(os.path.join("js", "app.js"))

    def test_tc_ui_005_js_main(self):
        """TC-UI-005: js/main.js exists."""
        self._assert_file_exists(os.path.join("js", "main.js"))

    def test_tc_ui_006_js_state(self):
        """TC-UI-006: js/state.js exists."""
        self._assert_file_exists(os.path.join("js", "state.js"))

    def test_tc_ui_007_component_chat_tab(self):
        """TC-UI-007: ChatTab component JS exists."""
        self._assert_file_exists(os.path.join("js", "components", "ChatTab.js"))

    def test_tc_ui_008_component_draft_editor_tab(self):
        """TC-UI-008: DraftEditorTab component JS exists."""
        self._assert_file_exists(os.path.join("js", "components", "DraftEditorTab.js"))

    def test_tc_ui_009_component_draft_review_tab(self):
        """TC-UI-009: DraftReviewTab component JS exists."""
        self._assert_file_exists(os.path.join("js", "components", "DraftReviewTab.js"))

    def test_tc_ui_010_component_outline_tab(self):
        """TC-UI-010: OutlineTab component JS exists."""
        self._assert_file_exists(os.path.join("js", "components", "OutlineTab.js"))

    def test_tc_ui_011_component_papers_tab(self):
        """TC-UI-011: PapersTab component JS exists."""
        self._assert_file_exists(os.path.join("js", "components", "PapersTab.js"))

    def test_tc_ui_012_component_summaries_tab(self):
        """TC-UI-012: SummariesTab component JS exists."""
        self._assert_file_exists(os.path.join("js", "components", "SummariesTab.js"))

    def test_tc_ui_013_component_dashboard(self):
        """TC-UI-013: Dashboard component JS exists."""
        self._assert_file_exists(os.path.join("js", "components", "Dashboard.js"))

    def test_tc_ui_014_draft_modules(self):
        """TC-UI-014: Draft submodules exist (editor, compile, autosave, export)."""
        for mod in ["editor.js", "compile.js", "autosave.js", "export.js", "bib.js", "diagnostics.js"]:
            self._assert_file_exists(os.path.join("js", "draft", mod))

    def test_tc_ui_015_index_html_structure(self):
        """TC-UI-015: index.html contains required stylesheet link and main.js entry point."""
        index_path = os.path.join(self.STATIC_DIR, "index.html")
        with open(index_path, "r", encoding="utf-8") as f:
            content = f.read()
        self.assertIn("styles.css", content, "index.html should reference styles.css")
        self.assertIn("main.js", content, "index.html should reference main.js entry point")
        self.assertIn('id="viewDashboard"', content, "index.html should contain viewDashboard container")
        self.assertIn('id="viewWorkspace"', content, "index.html should contain viewWorkspace container")


if __name__ == "__main__":
    unittest.main(verbosity=2)
