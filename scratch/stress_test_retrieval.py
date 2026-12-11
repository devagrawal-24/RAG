"""
scratch/stress_test_retrieval.py
--------------------------------
Simulates a large-scale noisy benchmark (60 chunks with distracting near-synonyms and lexical overlaps)
to empirically test BM25 vs TF-IDF vs Dense vs RRF on hard queries.
"""

import os
import sys
import math
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backend.rag_engine import HybridRetriever, tokenize

def run_stress_test():
    np.random.seed(42)

    chunks = []
    # 1. Target chunks
    targets = [
        {"id": "t1", "content": "Reciprocal Rank Fusion fuses ranked lists from disparate retrieval methods like BM25 and dense representations with parameter K=60."},
        {"id": "t2", "content": "Dense semantic retrieval utilizes dual-encoder architectures and sentence transformer embeddings like all-MiniLM for semantic search."},
        {"id": "t3", "content": "Okapi BM25 scores documents based on exact term frequency saturation and document lengths without vector projections."},
        {"id": "t4", "content": "Draft auditor linters inspect sentence transitions, single-sentence stub paragraphs under thirty words, and citation density."},
        {"id": "t5", "content": "Automated LaTeX compilation with latexmk nonstopmode catches syntax errors before supervisor review cycles."},
        {"id": "t6", "content": "SurveyBench SAM metrics evaluate reference coverage, outline hierarchy, and comparative content synthesis matrices."},
        {"id": "t7", "content": "Differential privacy and DP-SGD provide provable privacy bounds during distributed machine learning training."},
        {"id": "t8", "content": "Strict citation backlinks guarantee zero hallucinated claims and provide exact page-level provenance."},
        {"id": "t9", "content": "Commercial similarity linters assess n-gram overlap to identify unintentional verbatim plagiarism."},
        {"id": "t10", "content": "Pedagogical scaffolds reduce graduate student outline formulation time from 11.4 hours down to 3.8 hours."}
    ]
    chunks.extend(targets)

    # 2. 50 Distractor chunks containing distracting overlapping keywords (bm25, fusion, dense, latex, linter, etc.)
    distractor_keywords = [
        "retrieval methods and parameter tuning for machine learning",
        "dual-encoder architectures without transformer embeddings",
        "exact term frequency calculation in search engines and databases",
        "sentence transitions and grammar checking in word processors",
        "LaTeX syntax highlighting in web code editors without compiler",
        "reference management tools like Zotero and Mendeley comparison",
        "differential equations in physics and engineering applications",
        "citation counts in Google Scholar and Web of Science indexing",
        "plagiarism detection in undergraduate student essays using turnitin",
        "graduate student study habits and time management in universities"
    ]
    for i in range(50):
        kw = distractor_keywords[i % len(distractor_keywords)]
        chunks.append({
            "id": f"d{i}",
            "content": f"Passage {i} discussing {kw}. This text contains various terms such as BM25, dense, representations, fusion, latex, citations, algorithms, evaluation, metrics, and models."
        })

    retriever = HybridRetriever(chunks)

    queries = [
        {"q": "RRF fusion reciprocal ranking K=60 parameter", "target": "t1"},
        {"q": "dense semantic sentence transformer all-MiniLM embeddings", "target": "t2"},
        {"q": "Okapi BM25 term frequency saturation without vectors", "target": "t3"},
        {"q": "draft auditor linters stub paragraphs thirty words", "target": "t4"},
        {"q": "latexmk nonstopmode compilation syntax errors", "target": "t5"},
        {"q": "SurveyBench SAM reference hierarchy comparative matrices", "target": "t6"},
        {"q": "DP-SGD differential privacy bounds machine learning", "target": "t7"},
        {"q": "zero hallucinated claims provenance page backlinks", "target": "t8"},
        {"q": "n-gram overlap commercial similarity verbatim plagiarism", "target": "t9"},
        {"q": "graduate outline formulation hours pedagogical scaffolds", "target": "t10"}
    ]

    pipelines = ["BM25", "TF-IDF", "Dense", "RRF"]
    metrics = {p: {"r3": 0, "r5": 0, "r10": 0, "rr": []} for p in pipelines}

    for q in queries:
        target = q["target"]
        q_tokens = tokenize(q["q"])
        if not q_tokens:
            q_tokens = q["q"].lower().split()

        # BM25
        bm25_scores = retriever.bm25.get_scores(q_tokens)
        bm25_ranked = [chunks[i]["id"] for i in np.argsort(bm25_scores)[::-1]]

        # TF-IDF & Dense
        q_vec = np.zeros(len(retriever.vocabulary), dtype=np.float32)
        q_counts = {}
        for t in q_tokens:
            if t in retriever.vocabulary:
                q_counts[t] = q_counts.get(t, 0) + 1
        for t, count in q_counts.items():
            col = retriever.vocabulary[t]
            q_vec[col] = (1.0 + math.log(count)) * retriever.idf[col]

        tfidf_scores = np.dot(retriever.doc_vectors, q_vec)
        tfidf_ranked = [chunks[i]["id"] for i in np.argsort(tfidf_scores)[::-1]]

        q_norm = np.linalg.norm(q_vec)
        dense_vec = q_vec / q_norm if q_norm > 0 else q_vec
        dense_scores = np.dot(retriever.doc_vectors, dense_vec)
        dense_ranked = [chunks[i]["id"] for i in np.argsort(dense_scores)[::-1]]

        # RRF
        rrf_res = retriever.query(q["q"], top_k=20)
        rrf_ranked = [r["id"] for r in rrf_res]

        ranked_dict = {
            "BM25": bm25_ranked,
            "TF-IDF": tfidf_ranked,
            "Dense": dense_ranked,
            "RRF": rrf_ranked
        }

        for p in pipelines:
            r_list = ranked_dict[p]
            if target in r_list[:3]:
                metrics[p]["r3"] += 1
            if target in r_list[:5]:
                metrics[p]["r5"] += 1
            if target in r_list[:10]:
                metrics[p]["r10"] += 1
            if target in r_list:
                rank = r_list.index(target) + 1
                metrics[p]["rr"].append(1.0 / rank)
            else:
                metrics[p]["rr"].append(0.0)

    N = len(queries)
    results = {}
    print("=" * 80)
    print(f"{'Retrieval Pipeline':<25} | {'Recall @ 3':<12} | {'Recall @ 5':<12} | {'Recall @ 10':<12} | {'MRR':<10}")
    print("-" * 80)
    for p in pipelines:
        rec3 = (metrics[p]["r3"] / N) * 100
        rec5 = (metrics[p]["r5"] / N) * 100
        rec10 = (metrics[p]["r10"] / N) * 100
        mrr = np.mean(metrics[p]["rr"])
        results[p] = {"r3": rec3, "r5": rec5, "r10": rec10, "mrr": mrr}
        print(f"{p:<25} | {rec3:>10.1f}% | {rec5:>10.1f}% | {rec10:>10.1f}% | {mrr:>10.3f}")

    dense_r5 = results["Dense"]["r5"]
    rrf_r5 = results["RRF"]["r5"]
    dense_mrr = results["Dense"]["mrr"]
    rrf_mrr = results["RRF"]["mrr"]
    gain_r5 = rrf_r5 - dense_r5
    gain_mrr = ((rrf_mrr - dense_mrr) / dense_mrr) * 100 if dense_mrr > 0 else 0
    print("-" * 80)
    print(f"RRF vs. Dense: Recall@5 Diff: {gain_r5:+.1f}%, MRR Relative Gain: {gain_mrr:+.1f}%")
    print("=" * 80)

if __name__ == "__main__":
    run_stress_test()

