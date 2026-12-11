"""
scratch/test_user_paper.py
--------------------------
Runs the complete Survey Paper Assistant test suite on the uploaded paper:
"AI and machine learning for financial crime detection and prevention: A survey across stock markets, cryptocurrency networks and digital lending platforms"
by Kadam Prashant.
"""

import os
import sys
import json
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backend.draft_reviewer import audit_draft, compute_readability_metrics
from backend.rag_engine import HybridRetriever, tokenize

def evaluate_paper():
    paper_path = os.path.join(ROOT, "scratch", "financial_crime_survey.tex")
    with open(paper_path, "r", encoding="utf-8") as f:
        paper_text = f.read()

    # 1. Define synthetic reference corpus chunks (Papers [1]-[8] cited in the survey)
    source_chunks = [
        {"paper_id": "p1", "paper_title": "Decentralized finance platforms for promoting secure peer-to-peer lending", "page_num": 1, "content": "Smart contracts on Ethereum enforce collateralization ratios and automated liquidation via Chainlink price oracles."},
        {"paper_id": "p2", "paper_title": "FFDM-GNN: A financial fraud detection model using graph neural network", "page_num": 2, "content": "Graph convolutional networks applied to IEEE-CIS fraud detection data evaluate user nodes and transaction edges."},
        {"paper_id": "p3", "paper_title": "Random feature PRIM for interpretable illicit transaction detection in cryptocurrency networks", "page_num": 3, "content": "Random feature PRIM projects 166 Bitcoin transaction features to extract compact rule boxes with high illicit purity."},
        {"paper_id": "p4", "paper_title": "AI-based credit card fraud detection with model explainability", "page_num": 4, "content": "Random forest and tuned XGBoost outperform deep tabular models and unsupervised autoencoders with SHAP and LIME explainability."},
        {"paper_id": "p5", "paper_title": "Research on market manipulation identification in China stock market under registration-based reform", "page_num": 5, "content": "Registration-based reform shifts key market manipulation indicators from market capitalization to disclosure quality DisclQ."},
        {"paper_id": "p6", "paper_title": "Anti-money laundering in Bitcoin with graph convolutional networks", "page_num": 1, "content": "Graph convolutional networks utilize Elliptic dataset transactions to track illicit forensic flows."},
        {"paper_id": "p7", "paper_title": "Stop explaining black box machine learning models", "page_num": 1, "content": "High-stakes financial decisions demand intrinsically interpretable models over post-hoc black box approximations."},
        {"paper_id": "p8", "paper_title": "The relationship between precision-recall and ROC curves", "page_num": 1, "content": "Under heavy class imbalance precision-recall curves reflect true performance while ROC curves present overly optimistic assessments."}
    ]

    papers = [
        {"id": "p1", "title": "Decentralized finance platforms for peer-to-peer lending", "authors": "Abd Zaid et al."},
        {"id": "p2", "title": "FFDM-GNN: Financial fraud detection with GNN", "authors": "Kesharwani and Shukla"},
        {"id": "p3", "title": "Random feature PRIM for interpretable illicit transaction detection", "authors": "Nassih and Berrado"},
        {"id": "p4", "title": "AI-based credit card fraud detection with model explainability", "authors": "Cavdar and Bozanta"},
        {"id": "p5", "title": "Research on market manipulation identification in China", "authors": "Wang et al."},
        {"id": "p6", "title": "Anti-money laundering in Bitcoin", "authors": "Weber et al."},
        {"id": "p7", "title": "Stop explaining black box machine learning models", "authors": "Rudin"},
        {"id": "p8", "title": "The relationship between precision-recall and ROC curves", "authors": "Davis and Goadrich"}
    ]

    print("=" * 75)
    print("RUNNING DIAGNOSTIC AUDIT ON USER'S SURVEY PAPER")
    print("=" * 75)
    audit_res = audit_draft(paper_text, source_chunks, papers=papers)

    print(f"Overall Draft Health Score: {audit_res['health_score']} / 100")
    print(f"SurveyBench Tier:           {audit_res['sam']['tier']}")
    print(f"Composite SAM Score:        {audit_res['sam']['composite']} / 100")
    print()

    print("--- Detailed Sub-Scores ---")
    print(f"SAM-R (Reference & Citation Quality):  {audit_res['sam']['sam_r']['score']} / 100")
    print(f"  - Total Citations Count:             {audit_res['sam']['sam_r']['total_citations']}")
    print(f"  - Citation Density:                  {audit_res['sam']['sam_r']['citation_density']} citations / 1,000 words")
    print(f"  - Corpus Paper Coverage:             {audit_res['sam']['sam_r']['coverage_pct']}% ({audit_res['sam']['sam_r']['cited_paper_count']}/{audit_res['sam']['sam_r']['corpus_paper_count']} papers cited)")
    print(f"  - Uncited Empirical Claims:          {audit_res['sam']['sam_r']['uncited_claims']}")
    print()

    print(f"SAM-O (Outline & Taxonomic Structure): {audit_res['sam']['sam_o']['score']} / 100")
    print(f"  - Survey Pillars Found:              {audit_res['sam']['sam_o']['pillars_count']} / {audit_res['sam']['sam_o']['pillars_total']}")
    print(f"  - Identified Pillars:                {', '.join(audit_res['sam']['sam_o']['pillars_found'])}")
    print(f"  - Structural Hierarchy Depth:        {audit_res['sam']['sam_o']['hierarchy_depth']}")
    print()

    print(f"SAM-C (Content & Synthesis Quality):   {audit_res['sam']['sam_c']['score']} / 100")
    print(f"  - Cross-Paper Comparative Links:     {audit_res['sam']['sam_c']['comparative_links']}")
    print(f"  - Comparative Benchmark Table:       {audit_res['sam']['sam_c']['table_status']}")
    print()

    print("--- Readability & Linguistic Metrics ---")
    readability = audit_res['readability']
    print(f"  - Flesch Reading Ease (FRE):         {readability['flesch_reading_ease']} (Target: 30 - 65 for graduate writing)")
    print(f"  - Gunning Fog Index:                 {readability['gunning_fog']} (Target: 12 - 18)")
    print(f"  - Average Sentence Length:           {readability['avg_sentence_length']} words")
    print(f"  - Total Word Count:                  {readability['total_words']} words")
    print(f"  - Total Sentence Count:              {readability['total_sentences']}")
    print(f"  - Grade Level Classification:        {readability['grade_level']}")
    print()

    print("--- Diagnostic Issue Summary ---")
    print(f"  - Total Flagged Issues:              {len(audit_res['issues'])}")
    print(f"  - Critical Issues:                   {audit_res['critical_count']}")
    print(f"  - Warnings:                          {audit_res['warning_count']}")
    print(f"  - Suggestions:                       {audit_res['suggestion_count']}")
    print(f"  - Local Source Overlap:              {audit_res['overlap']['overall_overlap_pct']}% ({audit_res['overlap']['risk_level']} risk)")
    print()

    if audit_res['issues']:
        print("Flagged Items Sample:")
        for idx, iss in enumerate(audit_res['issues'][:5], 1):
            print(f"  [{idx}] ({iss['severity'].upper()}) {iss['title']} - {iss['location']}: {iss['description']}")
    print()

    # 2. Test Hybrid RAG Retrieval over the Paper
    print("=" * 75)
    print("RUNNING HYBRID RAG RETRIEVAL TEST OVER USER'S PAPER CHUNKS")
    print("=" * 75)
    
    # Chunk the paper by sections
    sections = re.split(r"\\section\{([^}]+)\}", paper_text)
    paper_chunks = []
    chunk_counter = 1
    for i in range(1, len(sections), 2):
        sec_title = sections[i]
        sec_body = sections[i+1]
        paragraphs = [p.strip() for p in sec_body.split("\n\n") if len(p.strip()) > 40]
        for p in paragraphs:
            paper_chunks.append({
                "id": f"chunk_{chunk_counter}",
                "paper_title": "AI & ML for Financial Crime Detection",
                "section_title": sec_title,
                "content": p
            })
            chunk_counter += 1

    retriever = HybridRetriever(paper_chunks)
    test_queries = [
        "registration-based reform China stock market DisclQ disclosure quality",
        "Random feature PRIM patient rule induction Bitcoin Elliptic dataset",
        "FFDM-GNN graph neural network IEEE-CIS fraud detection",
        "TabTransformer random forest credit card fraud Turkish bank dataset",
        "smart contract DeFi lending collateralization ratio Chainlink price oracles"
    ]

    for q in test_queries:
        res = retriever.query(q, top_k=2)
        if res:
            top_hit = res[0]
            print(f"Query: '{q[:50]}...'")
            print(f"  -> Top Hit: [{top_hit['section_title']}] (RRF: {top_hit['rrf_score']:.4f}, BM25: {top_hit['bm25_score']:.2f}, Dense: {top_hit['dense_score']:.2f})")
            print(f"     Excerpt: {top_hit['content'][:90]}...")
            print()

    return audit_res

if __name__ == "__main__":
    evaluate_paper()

