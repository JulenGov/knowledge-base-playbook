# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Typed corpus graph construction and document-level projection."""

from .build import build_graph, project_to_documents
from .io import load_graph, save_graph

__all__ = ["build_graph", "load_graph", "project_to_documents", "save_graph"]
