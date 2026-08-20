# Chunking and Vector-Store Design

## Current chunker

The demo uses a hybrid, structure-aware character chunker in
`src/graph_kb_demo/embed/chunk.py`.

It is “hybrid” because it combines semantic document structure with bounded
chunk size:

1. It looks for Markdown heading, paragraph, and sentence boundaries.
2. It aims for chunks of up to 3,000 characters.
3. Near a size boundary, it prefers the latest suitable structural break.
4. If no suitable break exists, it falls back to a hard character split.
5. It carries 400 characters of overlap between adjacent chunks.
6. It checks that the resulting intervals cover the complete source document
   before embeddings are written.

Each chunk has deterministic identity and positional information:

- `doc_id::chunk_<ordinal>` as the chunk ID;
- chunk ordinal and total chunk count;
- start and end character offsets;
- Markdown `section_path` and section depth;
- chunker version, character count, and approximate token count;
- source filename/path and parse-route metadata;
- the chunk text and its embedding in Chroma.

For the completed corpus, `scripts/ops/enrich_chunk_metadata.py` updates these
fields in the existing Chroma records and writes
`outputs/public_dfe/chunk_manifest.jsonl` plus a summary. Future embedding runs
write the same metadata as vectors are added.

## Benefits of this approach

Compared with naïve fixed windows, the current chunker is less likely to split
in the middle of a paragraph or sentence. That generally produces more
coherent retrieval units while retaining enough neighbouring context through
overlap.

The coverage gate is particularly important for a knowledge-base demo: it
prevents silent loss of source text during chunking. Deterministic IDs and
Chroma upserts also make reruns idempotent rather than creating duplicate
vectors.

## Integrated chunking versus a standalone chunk stage

For this demo, chunking runs inside the resumable embedding orchestrator, with
an enrichment utility that can materialize the manifest after the fact. This
has several practical benefits:

- fewer pipeline stages and less orchestration code;
- chunk text, metadata, and embeddings are written together;
- the vector-store count and embedding manifest can be reconciled directly;
- it is sufficient for a 100-document demonstrator.

The trade-off is that chunking is still not an independently resumable stage:
the enrichment utility reconstructs chunks from the parsed Markdown when a
manifest is needed. A future standalone chunk stage would make output even
more convenient to inspect, version, reuse for graph construction, or compare
across chunking-parameter experiments.

A future standalone chunk stage would provide:

- independently inspectable and auditable chunks;
- reusable chunk artifacts for graph construction and re-embedding;
- easier comparison of chunk sizes, overlap, and boundary rules;
- a natural place to add section paths, page references, tables, and richer
  structural metadata.

For the current demo, the integrated approach plus the manifest is intentional
and adequate. A standalone chunk stage becomes worthwhile when the corpus or
graph pipeline needs independent chunk-versioning, repeated experiments, or
production-grade lineage.
