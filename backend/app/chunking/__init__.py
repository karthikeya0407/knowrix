"""Chunking: splitting a document version's text into pieces small enough to search and cite.

`engine.chunk_blocks` takes the text blocks from ingestion and returns chunks. Each chunk is an
exact slice of the version's whole text and remembers its pages and section. Four strategies
can be chosen (`config.ChunkingStrategy`); `metrics.measure` compares their results. Nothing in
this package touches the database or the network.
"""
