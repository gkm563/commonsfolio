"""Core package for CommonsFolio Wikimedia Commons portfolio explorer."""

from .analytics import compute_upload_streak, summarize_portfolio
from .commons_explorer import (
    CommonsFolioClient,
    CommonsUserExplorer,
    normalize_username,
)
from .curation import (
    CurationSafetyError,
    apply_categories_to_wikitext,
    apply_category_batch_to_commons,
    check_categories_exist,
    normalize_categories,
    preview_bulk_category_edits,
    search_commons_categories,
    suggest_categories_for_text,
)

__all__ = [
    "CommonsFolioClient",
    "CommonsUserExplorer",
    "CurationSafetyError",
    "apply_categories_to_wikitext",
    "apply_category_batch_to_commons",
    "check_categories_exist",
    "compute_upload_streak",
    "normalize_categories",
    "normalize_username",
    "preview_bulk_category_edits",
    "search_commons_categories",
    "suggest_categories_for_text",
    "summarize_portfolio",
]
