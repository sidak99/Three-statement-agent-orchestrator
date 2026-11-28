"""Deep Dive Report generator for 3-statement model orchestrator.

Stage 0b of /build_ticker workflow. Generates a Word .docx investor deep dive report
matching the user's existing reference reports (Alt-Data/Initiation Report/References/).

Components:
- materials_intake.py: Stage 0a -- discover/prompt for proprietary research files
- sources.py: pull standard public sources (10-K, transcripts, press releases, VA)
- stock_reaction.py: per-print stock reaction analysis (hardest section)
- sections.py: render each of the 12 report sections
- generator.py: top-level orchestration; produces .docx
- delta.py: quarterly delta report (post-rollover, shorter ~2-page update)
"""
