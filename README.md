# Public DfE GraphRAG Demonstrator

Nuthatch-shaped Python project scaffold for building a traversable GraphRAG knowledge base from
public Department for Education documents.

## What this includes

- `scripts/ops/fetch_public_dfe_docs.py`: discovers and downloads public GOV.UK DfE docs.
- `src/graph_kb_demo/ingest/extract.py`: parses downloaded files with Docling across digital/OCR/office routes.
- `src/graph_kb_demo/embed/client.py`: calls a Databricks embedding serving endpoint.
- `src/graph_kb_demo/graph/build.py`: builds a traversable graph from chunks + embeddings.
- `src/graph_kb_demo/query/engine.py`: contains the graph query engine used by the direct runner.
- `src/graph_kb_demo/render/obsidian.py`: exports an Obsidian-compatible vault.
- `graph_kb_demo` CLI commands:
  - `fetch-public-dfe`
  - `build-public-dfe-graph`

## License and attribution context

This repository is licensed under the MIT License; see [LICENSE](LICENSE).
It is derived in part from the structure and selected implementation patterns
of Nuthatch, a separate proprietary implementation. See [NOTICE](NOTICE.md).
The MIT License grants rights only to material in this repository and does not
grant rights to Nuthatch.

## Quick start

1. Create and activate a `uv` environment.

```bash
uv venv
source .venv/bin/activate
```

2. Install deps:

```bash
uv pip install -e .
```

3. Fetch ~100 public DfE docs:

```bash
python scripts/ops/fetch_public_dfe_docs.py --limit 100
```

4. Set Databricks env vars:

```bash
export DATABRICKS_HOST="https://<workspace-host>"
export DATABRICKS_TOKEN="<token>"
export DATABRICKS_EMBEDDING_ENDPOINT="databricks-gte-large-en"
```

5. Rebuild the local corpus and graph:

```bash
scripts/ops/launch-stage.sh parse
scripts/ops/launch-stage.sh embed
scripts/ops/launch-stage.sh graph
scripts/ops/launch-stage.sh cluster
```

Raw source documents and generated outputs are intentionally excluded from the
repository. A clean clone must run the fetch and rebuild stages above before
the graph query skill can search documents or report token economy. Embedding
and dense retrieval require the Databricks variables shown above; the query
runner uses an explicit BM25 fallback when dense retrieval is unavailable.

Outputs are written under `outputs/public_dfe/`.

## Demo evaluation note

The retrieval evaluation covers all 100 demo documents at `k=40` using dense,
BM25, and CPU-friendly cross-encoder reranking. The graph query surface uses
Chroma dense retrieval fused with BM25 when the Databricks embedding
configuration is available, and reports an explicit BM25 fallback otherwise.
The current report is a
directional engineering baseline, not a production-quality relevance
benchmark: queries are generated from document text and are not human-labelled.

Current results are recorded in
`outputs/public_dfe/eval/retrieval_eval_databricks.json`:

- dense hit@40: `0.87`
- reranked hit@40: `0.91`
- BM25 hit@40: `0.99`

Demo follow-up: create a small human-labelled set of realistic user queries
(approximately 20–30) and evaluate Recall@k, MRR, and nDCG before making claims
about retrieval quality. This follow-up does not block the graph-construction
work for the demonstrator.

See [Chunking and Vector-Store Design](docs/CHUNKING_AND_VECTOR_STORE.md) for
the chunking strategy and the trade-offs of the current integrated design.

See [Graph Construction Design](docs/GRAPH_CONSTRUCTION_DESIGN.md) for the
proposed document/chunk graph, document-level projection, and deferred
graph-tool/SBM decision.

## Possible Docling Graph complement

Docling Graph's validated Pydantic objects, stable IDs, entity deduplication,
and sidecar provenance may complement this implementation. This repository
currently uses a NetworkX typed chunk/document graph with weighted document
projection and Louvain communities. The graph methodology and output
semantics have not been established as equivalent, so no replacement is
assumed. I will compare them on the same corpus before integrating either
approach.

For the personal release boundary, credential hygiene, and the separation
between the reusable snapshot and a DfE-specific implementation overlay, see
[Personal snapshot and release boundary](docs/PERSONAL_SNAPSHOT_RELEASE.md).

For a portable XML transfer, use Repomix from the repository root. The checked-in
`.repomixignore` excludes credentials, local Databricks/Copilot configuration,
environments, raw public source files, and generated artefacts:

```bash
scripts/ops/pack_personal_snapshot.sh
```

Inspect the XML before transferring it. Repomix is not installed in this
workspace; run it on the personal machine or install it separately there.

Build the typed graph and document projection with:

```bash
scripts/ops/launch-stage.sh graph
```

Detect communities with the agreed non-copyleft Louvain backend:

```bash
scripts/ops/launch-stage.sh cluster
```

Render the document projection as a self-contained Nuthatch-style Thermall
HTML view:

```bash
scripts/ops/launch-stage.sh render-graph
```

The output is written to `outputs/public_dfe/graph/document_projection.html`.

Regenerate the static README snapshot with:

```bash
scripts/ops/launch-stage.sh render-snapshot
```

Export the clustered corpus as an Obsidian vault:

```bash
scripts/ops/launch-stage.sh render
```

The vault is written to `outputs/public_dfe/obsidian_vault/`.

## Current network view

![Community-coloured document network](assets/dfe_network_communities.svg)

The interactive version adds community filters, force-directed repel/attract
controls, pan/zoom, and draggable nodes:

`outputs/public_dfe/graph/document_projection.html`

The simplified top-to-bottom process diagram is available as [D2 source](docs/architecture/graph_kb_demo.d2),
[SVG](docs/architecture/graph_kb_demo.svg), [PNG](docs/architecture/graph_kb_demo.png),
and [self-contained HTML](docs/architecture/graph_kb_demo.html).

![Graph KB main process stages](docs/architecture/graph_kb_demo.svg)

Regenerate the architecture SVG and HTML with the Nuthatch-style orthogonal
layout:

```bash
scripts/ops/launch-stage.sh render-architecture
```

## Community validation and graph query

Generate the human-review worksheet with:

```bash
scripts/ops/launch-stage.sh review-communities
```

The repository uses a bare project skill and direct local runner for Copilot
and local queries. It calls the graph implementation in-process:

```bash
scripts/ops/query_graph.sh search-docs "apprenticeships funding rules" --k 5
scripts/ops/query_graph.sh related-docs "088-esfa-education-and-skills-agreements-2021-to-2022.pdf" --k 5
scripts/ops/query_graph.sh get-document "088-esfa-education-and-skills-agreements-2021-to-2022.pdf"
scripts/ops/query_graph.sh token-econ-report
```

The Copilot project skill is automatically discovered from
`.github/skills/dfe-graph-query/SKILL.md`; users do not need to install it or
learn command flags. Start Copilot from this repository and ask naturally, for
example, “Find the top five documents about apprenticeships funding rules.”
If an existing Copilot session was already open, reload skills with
`/skills reload`.

The preferred interface is natural language in Copilot; it should select the
`dfe-graph-query` skill and use the direct runner without exposing flags or
opaque IDs as the user interface. `.github/copilot-instructions.md` provides
the same guidance when project skills are unavailable. The `bin/` wrappers
also use the direct runner.

End-to-end Copilot example:

Start or restart Copilot from the repository so it loads the project
instructions:

```bash
cd /path/to/knowledge_base
copilot
```

Inside Copilot:

```text
/skills reload
```

Then ask naturally:

```text
Find the top five documents about apprenticeships funding rules.
```

```text
Show the top five documents related to the first result in the same community.
```

```text
Give me more detail on 088-esfa-education-and-skills-agreements-2021-to-2022.pdf. Return the parsed Markdown, then links to the Markdown and original source file. Do not summarise it.
```

```text
Show the token economy for this session.
```

Regenerate the architecture diagram with:

```bash
scripts/ops/launch-stage.sh render-architecture
```

Repository skill packs:

- `.github/skills/dfe-graph-query/SKILL.md`

Local command reference (the bare-skill implementation API):

| Command | Alias | What it does |
|---|---|---|
| `network_overview` | `overview` | Returns high-level graph stats (nodes, edges, docs, chunks, community quality). |
| `corpus_search <query words> [top <n> results]` | `search-docs` / `sd` | Returns top matching documents. `top <n> results` is parsed automatically. |
| `community_search <query words> [top <n> results]` | `search-communities` / `sc` | Returns top matching communities. `top <n> results` is parsed automatically. |
| `community_get <community_id>` | `get-community` / `gc` | Retrieves one community and its member docs. |
| `document_get <doc_id or filename>` | `get-document` / `gd` | Returns metadata/reference by default; returns parsed Markdown only when explicitly requested. |
| `related_docs <query words> [top <n> results] ...` | `related-docs` / `rd` | Returns related documents via top communities; `top <n> results` controls final list size. |
| `token_econ_report` | `token-econ-report` / `ter` | Shows per-operation token usage vs counterfactual estimates. |

These wrappers are diagnostic interfaces. The Copilot direct query skill returns
human-readable Markdown instead of raw JSON.

To enrich an existing vector store and materialize the chunk manifest without
re-embedding:

```bash
scripts/ops/launch-stage.sh enrich-chunks
```

To record that the next stage is ready without launching it:

```bash
scripts/ops/launch-stage.sh mark-trigger embed \
  --summary outputs/public_dfe/chunk_summary.json
```

## Parsing stage design

The parsing stage follows a nuthatch-style ingest shape adapted for policy documents:

- `src/graph_kb_demo/ingest/triage.py`: metadata-first triage for `.pdf/.doc/.docx/.odt/.rtf`
- `src/graph_kb_demo/ingest/extract.py`: route-aware Docling extraction (digital PDF vs OCR PDF vs office docs)
- `src/graph_kb_demo/ingest/manifest.py`: append-only JSONL ingest manifest
- `src/graph_kb_demo/ingest/metadata.py`: consistent metadata schema for downstream graph classification
- `src/graph_kb_demo/ingest/pipeline.py`: orchestrates triage -> parse -> manifest writes
- `scripts/ops/run_parse_pipeline.py`: reproducible entrypoint script
- `src/graph_kb_demo/ingest/watch.py`: reusable watch loop for new files
- `scripts/ops/watch_parse_pipeline.py`: watcher entrypoint

Watch mode:

```bash
python scripts/ops/watch_parse_pipeline.py --poll-seconds 3600
```
