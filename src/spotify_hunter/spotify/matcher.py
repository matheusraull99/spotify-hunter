"""Score Spotify search results against an InputTrack.

Strategy:
1. ISRC match — perfect confidence.
2. Otherwise, weighted fuzzy score: 0.6 * artist + 0.4 * title, on normalised strings.
3. Above `threshold` → MATCHED, below → LOW_CONFIDENCE; empty candidates → NOT_FOUND.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from rapidfuzz import fuzz

from spotify_hunter.models import InputTrack, MatchResult, MatchStatus, SpotifyTrack

_PAREN_RE = re.compile(r"\s*[\(\[].*?[\)\]]\s*")
_FEAT_RE = re.compile(
    r"\s*(?:feat\.?|featuring|ft\.?|with|w/)\s+.*$",
    flags=re.IGNORECASE,
)
_REMASTER_RE = re.compile(
    r"\s*-?\s*(remaster(?:ed)?|deluxe|edit|version|mono|stereo|live|radio edit)\s*\d{0,4}\s*$",
    flags=re.IGNORECASE,
)
_PUNCT_RE = re.compile(r"[^\w\s]")
_WS_RE = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Lowercase, strip diacritics, drop parentheticals/feat/remaster tails, collapse space."""
    decomposed = unicodedata.normalize("NFKD", text)
    ascii_only = decomposed.encode("ascii", "ignore").decode("ascii")
    cleaned = _PAREN_RE.sub(" ", ascii_only)
    cleaned = _FEAT_RE.sub("", cleaned)
    cleaned = _REMASTER_RE.sub("", cleaned)
    cleaned = _PUNCT_RE.sub(" ", cleaned)
    return _WS_RE.sub(" ", cleaned).strip().lower()


@dataclass(slots=True)
class TrackMatcher:
    threshold: float = 0.78
    artist_weight: float = 0.6
    title_weight: float = 0.4

    def __post_init__(self) -> None:
        total = self.artist_weight + self.title_weight
        if not 0.99 <= total <= 1.01:
            raise ValueError("artist_weight + title_weight must sum to 1.0")

    def match(self, candidate_input: InputTrack, candidates: list[SpotifyTrack]) -> MatchResult:
        if not candidates:
            return MatchResult(input=candidate_input, spotify=None, status=MatchStatus.NOT_FOUND)

        if candidate_input.isrc:
            for c in candidates:
                if c.isrc and c.isrc.lower() == candidate_input.isrc.lower():
                    return MatchResult(
                        input=candidate_input,
                        spotify=c,
                        status=MatchStatus.MATCHED,
                        score=1.0,
                        reason="isrc",
                    )

        scored = sorted(
            ((self._score(candidate_input, c), c) for c in candidates),
            key=lambda pair: pair[0],
            reverse=True,
        )
        best_score, best = scored[0]
        status = MatchStatus.MATCHED if best_score >= self.threshold else MatchStatus.LOW_CONFIDENCE
        return MatchResult(
            input=candidate_input,
            spotify=best,
            status=status,
            score=best_score,
            reason="fuzzy",
        )

    def _score(self, source: InputTrack, candidate: SpotifyTrack) -> float:
        artist_score = (
            max(
                fuzz.token_set_ratio(normalize(source.artist), normalize(a))
                for a in candidate.artists
            )
            if candidate.artists
            else 0
        )
        title_score = fuzz.token_set_ratio(normalize(source.title), normalize(candidate.name))
        combined = (artist_score * self.artist_weight + title_score * self.title_weight) / 100.0
        return round(combined, 4)
