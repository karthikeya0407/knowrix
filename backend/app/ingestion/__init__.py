"""Ingestion: turning an uploaded file into clean text blocks that remember where they came from.

Each file format has its own module (pdf, word, webpage, plain_text). Every parser returns the same
`ParsedDocument`, and `pipeline.extract_document` cleans it and adds metadata. Nothing in this
package touches the database or the network, so it can be tested with files built in memory.
"""
