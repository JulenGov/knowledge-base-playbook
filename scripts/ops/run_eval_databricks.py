#!/usr/bin/env python3
# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Run the local retrieval evaluation from a Databricks Python task."""

from __future__ import annotations

import os
import runpy
import sys
from pathlib import Path

from pyspark.dbutils import DBUtils
from pyspark.sql import SparkSession


PROJECT_ROOT = Path(os.environ.get("DATABRICKS_PROJECT_ROOT", Path.cwd())).resolve()


def main() -> None:
    spark = SparkSession.builder.getOrCreate()
    dbutils = DBUtils(spark)
    if not os.environ.get("DATABRICKS_HOST"):
        raise RuntimeError("DATABRICKS_HOST must be provided by the Databricks task environment")
    os.environ["DATABRICKS_EMBEDDING_ENDPOINT"] = "databricks-gte-large-en"
    os.environ["DATABRICKS_TOKEN"] = dbutils.secrets.get(
        scope=os.environ.get("DATABRICKS_SECRET_SCOPE", "graph-kb-demo"),
        key=os.environ.get("DATABRICKS_SECRET_KEY", "embedding-token"),
    )
    sys.path.insert(0, str(PROJECT_ROOT / "src"))
    os.chdir(PROJECT_ROOT)
    try:
        runpy.run_path(
            str(PROJECT_ROOT / "scripts" / "ops" / "eval_retrieval.py"),
            run_name="__main__",
        )
    except SystemExit as exc:
        if exc.code not in (None, 0):
            raise


if __name__ == "__main__":
    main()
