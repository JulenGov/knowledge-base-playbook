# Graph Construction Design

Status: baseline implemented; Louvain clustering and Obsidian rendering implemented

## Design decision

The graph stage will use the current DfE corpus artifacts as its source of
truth and adopt the reusable graph/projection pattern from
[Nuthatch](https://github.com/evoclock/nuthatch), without copying its
paper-specific entity assumptions.

The graph will be a typed, weighted `NetworkX MultiDiGraph`. It will be
rebuildable from the parsed Markdown, triage manifest, chunk manifest, and
vector store; it will not require re-embedding.

## Available inputs

- 100 parsed public DfE documents;
- 6,484 deterministic chunks in Chroma;
- per-chunk offsets, section paths, counts, and chunker version;
- source route and provenance metadata from the triage manifest;
- dense embeddings in Chroma;
- BM25/token data recoverable from the chunk texts.

Reliable academic-style authors, citations, topics, and named entities are not
currently available across this policy-document corpus. They remain optional
future enrichment rather than prerequisites for graph construction.

## Graph schema

Initial node types:

- `document`: one node per parsed source document;
- `chunk`: one node per embedded chunk;
- optional `section` or metadata-facet nodes where the value is present and
  trustworthy.

Initial edge relations:

- `contains`: document to chunk;
- `next_chunk`: adjacent chunks within a document;
- `same_section`: chunks sharing a section path;
- `semantic_similar`: high-scoring embedding neighbours;
- `lexically_related`: BM25 or token-overlap neighbours;
- conservative metadata relations such as shared route or organisation.

Every edge will carry a relation type, confidence tier, score where relevant,
and provenance sufficient to explain how it was produced. IDs will be
deterministic so rebuilds are idempotent.

## Projection before clustering

The heterogeneous graph will be retained for traversal and audit, but
clustering will run on a weighted document-document projection, following
Nuthatch's approach. This keeps chunks available for retrieval without making
6,484 chunk nodes the community unit.

Document-pair weights will aggregate the strongest signals from their chunks:

- semantic similarity as the primary signal;
- lexical overlap as a supporting signal;
- section and adjacency structure as weaker local signals;
- trustworthy metadata relationships as explicit structural signals.

Weights will be normalized and recorded with their component contributions so
the first demo run can be inspected and tuned rather than treated as a hidden
formula.

## Outputs and orchestration

The proposed graph stage will add:

- `outputs/public_dfe/graph/graph.json` — versioned typed graph;
- `outputs/public_dfe/graph/graph_manifest.jsonl` — build/audit records;
- `outputs/public_dfe/graph/graph_summary.json` — counts and edge-type totals;
- `outputs/public_dfe/graph/document_projection.json` — weighted clustering
  graph;
- `outputs/public_dfe/cluster/communities.json` — partition and community
  metadata;
- optional community centroids and quality metrics.

Graph construction and clustering remain separate explicit stages. The
existing passive `graph.pending.json` marker is the hand-off between embedding
and graph construction; graph completion will produce the corresponding
cluster marker.

## Clustering implementation

The demonstrator uses NetworkX's weighted Louvain implementation. NetworkX is
already part of the graph construction stack and avoids adding the GPL Leiden
dependency for this demo. The run is deterministic via a fixed seed and the
backend is recorded in `outputs/public_dfe/cluster/communities.json`.

The clustering result must record the backend actually used and its runtime;
fallbacks must be visible rather than silently presented as equivalent.

## Deferred `graph-tool` / SBM work

Nuthatch's higher-rigor option is nested, degree-corrected Bayesian stochastic
block-model clustering through `graph-tool`. We are explicitly deferring it
from the first graph demo because:

- `graph-tool` is conda/system-package oriented rather than a normal pip
  dependency;
- it may require a separate conda environment or Databricks image setup;
- the correct weighted graph-tool conversion must be implemented and tested;
- the 100-document projection should first provide a baseline against which
  SBM runtime and partition quality can be judged.

Deferred work is therefore:

1. add an optional `graph-tool` backend behind the same clustering protocol;
2. preserve projection edge weights through the NetworkX-to-graph-tool
   conversion;
3. capture SBM hierarchy, MDL/entropy, and structural metrics;
4. compare SBM against Leiden on the same frozen projection;
5. use the higher-rigor backend only when its environment and compute cost are
   justified for the corpus.

This deferral does not prevent graph construction, the Louvain baseline, or the
demonstrator. It is a backend decision, not a reason to delay the graph stage.

## Baseline build completed

The first graph build completed on 2026-08-05 from the current corpus:

- 100 document nodes;
- 6,484 chunk nodes;
- 5 facet nodes;
- 50,795 typed graph edges;
- 1,013 document-projection edges;
- one connected document projection;
- 21,688 semantic chunk edges;
- 13,500 lexical chunk edges.

The first community run completed with the `networkx_louvain` backend:

- 6 communities across all 100 document nodes;
- modularity `0.553224`;
- community sizes from 4 to 31 documents.

The Obsidian-ready export is written to
`outputs/public_dfe/obsidian_vault/`, with document notes, community pages,
native graph colour groups, and the standalone Thermall HTML projection.

Coarse route metadata is retained in the heterogeneous graph but does not
create projection cliques by itself. Metadata can support an existing semantic
or lexical document relationship. The resulting projection density is about
20%, which is a more useful starting point for community detection than the
initial metadata-dominated projection.
