"""Tutor domain: minimal per-request context, structured schemas, and (P4-005)
a bounded LangChain/LangGraph loop over allowlisted semantic tools.

Boundaries (docs/AGENTS.md, docs/ARCHITECTURE.md):

- The LLM never owns scheduling, pile membership, grading, progress, or factual
  etymology. It only phrases teaching prose over already-sourced facts.
- Context excludes learner history, notes, secrets, and unrelated words.
- Every generated artifact is explicitly labeled generated and versioned.
- Tools are semantic and allowlisted; no arbitrary URL / shell / code / write.
"""

from __future__ import annotations
