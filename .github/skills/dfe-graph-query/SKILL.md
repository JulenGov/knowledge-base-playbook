---
name: dfe-graph-query
description: Search and navigate the local DfE knowledge graph, documents, communities, and token economy. Use when the user asks what a DfE document says, searches for a topic, asks for related files, inspects communities, or asks for token economy.
---

# DfE Graph Query

This is a project skill and is automatically discovered from
`.github/skills/dfe-graph-query/SKILL.md` when Copilot starts in this
repository. Do not ask the user to install the skill or learn command flags.

Use the direct local runner for every graph request. This is a bare skill:
invoke the repository command directly. The runner calls the graph
implementation in-process and prints human-facing Markdown:

```text
scripts/ops/query_graph.sh search-docs "<query>" --k <n>
scripts/ops/query_graph.sh search-communities "<query>" --k <n>
scripts/ops/query_graph.sh get-community "<community-id-or-filename>"
scripts/ops/query_graph.sh get-document "<filename-or-document-id>"
scripts/ops/query_graph.sh get-document "<filename>" --include-text
scripts/ops/query_graph.sh related-docs "<filename>" --k <n>
scripts/ops/query_graph.sh token-econ-report
```

Do not expose flags, JSON, or shell syntax to the user; return the Markdown
printed by the runner.

## Query workflow

- For a topic, run `search-docs "<query>" --k <n>` and keep the filename,
  title, community, and score visible.
- For more detail on a returned document, run
  `get-document "<filename-or-document-id>" --include-text`; do not ask the
  user to copy an opaque ID.
- For a named document's community, run
  `get-community "<community-id-or-filename>"`.
- For related documents, run `related-docs "<filename>" --k <n>`.
- For a topic's communities, run `search-communities "<query>" --k <n>`,
  then `get-community` for the selected community.
- For token economy, run `token-econ-report` and present totals first.

## Response contract

The runner returns a human-facing Markdown rendering. Use it as the answer.
Never dump raw JSON or put it in a code block unless the user explicitly asks
for JSON.

- Search results: render a compact table with `File`, `Title`, `Community`,
  and `Score`. The filename is the primary identifier shown to the user.
- Document references: start with the source filename and title, then show the
  community and reference path. Do not fetch or quote document text unless
  explicitly requested.
- Document detail: return the parsed Markdown as-is, followed by links to the
  parsed Markdown file and original source document. Do not summarise,
  paraphrase, or ask the model to process the source unless the user separately
  requests a summary or analysis.
- Community results: show the community ID, size, and a short table of member
  filenames and titles.
- Token economy: show total calls, actual tokens, saved tokens, saved percent,
  then a compact per-operation table.
- Return one concise response block. Do not add a second line merely saying
  what the user should do next.

## Intent mapping

- “find documents about X” → `search-docs "X"`
- “list top communities for X” → `search-communities "X"`
- “what does FILE say?” → `get-document "FILE"`
- “show community Y” → `get-community "Y"`
- “find the top five documents related to FILE in the same community” →
  `related-docs "FILE" --k 5`
- “show the token economy” → `token-econ-report`

Preserve IDs exactly when they must be shown (`community-###`, `doc::<id>`),
but do not lead the response with an ID when a filename is available.
