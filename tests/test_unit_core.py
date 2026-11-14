"""
tests/test_unit_core.py
-----------------------
Automated Unit and Database Test Suite for Survey Paper Assistant.
Executes TC-DB-001 through TC-DB-009 and TC-UNIT-001 through TC-UNIT-011.
Uses Python's standard unittest framework.
"""

import os
import sys
import tempfile
import shutil
import unittest
import sqlite3

# Ensure project root is in sys.path
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backend import database
from backend.pdf_parser import calculate_sha256, parse_pdf, chunk_paper
from backend.rag_engine import HybridRetriever
from backend.draft_reviewer import compute_readability_metrics, audit_draft, check_source_paper_overlap
from backend.bib_generator import generate_bibtex_for_project
from backend.latex_compiler import compile_latex_to_html
from backend.compile_service import check_latex_security, parse_latex_log, check_latex_available


class TestDatabaseAndCoreUnits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Create an isolated temporary database to preserve production data
        cls.temp_dir = tempfile.mkdtemp(prefix="test_survey_db_")
        cls.test_db_path = os.path.join(cls.temp_dir, "test_assistant.db")
        
        # Point database module to temporary database
        cls.orig_db_path = database.DB_PATH
        database.DB_PATH = cls.test_db_path
        database.init_db()

    @classmethod
    def tearDownClass(cls):
        # Restore original database path and cleanup temporary directory
        database.DB_PATH = cls.orig_db_path
        shutil.rmtree(cls.temp_dir, ignore_errors=True)

    # -------------------------------------------------------------
    # TC-DB-001 to TC-DB-009: Database Tests
    # -------------------------------------------------------------
    def test_tc_db_001_create_and_get_project(self):
        """TC-DB-001: Create and retrieve project record."""
        p = database.create_project("Autonomous Testing Project", "AI in QA", "Testing description")
        self.assertIsNotNone(p)
        self.assertEqual(p["name"], "Autonomous Testing Project")
        self.assertEqual(p["topic"], "AI in QA")
        
        fetched = database.get_project(p["id"])
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched["id"], p["id"])
        self.assertEqual(fetched["name"], "Autonomous Testing Project")

    def test_tc_db_002_update_project(self):
        """TC-DB-002: Update project metadata."""
        p = database.create_project("Initial Project", "Topic 1", "Desc 1")
        updated = database.update_project(p["id"], "Updated Project", "Updated Topic", "Updated Desc")
        self.assertIsNotNone(updated)
        self.assertEqual(updated["name"], "Updated Project")
        self.assertEqual(updated["topic"], "Updated Topic")
        self.assertEqual(updated["description"], "Updated Desc")

    def test_tc_db_003_delete_project_cascade(self):
        """TC-DB-003: Delete project and verify cascade removal."""
        p = database.create_project("Project To Delete", "Topic", "Desc")
        pid = p["id"]
        # Add paper and draft
        paper_id = database.add_paper(pid, "paper1.pdf", "Paper 1", "/fake/path", 1024, "hash123")
        database.save_project_draft(pid, "Draft Title", "Content", "latex")
        
        database.delete_project(pid)
        self.assertIsNone(database.get_project(pid))
        self.assertEqual(len(database.list_papers(pid)), 0)

    def test_tc_db_004_paper_duplicate_detection(self):
        """TC-DB-004: Insert paper and detect duplicate SHA256 hash."""
        p = database.create_project("Dedup Project", "Topic", "Desc")
        pid = p["id"]
        sample_hash = "abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789"
        
        paper_id = database.add_paper(pid, "file1.pdf", "Original File", "/fake/path1", 2048, sample_hash)
        self.assertIsNotNone(paper_id)
        
        dup = database.find_duplicate_paper(pid, sample_hash)
        self.assertIsNotNone(dup)
        self.assertEqual(dup["id"], paper_id)
        self.assertEqual(dup["original_name"], "Original File")
        
        # Distinct hash should return None
        no_dup = database.find_duplicate_paper(pid, "differenthash123")
        self.assertIsNone(no_dup)

    def test_tc_db_005_chunks_save_and_retrieve(self):
        """TC-DB-005: Chunk storage and retrieval."""
        p = database.create_project("Chunk Project", "Topic", "Desc")
        pid = p["id"]
        paper_id = database.add_paper(pid, "doc.pdf", "Doc", "/path", 100, "hash_chunk")
        
        chunks = [
            {
                "id": "c1",
                "paper_id": paper_id,
                "project_id": pid,
                "chunk_index": 0,
                "content": "First chunk text about methodology.",
                "page_num": 1,
                "section_title": "Methodology",
                "token_count": 5
            },
            {
                "id": "c2",
                "paper_id": paper_id,
                "project_id": pid,
                "chunk_index": 1,
                "content": "Second chunk text discussing findings.",
                "page_num": 2,
                "section_title": "Results",
                "token_count": 5
            }
        ]
        database.save_chunks(chunks)
        retrieved = database.get_project_chunks(pid)
        self.assertEqual(len(retrieved), 2)
        self.assertEqual(retrieved[0]["section_title"], "Methodology")
        self.assertEqual(retrieved[1]["section_title"], "Results")

    def test_tc_db_006_outline_persistence(self):
        """TC-DB-006: Outline persistence and version increment."""
        p = database.create_project("Outline Proj", "Topic", "Desc")
        pid = p["id"]
        sections_v1 = [{"number": "1", "title": "Introduction", "description": "Intro section"}]
        database.save_outline(pid, sections_v1, "Initial guidance")
        
        out1 = database.get_outline(pid)
        self.assertIsNotNone(out1)
        self.assertEqual(out1["version"], 1)
        self.assertEqual(len(out1["sections"]), 1)
        
        sections_v2 = [
            {"number": "1", "title": "Introduction", "description": "Intro section"},
            {"number": "2", "title": "Taxonomy", "description": "Taxonomy section"}
        ]
        database.save_outline(pid, sections_v2, "Updated guidance")
        out2 = database.get_outline(pid)
        self.assertEqual(out2["version"], 2)
        self.assertEqual(len(out2["sections"]), 2)

    def test_tc_db_007_draft_review_persistence(self):
        """TC-DB-007: Draft review persistence and SAM metrics retrieval."""
        p = database.create_project("Review Proj", "Topic", "Desc")
        pid = p["id"]
        saved = database.save_draft_review(
            project_id=pid,
            draft_title="Review 1",
            draft_text="Sample survey draft text for auditing.",
            readability={"flesch_reading_ease": 45.0, "gunning_fog": 12.0, "grade_level": "Undergrad"},
            issues=[{"severity": "warning", "title": "Citation density", "description": "Need more citations"}],
            overlap={"risk_level": "Clean", "overall_overlap_pct": 2.5},
            sam={"sam_score": 78, "structure_adherence": 85}
        )
        self.assertIsNotNone(saved["id"])
        
        fetched = database.get_draft_review(saved["id"])
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched["readability"]["flesch_reading_ease"], 45.0)
        self.assertEqual(fetched["overlap"]["risk_level"], "Clean")
        self.assertEqual(fetched["sam"]["sam_score"], 78)

    def test_tc_db_008_chat_message_isolation(self):
        """TC-DB-008: Chat message isolation across distinct projects."""
        p1 = database.create_project("Project 1", "Topic 1", "Desc 1")
        p2 = database.create_project("Project 2", "Topic 2", "Desc 2")
        
        database.add_chat_message(p1["id"], "user", "Message for Project 1")
        database.add_chat_message(p2["id"], "user", "Message for Project 2")
        
        history1 = database.get_chat_history(p1["id"])
        history2 = database.get_chat_history(p2["id"])
        
        self.assertEqual(len(history1), 1)
        self.assertEqual(history1[0]["content"], "Message for Project 1")
        
        self.assertEqual(len(history2), 1)
        self.assertEqual(history2[0]["content"], "Message for Project 2")

    def test_tc_db_009_settings_key_value(self):
        """TC-DB-009: Application settings key-value persistence."""
        database.set_setting("llm_provider", "openrouter")
        database.set_setting("openrouter_model", "google/gemini-2.0-flash-exp")
        
        settings = database.get_all_settings()
        self.assertEqual(settings.get("llm_provider"), "openrouter")
        self.assertEqual(settings.get("openrouter_model"), "google/gemini-2.0-flash-exp")

    # -------------------------------------------------------------
    # TC-UNIT-001 to TC-UNIT-011: Core Unit Tests
    # -------------------------------------------------------------
    def test_tc_unit_001_sha256_computation(self):
        """TC-UNIT-001: Compute SHA-256 for a known file."""
        sample_path = os.path.join(ROOT, "requirements.txt")
        sha = calculate_sha256(sample_path)
        self.assertEqual(len(sha), 64)
        self.assertTrue(all(c in "0123456789abcdef" for c in sha))

    def test_tc_unit_002_parse_pdf_mupdf(self):
        """TC-UNIT-002: Parse existing PDF using PyMuPDF."""
        pdf_path = os.path.join(ROOT, "abtract.pdf")
        if not os.path.exists(pdf_path):
            self.skipTest("abtract.pdf not found in project root")
        
        parsed = parse_pdf(pdf_path)
        self.assertIn("title", parsed)
        self.assertIn("authors", parsed)
        self.assertIn("abstract", parsed)
        self.assertIn("sections", parsed)
        self.assertGreater(parsed["page_count"], 0)
        self.assertGreater(parsed["word_count"], 50)

    def test_tc_unit_003_chunk_paper(self):
        """TC-UNIT-003: Chunk parsed paper object into overlapping segments."""
        mock_parsed = {
            "title": "Sample Paper",
            "authors": "Author A",
            "abstract": "This is a detailed abstract explaining the research questions.",
            "sections": [
                {
                    "title": "Introduction",
                    "page": 1,
                    "text": "Paragraph one introduction. " * 30
                },
                {
                    "title": "Methodology",
                    "page": 2,
                    "text": "Paragraph two methodology. " * 30
                }
            ],
            "pages": [
                {"page": 1, "text": "Paragraph one introduction. " * 50},
                {"page": 2, "text": "Paragraph two methodology. " * 50}
            ]
        }
        chunks = chunk_paper("paper_123", "proj_456", mock_parsed)
        self.assertGreaterEqual(len(chunks), 2)
        self.assertEqual(chunks[0]["paper_id"], "paper_123")
        self.assertEqual(chunks[0]["project_id"], "proj_456")
        self.assertTrue(any(c["section_title"] == "Introduction" for c in chunks))

    def test_tc_unit_004_hybrid_retriever_ranking(self):
        """TC-UNIT-004: HybridRetriever BM25 and dense ranking."""
        sample_chunks = [
            {"id": "1", "content": "Transformer models revolutionize natural language processing.", "page_num": 1, "section_title": "NLP"},
            {"id": "2", "content": "Convolutional networks are effective for computer vision and image classification.", "page_num": 2, "section_title": "Vision"},
            {"id": "3", "content": "Federated learning enables decentralized privacy-preserving machine learning.", "page_num": 3, "section_title": "Privacy"}
        ]
        retriever = HybridRetriever(sample_chunks)
        results = retriever.query("decentralized privacy federated", top_k=2)
        self.assertGreater(len(results), 0)
        self.assertEqual(results[0]["id"], "3")
        self.assertIn("rrf_score", results[0])

    def test_tc_unit_005_hybrid_retriever_empty_chunks(self):
        """TC-UNIT-005: HybridRetriever gracefully handles empty chunks list."""
        retriever = HybridRetriever([])
        results = retriever.query("any query", top_k=5)
        self.assertEqual(results, [])

    def test_tc_unit_006_calculate_readability(self):
        """TC-UNIT-006: Calculate readability metrics."""
        text = (
            "Academic writing requires clarity, precise terminology, and cohesive structural progression. "
            "In this comprehensive survey, we systematically review contemporary methodologies for retrieval-augmented generation. "
            "We categorize prevailing architectural paradigms into dense vector retrieval, lexical keyword matching, and hybrid reranking mechanisms. "
            "Furthermore, we analyze empirical benchmarks across diverse scientific domains."
        )
        readability = compute_readability_metrics(text)
        self.assertIn("flesch_reading_ease", readability)
        self.assertIn("gunning_fog", readability)
        self.assertIn("avg_sentence_length", readability)
        self.assertIsInstance(readability["flesch_reading_ease"], (int, float))
        self.assertIsInstance(readability["gunning_fog"], (int, float))

    def test_tc_unit_007_audit_draft_missing_sections(self):
        """TC-UNIT-007: Audit draft detects missing essential survey sections."""
        incomplete_draft = "This is a basic introduction with background details about neural networks."
        res = audit_draft(incomplete_draft, source_chunks=[])
        self.assertIn("issues", res)
        self.assertIn("health_score", res)
        # Should flag missing taxonomy and comparative analysis
        issue_titles = [iss["title"] for iss in res["issues"]]
        self.assertTrue(any("Taxonomy" in t or "Missing Core Section" in t or "Comparative" in t for t in issue_titles))

    def test_tc_unit_008_audit_draft_uncited_claims(self):
        """TC-UNIT-008: Flag uncited empirical claims in draft."""
        text_with_claim = "Our proposed architecture outperforms all baseline methods by 35% on standard benchmarks."
        res = audit_draft(text_with_claim, source_chunks=[])
        issue_titles = [iss["title"] for iss in res["issues"]]
        self.assertTrue(any("Claim" in t or "Citation" in t for t in issue_titles))

    def test_tc_unit_009_source_overlap_detection(self):
        """TC-UNIT-009: Detect verbatim source overlap."""
        verbatim_chunk = "The quick brown fox jumps over the lazy dog in the high academic research laboratory of forensic science."
        chunks = [{"content": verbatim_chunk, "paper_title": "Fox Study"}]
        draft = f"As noted in recent studies, {verbatim_chunk} This was verified experimentally."
        overlap, issues = check_source_paper_overlap(draft, chunks)
        self.assertIn("overall_overlap_pct", overlap)
        self.assertGreater(overlap["overall_overlap_pct"], 0)

    def test_tc_unit_010_bibtex_generation(self):
        """TC-UNIT-010: Generate BibTeX citations from papers list."""
        papers = [
            {
                "id": "p1",
                "title": "Attention Is All You Need",
                "authors": "Ashish Vaswani, Noam Shazeer, Niki Parmar",
                "original_name": "vaswani2017.pdf",
                "publication_year": 2017
            },
            {
                "id": "p2",
                "title": "BERT: Pre-training of Deep Bidirectional Transformers",
                "authors": "Jacob Devlin, Ming-Wei Chang",
                "original_name": "devlin2018.pdf",
                "publication_year": 2018
            }
        ]
        bib = generate_bibtex_for_project(papers)
        self.assertIn("@article", bib)
        self.assertIn("Vaswani", bib)
        self.assertIn("Devlin", bib)
        self.assertIn("Attention Is All You Need", bib)

    def test_tc_unit_011_compile_latex_to_html(self):
        """TC-UNIT-011: Compile LaTeX to HTML preview."""
        latex_code = r"""
        \documentclass{article}
        \title{Survey on Machine Learning}
        \author{Alice Smith}
        \begin{document}
        \maketitle
        \section{Introduction}
        Machine learning has transformed scientific research.
        \end{document}
        """
        res = compile_latex_to_html(latex_code)
        self.assertIn("html", res)
        self.assertIn("Survey on Machine Learning", res["html"])
        self.assertIn("Introduction", res["html"])

    def test_security_disallowed_patterns(self):
        """TC-SEC-005 Unit check: Shell escape patterns detected by compile_service."""
        malicious_tex = r"\immediate\write18{dir C:\}"
        err = check_latex_security(malicious_tex)
        self.assertIsNotNone(err)
        self.assertIn("Security violation", err)

        traversal_tex = r"\input{../../etc/passwd}"
        err_trav = check_latex_security(traversal_tex)
        self.assertIsNotNone(err_trav)
        self.assertIn("Security violation", err_trav)


if __name__ == "__main__":
    unittest.main()
