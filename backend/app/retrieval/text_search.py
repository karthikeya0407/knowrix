"""How chunk text becomes searchable words for keyword (sparse) search (TD-079).

PostgreSQL turns text into a `tsvector`: a sorted list of normalised words ("lexemes") with
their positions. One SQL function, `knowrix_search_vector(text)`, decides how, and is used
both for the stored `chunks.search_vector` column and for search questions, so a chunk and
a question are always normalised the same way:

- the `english` configuration: words lower-cased and stemmed ("embeddings" → "embed"), very
  common words ("the", "is") left out;
- plus whole identifiers from the `simple` configuration: letters and digits joined by
  `_ . / : -` are also kept as one word without the joiners, so `TD-075` → `td075`,
  `KNOWRIX_SEARCH_DEFAULT_TOP_K` → `knowrixsearchdefaulttopk`, `ef_search` → `efsearch`
  (the english parser splits these into parts, which match too common words).

Experiment A part 1 (EXPERIMENT_LOG EXP-A-1) chose this against `english` and `simple` alone.
The SQL is written out in the migration as well (migrations never change); a test checks
that both are the same. Changing it needs a new migration, which recomputes every chunk.
"""

import re

SEARCH_VECTOR_FUNCTION = "knowrix_search_vector"
IDENTIFIERS_FUNCTION = "knowrix_identifiers"

CREATE_IDENTIFIERS_FUNCTION = """\
CREATE FUNCTION knowrix_identifiers(content text) RETURNS text
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
BEGIN ATOMIC
  SELECT coalesce(string_agg(lower(regexp_replace(m[1], '[^A-Za-z0-9]', '', 'g')), ' '), '')
  FROM regexp_matches(content, '([A-Za-z0-9]+(?:[_./:-][A-Za-z0-9]+)+)', 'g') AS m;
END"""

CREATE_SEARCH_VECTOR_FUNCTION = """\
CREATE FUNCTION knowrix_search_vector(content text) RETURNS tsvector
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
RETURN to_tsvector('english'::regconfig, content)
    || to_tsvector('simple'::regconfig, knowrix_identifiers(content))"""

# Exact phrases are written in double quotes: "dense retrieval".
_PHRASE = re.compile(r'"([^"]*)"')


def split_phrases(query: str) -> list[str]:
    """The phrases written in double quotes, in order, without empty ones."""
    return [phrase.strip() for phrase in _PHRASE.findall(query) if phrase.strip()]


def tsquery_term(lexeme: str) -> str:
    """One already-normalised word written as tsquery text. Quoting it means no character in
    it can act as a query operator (`&`, `|`, `!`, `:`, parentheses)."""
    return "'" + lexeme.replace("\\", "\\\\").replace("'", "''") + "'"


def any_word_query(lexemes: list[str]) -> str:
    """A tsquery matching chunks that contain at least one of the words (OR). Requiring every
    word (AND) found nothing for 39 of 45 natural questions in EXP-A-1."""
    return " | ".join(tsquery_term(lexeme) for lexeme in lexemes)
