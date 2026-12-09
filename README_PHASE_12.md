# Phase 12 — Resume quality gates

This phase strengthens the deterministic guardrails around AI-generated resume drafts.

## Changes
- Numeric claims are checked across the headline, summary and highlighted skills, not only experience/project bullets.
- Highlighted skills must match the candidate's explicitly approved skills list.
- Existing bullet-level evidence matching and numeric-claim validation remain in place.
- The checks run both immediately after generation and again when a draft is revalidated for approval.
- Added regression tests for fabricated summary metrics and unsupported skill additions.

## Safety boundary
These checks do not prove every paraphrased sentence is true. They are deterministic safeguards against specific high-impact failure modes. Human review remains mandatory, and unsupported claims should be added to the profile only after the candidate verifies them.
