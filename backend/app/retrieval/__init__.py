"""Retrieval: finding the chunks that answer a question.

Phase 8 adds dense (semantic) retrieval and the retrieval metrics used to measure it. Every
retriever returns the same `RetrievedChunk` shape, so sparse retrieval (Phase 9), hybrid
fusion (Phase 10) and reranking (Phase 11) can be compared and combined.
"""
