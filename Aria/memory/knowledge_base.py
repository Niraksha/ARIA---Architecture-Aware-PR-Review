"""
memory/knowledge_base.py
------------------------
ChromaDB vector knowledge base.
Stores codebase knowledge so all agents can search it semantically.

When you ask "where is payment handled?" it finds the right files
even if the exact words don't match — because it understands meaning.
"""

import os
import json
import logging
from typing import List, Dict, Optional
import chromadb
from chromadb.utils import embedding_functions

logger = logging.getLogger(__name__)


class KnowledgeBase:
    """
    Vector knowledge base built on ChromaDB.
    Stores code files, module descriptions, and past PR history.
    All agents query this to get codebase context.
    """

    def __init__(self, persist_dir: str = "./aria_knowledge_base"):
        self.persist_dir = persist_dir
        os.makedirs(persist_dir, exist_ok=True)

        # Use sentence transformers for embeddings (free, no API needed)
        self.embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name="all-MiniLM-L6-v2"
        )

        # ChromaDB client — persists to disk
        self.client = chromadb.PersistentClient(path=persist_dir)

        # Three collections — one for each type of knowledge
        self.files_collection = self._get_or_create("codebase_files")
        self.modules_collection = self._get_or_create("codebase_modules")
        self.history_collection = self._get_or_create("pr_history")

        logger.info(f"✅ Knowledge base ready at: {persist_dir}")

    def _get_or_create(self, name: str):
        try:
            return self.client.get_collection(
                name=name,
                embedding_function=self.embedding_fn
            )
        except Exception:
            return self.client.create_collection(
                name=name,
                embedding_function=self.embedding_fn
            )

    # ── Store a file's knowledge ──────────────────────
    def store_file(self, file_path: str, content: str, description: str, module: str):
        """Store a single file's content and AI-generated description."""
        try:
            doc_id = file_path.replace("/", "_").replace("\\", "_").replace(".", "_")

            self.files_collection.upsert(
                ids       = [doc_id],
                documents = [f"{description}\n\n{content[:2000]}"],
                metadatas = [{
                    "file_path":   file_path,
                    "module":      module,
                    "description": description,
                    "content_preview": content[:500]
                }]
            )
        except Exception as e:
            logger.error(f"Error storing file {file_path}: {e}")

    # ── Store a module summary ────────────────────────
    def store_module(self, module_name: str, description: str, files: List[str], purpose: str):
        """Store a module's high-level description."""
        try:
            self.modules_collection.upsert(
                ids       = [module_name],
                documents = [f"{module_name}: {description}\nPurpose: {purpose}\nFiles: {', '.join(files)}"],
                metadatas = [{
                    "module_name": module_name,
                    "description": description,
                    "purpose":     purpose,
                    "files":       json.dumps(files)
                }]
            )
        except Exception as e:
            logger.error(f"Error storing module {module_name}: {e}")

    # ── Store PR history ──────────────────────────────
    def store_pr_review(self, pr_number: int, title: str, review: str, risk: str):
        """Store a past PR review for future reference."""
        try:
            self.history_collection.upsert(
                ids       = [f"pr_{pr_number}"],
                documents = [f"PR #{pr_number}: {title}\nRisk: {risk}\nReview: {review}"],
                metadatas = [{
                    "pr_number": pr_number,
                    "title":     title,
                    "risk":      risk
                }]
            )
        except Exception as e:
            logger.error(f"Error storing PR #{pr_number}: {e}")

    # ── Search for anything ───────────────────────────
    def search(self, query: str, collection: str = "codebase_files", n_results: int = 5) -> List[Dict]:
        """
        Search the knowledge base semantically.
        Returns the most relevant results for the query.
        """
        try:
            col = {
                "codebase_files":   self.files_collection,
                "codebase_modules": self.modules_collection,
                "pr_history":       self.history_collection,
            }.get(collection, self.files_collection)

            results = col.query(
                query_texts = [query],
                n_results   = min(n_results, col.count() or 1)
            )

            output = []
            if results and results["documents"]:
                for i, doc in enumerate(results["documents"][0]):
                    output.append({
                        "content":  doc,
                        "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                        "distance": results["distances"][0][i] if results.get("distances") else 0
                    })
            return output

        except Exception as e:
            logger.error(f"Search error: {e}")
            return []

    def get_stats(self) -> Dict:
        return {
            "files":   self.files_collection.count(),
            "modules": self.modules_collection.count(),
            "history": self.history_collection.count(),
        }
