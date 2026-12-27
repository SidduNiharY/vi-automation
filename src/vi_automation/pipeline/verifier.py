"""Cross-family Fact Verifier enforcing provenance, quote matching, and 8-gram originality."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

import tldextract
from pydantic import BaseModel, ConfigDict, Field

from vi_automation.compliance.pacing import check_script_originality
from vi_automation.schemas.intake import IntakeVerdict, SanitizedDocument
from vi_automation.schemas.story_spec import FactClaim

# Offline PSL extractor: zero runtime network calls (VSEC-06 / VSEC-21).
_OFFLINE_TLD = tldextract.TLDExtract(suffix_list_urls=())

OFFICIAL_PRIMARY_DOMAINS: frozenset[str] = frozenset(
    {
        "arxiv.org",
        "nih.gov",
        "worldbank.org",
        "ourworldindata.org",
        "si.edu",
        "loc.gov",
        "nasa.gov",
        "github.com",
        "docker.com",
        "python.org",
        "cloudflare.com",
        "openai.com",
        "anthropic.com",
        "deepmind.google",
        "openalex.org",
        "crossref.org",
        "huggingface.co",
        "kernel.org",
        "w3.org",
        "ietf.org",
    }
)


class CrossFamilyViolationError(RuntimeError):
    """Raised when Reader and Verifier share the same model family."""


class CheckerVerdict(BaseModel):
    """Structured response from the cross-family Checker model."""

    model_config = ConfigDict(extra="forbid")

    supported: bool
    quote: str = ""
    reason: str = ""


@runtime_checkable
class CrossFamilyChecker(Protocol):
    """Cross-family model protocol verifying whether a claim is supported by a clean doc."""

    model_name: str
    model_family: str

    async def verify_claim(
        self, claim: FactClaim, clean_doc: SanitizedDocument
    ) -> CheckerVerdict: ...


class VerificationOutcome(BaseModel):
    """Result of running multi-source verification on one candidate FactClaim."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str
    verified: bool
    verified_claim: FactClaim | None = None
    distinct_domains: list[str] = Field(default_factory=list)
    rejection_reasons: list[str] = Field(default_factory=list)
    excluded_doc_ids: list[str] = Field(default_factory=list)


def extract_registrable_domain(url_or_domain: str) -> str:
    """Extract registrable eTLD+1 domain completely offline via tldextract."""
    ext = _OFFLINE_TLD(url_or_domain.strip())
    if ext.top_domain_under_public_suffix:
        return ext.top_domain_under_public_suffix.lower()
    if ext.domain and ext.suffix:
        return f"{ext.domain}.{ext.suffix}".lower()
    return ext.domain.lower()


def normalize_whitespace(text: str) -> str:
    """Collapse all whitespace runs into single spaces for deterministic quote matching."""
    return " ".join(text.split())


def is_verbatim_quote_in_text(quote: str, source_text: str) -> bool:
    """Deterministic verbatim quote check against sanitized source text."""
    norm_quote = normalize_whitespace(quote)
    if not norm_quote:
        return False
    norm_source = normalize_whitespace(source_text)
    return norm_quote in norm_source


class FactVerifier:
    """Cross-family Verifier implementing GATE-PROVENANCE and G5 anti-plagiarism."""

    def __init__(
        self,
        *,
        checker: CrossFamilyChecker,
        reader_model_family: str,
        official_primary_domains: frozenset[str] = OFFICIAL_PRIMARY_DOMAINS,
    ) -> None:
        if checker.model_family.strip().lower() == reader_model_family.strip().lower():
            raise CrossFamilyViolationError(
                f"Verifier family {checker.model_family!r} must differ from Reader family "
                f"{reader_model_family!r}"
            )
        self.checker = checker
        self.reader_model_family = reader_model_family
        self.official_primary_domains = official_primary_domains

    async def verify_claim(
        self,
        claim: FactClaim,
        source_docs: Sequence[SanitizedDocument],
        *,
        is_controversial: bool = False,
    ) -> VerificationOutcome:
        """Verify one FactClaim against clean source documents with corroboration & quote check."""
        rejection_reasons: list[str] = []
        excluded_doc_ids: list[str] = []

        if claim.flagged_untrusted:
            return VerificationOutcome(
                claim_id=claim.claim_id,
                verified=False,
                rejection_reasons=["claim_flagged_untrusted"],
            )

        # (a) Hard exclusion of any document whose IntakeVerdict != CLEAN.
        clean_docs: list[SanitizedDocument] = []
        for doc in source_docs:
            if doc.verdict != IntakeVerdict.CLEAN:
                excluded_doc_ids.append(doc.doc_id)
                continue
            clean_docs.append(doc)

        if not clean_docs:
            return VerificationOutcome(
                claim_id=claim.claim_id,
                verified=False,
                rejection_reasons=["no_clean_source_documents"],
                excluded_doc_ids=excluded_doc_ids,
            )

        # (b) Cross-family checker + deterministic verbatim quote substring check.
        supporting_domains: set[str] = set()
        supporting_urls: list[str] = []
        verified_quote: str | None = None

        for doc in clean_docs:
            verdict = await self.checker.verify_claim(claim, doc)
            if not verdict.supported:
                continue
            candidate_quote = verdict.quote.strip() or claim.verbatim_quote.strip()
            if not is_verbatim_quote_in_text(candidate_quote, doc.clean_text):
                rejection_reasons.append(f"quote_not_verbatim_in_doc:{doc.doc_id}")
                continue

            reg_domain = extract_registrable_domain(doc.source_url) or extract_registrable_domain(
                doc.registrable_domain
            )
            if reg_domain:
                supporting_domains.add(reg_domain)
            if doc.source_url not in supporting_urls:
                supporting_urls.append(doc.source_url)
            if verified_quote is None:
                verified_quote = candidate_quote

        if not supporting_domains or verified_quote is None:
            rejection_reasons.append("no_verbatim_supported_source")
            return VerificationOutcome(
                claim_id=claim.claim_id,
                verified=False,
                distinct_domains=sorted(supporting_domains),
                rejection_reasons=rejection_reasons,
                excluded_doc_ids=excluded_doc_ids,
            )

        # (c) Corroboration rules via offline tldextract domains.
        has_official_primary = bool(supporting_domains & self.official_primary_domains)
        required_domains = 3 if is_controversial else 2

        corroborated = (
            len(supporting_domains) >= required_domains
            if is_controversial
            else (len(supporting_domains) >= required_domains or has_official_primary)
        )
        if not corroborated:
            rejection_reasons.append(
                f"insufficient_domain_corroboration:found={len(supporting_domains)},"
                f"required={required_domains}"
            )
            return VerificationOutcome(
                claim_id=claim.claim_id,
                verified=False,
                distinct_domains=sorted(supporting_domains),
                rejection_reasons=rejection_reasons,
                excluded_doc_ids=excluded_doc_ids,
            )

        verified_claim = FactClaim(
            claim_id=claim.claim_id,
            statement=claim.statement,
            verbatim_quote=verified_quote,
            source_urls=supporting_urls,
            registrable_domains=sorted(supporting_domains),
            is_official_primary_source=has_official_primary,
            verified_by=self.checker.model_name,
            flagged_untrusted=False,
        )
        return VerificationOutcome(
            claim_id=claim.claim_id,
            verified=True,
            verified_claim=verified_claim,
            distinct_domains=sorted(supporting_domains),
            rejection_reasons=[],
            excluded_doc_ids=excluded_doc_ids,
        )

    @staticmethod
    def verify_script_originality(
        script_text: str,
        source_docs: Sequence[SanitizedDocument],
        *,
        extra_references: Sequence[str] = (),
        max_overlap: float = 0.15,
    ) -> float:
        """Enforce G5 <= 15% 8-gram anti-plagiarism check against clean source corpus."""
        references = [doc.clean_text for doc in source_docs if doc.verdict == IntakeVerdict.CLEAN]
        references.extend(extra_references)
        return check_script_originality(
            script_text=script_text,
            reference_texts=references,
            max_overlap=max_overlap,
            n=8,
        )
