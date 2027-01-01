"""Metadata services for 3D Content Catalogue.

DAZ CMS values are stored as supplied; user-maintained tags are stored separately.
"""
from .cms_reader import read_product_metadata
from metadata_store import MetadataStore

__all__ = ["MetadataStore", "read_product_metadata"]
