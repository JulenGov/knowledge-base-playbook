# Personal snapshot and release boundary

This repository is developed as a demonstrator. The personal canonical
snapshot should contain the reusable implementation and documentation, not
DfE-specific credentials, workspace metadata, raw documents, parsed corpus
outputs, or Databricks deployment state.

## Two-repository boundary

Keep the following separate:

1. **Personal canonical repository** — reusable code, direct local runner,
   documentation, schemas, synthetic examples, and the personal release
   licence/notice.
2. **DfE implementation overlay** — organisation-specific integration configuration,
   Databricks workspace settings, volumes, jobs, credentials, source manifests,
   and generated corpus artefacts.

The DfE overlay can be rebuilt from a frozen personal snapshot, but DfE data,
configuration, and deployment changes should not be committed back into the
personal canonical repository.

## Snapshot contents

Before creating the personal repository, exclude:

- `.env`, `.env.*`, `.databricks/`, `.venv/`, and `.DS_Store`;
- `inputs/public_dfe/raw/` and other downloaded source documents;
- `outputs/`, including parsed Markdown, embeddings, graph snapshots, and
  token logs;
- any workspace-specific absolute paths, tokens, endpoint names, or user
  identifiers.

The DfE source documents are public documents, not confidential material. They
are still excluded from the Repomix code transfer because they are large input
files and should remain separately attributable public-sector source material.
The manifest and retrieval code are sufficient to rebuild the corpus later.

The current `.gitignore` excludes these generated or local files. Verify the
staged file list before the first commit; an ignored file is safe only if it is
never staged.

`.repomixignore` applies the same boundary when creating an XML snapshot.
Repomix supports repository-level `.repomixignore` rules and XML output; the
snapshot should be inspected before it is sent anywhere.

The repository includes a one-command packer:

```bash
scripts/ops/pack_personal_snapshot.sh
```

It writes to the system temporary directory, uses an explicit source
allowlist, and fails if it detects tokens, workspace paths, or organisation
identifiers. Repomix is not bundled in the repository; the script uses an
existing installation or `npx` on the machine where you run it.

## Credentials

Do not commit or paste Databricks or GitHub credentials into the repository.
For a one-off personal push, use a short-lived personal GitHub token through
the `GH_TOKEN` environment variable, then unset it immediately. GitHub CLI
recognises `GH_TOKEN`/`GITHUB_TOKEN` without requiring a stored login. Do not
put a token in a remote URL or use `git config credential.helper store`.

If a token is ever committed, revoke or rotate it first; deleting the file in a
later commit does not remove it from Git history.

## Licence and provenance

This repository is released under the MIT License in `LICENSE`. `NOTICE.md`
identifies Nuthatch as a separate proprietary implementation from which parts
of the structure and selected implementation patterns are derived.

The MIT License applies only to material in this repository. It grants no
rights to Nuthatch, its source code, binaries, trademarks, or other
intellectual property. Nuthatch remains governed by its own terms.

## Freeze point

Create one clean personal commit and tag it as the baseline, for example:

```text
demo-frozen-2026-08-10
```

Future DfE/Copilot-compliant work should be made in the separate DfE overlay,
starting from that frozen snapshot and retaining its notices. The personal
repository remains the canonical implementation. The MIT License permits reuse
of this repository subject to its terms; it does not license Nuthatch.
