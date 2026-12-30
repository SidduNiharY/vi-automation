"""Public exports for V&I Automation compliance engine."""

from vi_automation.compliance.disclosure import DisclosureDecision, evaluate_synthetic_disclosure
from vi_automation.compliance.licenses import (
    APPROVED_LICENSE_CODES,
    BANNED_LICENSE_SUBSTRINGS,
    BANNED_MODEL_PATTERNS,
    BANNED_SOURCE_PATTERNS,
    BannedLicenseError,
    validate_asset_provenance,
    validate_model_license,
    validate_source_name,
    validate_story_spec_compliance,
)
from vi_automation.compliance.pacing import (
    BANNED_AI_SLOP_PHRASES,
    AntiSlopViolationError,
    PacingViolationError,
    PlagiarismOverlapError,
    check_anti_slop_and_cadence,
    check_script_originality,
    compute_8gram_overlap,
    lint_story_pacing,
)
from vi_automation.compliance.rotation import (
    TemplateRepetitionError,
    check_visual_grammar_rotation,
)

__all__ = [
    "APPROVED_LICENSE_CODES",
    "BANNED_AI_SLOP_PHRASES",
    "BANNED_LICENSE_SUBSTRINGS",
    "BANNED_MODEL_PATTERNS",
    "BANNED_SOURCE_PATTERNS",
    "AntiSlopViolationError",
    "BannedLicenseError",
    "DisclosureDecision",
    "PacingViolationError",
    "PlagiarismOverlapError",
    "TemplateRepetitionError",
    "check_anti_slop_and_cadence",
    "check_script_originality",
    "check_visual_grammar_rotation",
    "compute_8gram_overlap",
    "evaluate_synthetic_disclosure",
    "lint_story_pacing",
    "validate_asset_provenance",
    "validate_model_license",
    "validate_source_name",
    "validate_story_spec_compliance",
]
