# Local DfE graph fallback

This repository contains a DfE graph query capability. Prefer the
`dfe-graph-query` project skill when it is enabled. The repository is
intentionally direct-runner-only; no server registration is required.

Use the repository's direct runner:

```text
scripts/ops/query_graph.sh search-docs "<query>" --k <n>
scripts/ops/query_graph.sh get-community "<community-id-or-filename>"
scripts/ops/query_graph.sh get-document "<filename-or-document-id>"
scripts/ops/query_graph.sh get-document "<filename>" --include-text
scripts/ops/query_graph.sh related-docs "<filename>" --k <n>
scripts/ops/query_graph.sh token-econ-report
```

Translate the user's natural-language request into one of these internal
commands. Present the Markdown output, not raw JSON or an opaque identifier.
Search and document-reference requests must not open the original PDF or Word
file. Return metadata, parsed-Markdown links, and the original-source link;
return parsed Markdown only when the user explicitly requests document detail.
