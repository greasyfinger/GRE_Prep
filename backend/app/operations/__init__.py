"""Operational concerns: consistent backup, export, and validated restore.

Backups use SQLite's online backup API so a snapshot is transactionally
consistent even while the app is writing. A restore validates the archive
(schema revision + integrity + checksum) before atomically replacing the live
database, so a corrupt or incompatible backup fails safely and never leaves a
half-written database behind.
"""

from __future__ import annotations
