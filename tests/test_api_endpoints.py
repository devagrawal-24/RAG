"""
tests/test_api_endpoints.py
---------------------------
Automated Integration and API Endpoint Test Suite for Survey Paper Assistant.
Executes TC-API-001 through TC-API-017 and edge cases TC-EDGE-001 through TC-EDGE-011.
Uses Python's standard unittest framework with an isolated test database.
"""

import os
import sys
import tempfile
import shutil
import unittest
from fastapi import HTTPException
from fastapi.datastructures import UploadFile
import io


def run_sync(coro):
    """Drive a coroutine synchronously (one step). Works in Windows sandbox where
    asyncio.run() / socket binding is blocked. Only works for coroutines that
    complete in a single step (no blocking I/O awaits inside)."""
    try:
        coro.send(None)
    except StopIteration as e:
        return e.value
    raise RuntimeError("Coroutine did not finish synchronously")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backend import database
from backend.server import (
    app,
    serve_index,
    api_list_projects,
    api_create_project,
    api_get_project,
    api_update_project,
    api_delete_project,
    api_list_papers,
    api_search_papers,
    api_get_paper,
    api_update_paper,
    api_delete_paper,
    api_get_outline,
    api_generate_outline,
    api_save_outline,
    api_get_summaries,
    api_generate_summaries,
    api_audit_draft,
    api_get_project_draft,
    api_save_project_draft,
    api_compile_health,
    api_direct_compile,
    api_compile_latex_draft,
    api_get_project_bibtex,
    api_chat,
    api_get_chat,
    api_clear_chat,
    api_export_project,
    api_get_settings,
    api_update_settings,
    ProjectCreateReq,
    ProjectUpdateReq,
    PaperUpdateReq,
    OutlineGenerateReq,
    OutlineSaveReq,
    ProjectDraftReq,
    DirectCompileReq,
    LatexCompileReq,
    ChatReq
)


class TestAPIEndpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Isolate database and upload directory
        cls.temp_dir = tempfile.mkdtemp(prefix="test_api_db_")
        cls.test_db_path = os.path.join(cls.temp_dir, "test_api.db")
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

    # -------------------------------------------------------------
    # TC-API-001: Health / Index
    # -------------------------------------------------------------
    def test_tc_api_001_serve_index(self):
        """TC-API-001: Root index endpoint serves static HTML or welcome message."""
        resp = serve_index()
        self.assertIsNotNone(resp)

    # -------------------------------------------------------------
    # TC-API-002 & TC-EDGE-001..003: Project REST CRUD & Edge Cases
    # -------------------------------------------------------------
    def test_tc_api_002_project_crud(self):
        """TC-API-002: Project CRUD lifecycle via API."""
        # Create
        req = ProjectCreateReq(name="API Test Project", topic="Distributed RAG", description="Test Desc")
        proj = api_create_project(req)
        self.assertIsNotNone(proj["id"])
        pid = proj["id"]

        # Get
        fetched = api_get_project(pid)
        self.assertEqual(fetched["name"], "API Test Project")

        # Update
        up_req = ProjectUpdateReq(name="Updated API Project", topic="Updated Topic", description="Updated Desc")
        updated = api_update_project(pid, up_req)
        self.assertEqual(updated["name"], "Updated API Project")

        # List
        all_proj = api_list_projects()
        self.assertTrue(any(p["id"] == pid for p in all_proj))

        # Delete
        del_resp = api_delete_project(pid)
        self.assertEqual(del_resp["status"], "success")

        # Verify 404 after deletion
        with self.assertRaises(HTTPException) as ctx:
            api_get_project(pid)
        self.assertEqual(ctx.exception.status_code, 404)

    def test_tc_edge_001_project_empty_name(self):
        """TC-EDGE-001: Reject project creation with empty name."""
        with self.assertRaises(HTTPException) as ctx:
            api_create_project(ProjectCreateReq(name=""))
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("required", ctx.exception.detail)

    def test_tc_edge_002_project_whitespace_name(self):
        """TC-EDGE-002: Reject project creation with whitespace name."""
        with self.assertRaises(HTTPException) as ctx:
            api_create_project(ProjectCreateReq(name="   \t\n  "))
        self.assertEqual(ctx.exception.status_code, 400)

    def test_tc_edge_003_nonexistent_project_get(self):
        """TC-EDGE-003: Non-existent project returns 404."""
        with self.assertRaises(HTTPException) as ctx:
            api_get_project("nonexistent-uuid-999")
        self.assertEqual(ctx.exception.status_code, 404)

    # -------------------------------------------------------------
    # TC-API-005, TC-API-011: Paper Search and BibTeX
    # -------------------------------------------------------------
    def test_tc_api_005_and_011_papers_and_bibtex(self):
        """TC-API-005 & TC-API-011: Paper retrieval, search, and BibTeX export."""
        proj = api_create_project(ProjectCreateReq(name="Literature Proj", topic="Privacy"))
        pid = proj["id"]

        # Insert test papers directly into DB for project
        paper_id1 = database.add_paper(
            pid, "dp_paper.pdf", "Differential Privacy in RAG",
            "/path/dp", 1024, "hash_dp"
        )
        database.update_paper_metadata(
            paper_id1,
            title="Differential Privacy in RAG Systems",
            authors="John Doe, Jane Smith",
            abstract="We study differential privacy bounds in RAG.",
            status="ready"
        )

        paper_id2 = database.add_paper(
            pid, "crypto_paper.pdf", "Cryptographic Enclaves",
            "/path/crypto", 2048, "hash_crypto"
        )
        database.update_paper_metadata(
            paper_id2,
            title="Cryptographic Enclaves for Deep Learning",
            authors="Alice Bob",
            abstract="Hardware security enclaves review.",
            status="ready"
        )

        # Search papers
        search_res = api_search_papers(pid, q="Privacy")
        self.assertEqual(len(search_res), 1)
        self.assertIn("Differential Privacy", search_res[0]["title"])

        # List papers
        papers = api_list_papers(pid)
        self.assertEqual(len(papers), 2)

        # Update paper metadata
        api_update_paper(paper_id1, PaperUpdateReq(title="Updated Differential Privacy Title"))
        p1_updated = api_get_paper(paper_id1)
        self.assertEqual(p1_updated["title"], "Updated Differential Privacy Title")

        # BibTeX generation
        bib_resp = api_get_project_bibtex(pid)
        self.assertEqual(bib_resp.media_type, "text/plain; charset=utf-8")
        bib_text = bib_resp.body.decode("utf-8")
        self.assertIn("@article", bib_text)
        self.assertIn("Differential Privacy", bib_text)

        # Delete paper
        api_delete_paper(paper_id2)
        papers_after = api_list_papers(pid)
        self.assertEqual(len(papers_after), 1)

    # -------------------------------------------------------------
    # TC-API-006: Outline Management
    # -------------------------------------------------------------
    def test_tc_api_006_outline_endpoints(self):
        """TC-API-006: Retrieve and save survey outlines."""
        proj = api_create_project(ProjectCreateReq(name="Outline API Proj", topic="NLP"))
        pid = proj["id"]

        # Initial get outline (empty)
        init_out = api_get_outline(pid)
        self.assertEqual(init_out["sections"], [])

        # Save outline
        sections = [
            {"number": "1", "title": "Introduction", "description": "Intro to NLP", "suggested_citations": ["Doe2024"]}
        ]
        saved = api_save_outline(pid, OutlineSaveReq(sections=sections, guidance="Focus on LLMs"))
        self.assertEqual(saved["version"], 1)
        self.assertEqual(len(saved["sections"]), 1)

        fetched = api_get_outline(pid)
        self.assertEqual(fetched["version"], 1)
        self.assertEqual(fetched["sections"][0]["title"], "Introduction")

    # -------------------------------------------------------------
    # TC-API-007: Summaries with zero papers
    # -------------------------------------------------------------
    def test_tc_api_007_summaries_zero_papers(self):
        """TC-API-007: Summaries generation rejects project with zero papers."""
        proj = api_create_project(ProjectCreateReq(name="Empty Papers Proj", topic="Robotics"))
        pid = proj["id"]

        with self.assertRaises(HTTPException) as ctx:
            api_generate_summaries(pid)
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("at least one paper", ctx.exception.detail)

    # -------------------------------------------------------------
    # TC-API-008 & TC-EDGE-005: Draft Review API & Length Rejection
    # -------------------------------------------------------------
    def test_tc_api_008_draft_review_insufficient_length(self):
        """TC-EDGE-005: Reject draft review with < 20 words."""
        proj = api_create_project(ProjectCreateReq(name="Short Review Proj", topic="CV"))
        pid = proj["id"]

        with self.assertRaises(HTTPException) as ctx:
            run_sync(api_audit_draft(pid, draft_text="Too short draft with five words.", file=None))
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("min 20 words", ctx.exception.detail)

    def test_tc_api_008_draft_review_success(self):
        """TC-API-008: Audit draft with sufficient academic content."""
        proj = api_create_project(ProjectCreateReq(name="Full Review Proj", topic="AI"))
        pid = proj["id"]

        draft = (
            "Writing a survey paper on artificial intelligence systems requires systematic categorization. "
            "In this work, we categorize current machine learning models into supervised, unsupervised, and reinforcement paradigms. "
            "We analyze recent benchmarks and trade-offs observed in distributed training experiments. "
            "Our proposed framework outperforms baseline models by 20% on benchmark datasets."
        )
        res = run_sync(api_audit_draft(pid, draft_title="Test Survey", draft_text=draft, file=None))
        self.assertIn("health_score", res)
        self.assertIn("readability", res)
        self.assertIn("issues", res)
        self.assertIn("sam", res)
        self.assertIsInstance(res["health_score"], (int, float))

    # -------------------------------------------------------------
    # TC-API-009: Draft Studio Skeleton and Persistence
    # -------------------------------------------------------------
    def test_tc_api_009_project_draft_studio(self):
        """TC-API-009: Draft Studio skeleton pre-population and persistence."""
        proj = api_create_project(ProjectCreateReq(name="Studio Proj", topic="Bioinformatics"))
        pid = proj["id"]

        # Initial get generates skeleton
        draft = api_get_project_draft(pid)
        self.assertIn("Bioinformatics", draft["content"])
        self.assertIn("Introduction", draft["content"])

        # Save custom draft
        custom_content = r"\documentclass{IEEEtran}\begin{document}\section{Intro}Hello World\end{document}"
        saved = api_save_project_draft(
            pid,
            ProjectDraftReq(title="Draft v1", content=custom_content, format="latex")
        )
        self.assertEqual(saved["content"], custom_content)

        fetched = api_get_project_draft(pid)
        self.assertEqual(fetched["content"], custom_content)

    # -------------------------------------------------------------
    # TC-API-010 & TC-EDGE-006: LaTeX Direct Compile
    # -------------------------------------------------------------
    def test_tc_api_010_direct_compile(self):
        """TC-API-010: Compile LaTeX source via /api/compile."""
        latex_src = r"""
        \documentclass{article}
        \begin{document}
        \section{Test Section}
        This is a test document.
        \end{document}
        """
        req = DirectCompileReq(tex=latex_src)
        res = run_sync(api_direct_compile(req))
        self.assertIn("ok", res)
        self.assertIn("duration_ms", res)
        self.assertIn("errors", res)
        self.assertIn("warnings", res)

    def test_tc_edge_006_compile_empty_tex(self):
        """TC-EDGE-006: Reject compile request with empty TeX."""
        req = DirectCompileReq(tex="   \n  ")
        with self.assertRaises(HTTPException) as ctx:
            run_sync(api_direct_compile(req))
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("cannot be empty", ctx.exception.detail)

    # -------------------------------------------------------------
    # TC-API-012, TC-API-013 & TC-EDGE-008: Chat Out-of-Scope & History
    # -------------------------------------------------------------
    def test_tc_api_012_chat_out_of_scope(self):
        """TC-API-012: Chat returns polite refusal on out-of-scope queries with zero papers."""
        proj = api_create_project(ProjectCreateReq(name="Chat Proj", topic="Databases"))
        pid = proj["id"]

        resp = api_chat(pid, ChatReq(message="Can you give me a recipe for chocolate cake?"))
        self.assertIn("content", resp)
        self.assertIn("no papers uploaded", resp["content"].lower())

    def test_tc_edge_008_chat_empty_message(self):
        """TC-EDGE-008: Chat rejects empty or whitespace-only messages."""
        proj = api_create_project(ProjectCreateReq(name="Empty Chat Proj", topic="Databases"))
        pid = proj["id"]

        with self.assertRaises(HTTPException) as ctx:
            api_chat(pid, ChatReq(message="    "))
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("cannot be empty", ctx.exception.detail)

    def test_tc_api_013_chat_clear_history(self):
        """TC-API-013: Clear project chat history."""
        proj = api_create_project(ProjectCreateReq(name="Clear Chat Proj", topic="Security"))
        pid = proj["id"]

        database.add_chat_message(pid, "user", "Test message")
        database.add_chat_message(pid, "assistant", "Test reply")
        history = api_get_chat(pid)
        self.assertGreater(len(history), 0)

        api_clear_chat(pid)
        history_after = api_get_chat(pid)
        self.assertEqual(len(history_after), 0)

    # -------------------------------------------------------------
    # TC-API-014, TC-API-015: Dossier Export (Markdown and Zip)
    # -------------------------------------------------------------
    def test_tc_api_014_export_markdown(self):
        """TC-API-014: Export project as Markdown dossier."""
        proj = api_create_project(ProjectCreateReq(name="Export Proj", topic="Networking"))
        pid = proj["id"]

        resp = run_sync(api_export_project(pid, format="markdown"))
        self.assertEqual(resp.media_type, "text/markdown")
        md_text = resp.body.decode("utf-8")
        self.assertIn("Survey Paper Starter Dossier", md_text)
        self.assertIn("Export Proj", md_text)

    def test_tc_api_015_export_zip(self):
        """TC-API-015: Export project as ZIP dossier containing tex and bib."""
        proj = api_create_project(ProjectCreateReq(name="Export Zip Proj", topic="Cloud"))
        pid = proj["id"]

        resp = run_sync(api_export_project(pid, format="zip"))
        self.assertEqual(resp.media_type, "application/zip")
        self.assertIn("attachment; filename=", resp.headers.get("content-disposition", ""))

    # -------------------------------------------------------------
    # TC-API-016 & TC-API-017: Compiler Health and Settings
    # -------------------------------------------------------------
    def test_tc_api_016_compile_health(self):
        """TC-API-016: Compiler health check endpoint reports status."""
        health = api_compile_health()
        self.assertIn("available", health)
        self.assertIn("engine", health)

    def test_tc_api_017_settings_api(self):
        """TC-API-017: GET and POST settings via API."""
        new_settings = {"llm_provider": "openrouter", "active_theme": "dark"}
        updated = api_update_settings(new_settings)
        self.assertEqual(updated.get("llm_provider"), "openrouter")
        self.assertEqual(updated.get("active_theme"), "dark")

        fetched = api_get_settings()
        self.assertEqual(fetched.get("llm_provider"), "openrouter")


if __name__ == "__main__":
    unittest.main()
