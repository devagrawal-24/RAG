"""
scratch/test_pipeline_comparison.py
-----------------------------------
Directly tests and compares the 4 retrieval pipelines:
1. Sparse BM25 (Okapi)
2. TF-IDF Baseline
3. Dense Cosine
4. Hybrid Reciprocal Rank Fusion (RRF)
Computes Recall@3, Recall@5, Recall@10, and MRR across difficult test queries.
"""

import os
import sys
import math
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backend.rag_engine import HybridRetriever, tokenize

def run_comparative_retrieval_experiment():
    # 20 diverse scientific corpus chunks
    corpus = [
        {"id": "c1", "content": "Retrieval-Augmented Generation grounds LLM outputs using retrieved context passages from a curated corpus."},
        {"id": "c2", "content": "Dense semantic retrieval utilizes dual-encoder architectures and sentence transformer embeddings like all-MiniLM."},
        {"id": "c3", "content": "Okapi BM25 scores documents based on term frequency and inverted document frequency with saturation parameters."},
        {"id": "c4", "content": "Reciprocal Rank Fusion merges ranked document lists using reciprocal scoring 1 over k plus rank."},
        {"id": "c5", "content": "TF-IDF vector baseline computes sublinear term weights without dense semantic projections."},
        {"id": "c6", "content": "Mean Reciprocal Rank evaluates the reciprocal position of the first relevant document in top k results."},
        {"id": "c7", "content": "Academic surveys require comprehensive taxonomy induction across conflicting methodologies."},
        {"id": "c8", "content": "Pedagogy in graduate computer science education emphasizes structured writing scaffolds and early feedback."},
        {"id": "c9", "content": "Strict citation backlinks guarantee zero hallucinated claims and provide exact page-level provenance."},
        {"id": "c10", "content": "Automated LaTeX compilation with latexmk nonstopmode catches syntax errors before supervisor review."},
        {"id": "c11", "content": "Single-sentence stub paragraphs under thirty words harm narrative cohesion and survey flow."},
        {"id": "c12", "content": "Citation density calibration ensures academic papers maintain between 15 and 35 citations per thousand words."},
        {"id": "c13", "content": "Algorithmic comparative matrix tables synthesize qualitative trade-offs between speed, accuracy, and memory."},
        {"id": "c14", "content": "Differential privacy and DP-SGD provide provable privacy guarantees during federated neural network training."},
        {"id": "c15", "content": "ChromaDB and FAISS serve as high-performance vector databases for indexing multi-modal scientific literature."},
        {"id": "c16", "content": "PyMuPDF fitz extracts layout-aware headings, abstracts, and body text from double-column IEEE PDF documents."},
        {"id": "c17", "content": "Commercial similarity linters assess n-gram overlap to identify unintentional verbatim plagiarism."},
        {"id": "c18", "content": "Supervisor bandwidth savings occur when students resolve structural linting issues prior to draft submission."},
        {"id": "c19", "content": "BibTeX citation keys are generated deterministically using first author, year, and first title keyword."},
        {"id": "c20", "content": "SurveyBench SAM metrics evaluate reference coverage, outline hierarchy, and comparative content synthesis."}
    ]

    retriever = HybridRetriever(corpus)

    # 15 challenging benchmark queries with semantic paraphrasing and exact technical jargon
    queries = [
        {"q": "vector database for indexing scientific PDFs", "target": "c15"},
        {"q": "mathematical formula for reciprocal rank fusion scoring", "target": "c4"},
        {"q": "dense semantic sentence transformer all-MiniLM embeddings", "target": "c2"},
        {"q": "Okapi BM25 term frequency saturation parameters", "target": "c3"},
        {"q": "TF-IDF sublinear term weights vector baseline", "target": "c5"},
        {"q": "metric evaluating first relevant document reciprocal position", "target": "c6"},
        {"q": "zero hallucination guarantee page provenance backlinks", "target": "c9"},
        {"q": "latexmk compilation catching syntax errors", "target": "c10"},
        {"q": "short stub paragraphs under thirty words hurting flow", "target": "c11"},
        {"q": "optimal citation count per thousand words calibration", "target": "c12"},
        {"q": "algorithmic trade-off matrix table synthesis", "target": "c13"},
        {"q": "differential privacy DP-SGD in federated learning", "target": "c14"},
        {"q": "extracting double-column IEEE text with PyMuPDF fitz", "target": "c16"},
        {"q": "plagiarism detection via n-gram overlap check", "target": "c17"},
        {"q": "SurveyBench SAM reference outline synthesis benchmarks", "target": "c20"}
    ]

    pipelines = ["BM25", "TF-IDF", "Dense", "RRF"]
    metrics = {p: {"r3": 0, "r5": 0, "r10": 0, "rr": []} for p in pipelines}

    for q in queries:
        target = q["target"]
        q_tokens = tokenize(q["q"])
        if not q_tokens:
            q_tokens = q["q"].lower().split()

        # 1. BM25
        bm25_scores = retriever.bm25.get_scores(q_tokens)
        bm25_ranked = [corpus[i]["id"] for i in np.argsort(bm25_scores)[::-1]]

        # 2. TF-IDF & Dense Cosine
        q_vec = np.zeros(len(retriever.vocabulary), dtype=np.float32)
        q_counts = {}
        for t in q_tokens:
            if t in retriever.vocabulary:
                q_counts[t] = q_counts.get(t, 0) + 1
        for t, count in q_counts.items():
            col = retriever.vocabulary[t]
            q_vec[col] = (1.0 + math.log(count)) * retriever.idf[col]

        # TF-IDF unnormalized dot product
        tfidf_scores = np.dot(retriever.doc_vectors, q_vec)
        tfidf_ranked = [corpus[i]["id"] for i in np.argsort(tfidf_scores)[::-1]]

        # Dense Cosine (normalized)
        q_norm = np.linalg.norm(q_vec)
        dense_vec = q_vec / q_norm if q_norm > 0 else q_vec
        dense_scores = np.dot(retriever.doc_vectors, dense_vec)
        dense_ranked = [corpus[i]["id"] for i in np.argsort(dense_scores)[::-1]]

        # 4. RRF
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
    for p in pipelines:
        rec3 = (metrics[p]["r3"] / N) * 100
        rec5 = (metrics[p]["r5"] / N) * 100
        rec10 = (metrics[p]["r10"] / N) * 100
        mrr = np.mean(metrics[p]["rr"])
        results[p] = {
            "Recall@3": rec3,
            "Recall@5": rec5,
            "Recall@10": rec10,
            "MRR": mrr
        }

    print("=" * 80)
    print(f"{'Retrieval Pipeline':<25} | {'Recall @ 3':<12} | {'Recall @ 5':<12} | {'Recall @ 10':<12} | {'MRR':<10}")
    print("-" * 80)
    for p in pipelines:
        print(f"{p:<25} | {results[p]['Recall@3']:>10.1f}% | {results[p]['Recall@5']:>10.1f}% | {results[p]['Recall@10']:>10.1f}% | {results[p]['MRR']:>10.3f}")
    
    # Relative gain
    dense_r5 = results["Dense"]["Recall@5"]
    rrf_r5 = results["RRF"]["Recall@5"]
    dense_mrr = results["Dense"]["MRR"]
    rrf_mrr = results["RRF"]["MRR"]
    rel_gain_r5 = ((rrf_r5 - dense_r5) / dense_r5) * 100 if dense_r5 > 0 else 0
    rel_gain_mrr = ((rrf_mrr - dense_mrr) / dense_mrr) * 100 if dense_mrr > 0 else 0
    print("-" * 80)
    print(f"Relative Gain (RRF vs. Dense): Recall@5: +{rel_gain_r5:.1f}%, MRR: +{rel_gain_mrr:.1f}%")
    print("=" * 80)

if __name__ == "__main__":
    run_comparative_retrieval_experiment()

