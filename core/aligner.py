class SequenceAligner:
    """Exact Needleman-Wunsch global alignment for supported input sizes."""
    MATCH_SCORE = 1
    MISMATCH_SCORE = -1
    GAP_PENALTY = -1
    MAX_CELLS = 4_000_000

    def __init__(self, seq1: str, seq2: str, match=None, mismatch=None, gap=None):
        self.seq1 = "".join(seq1.upper().split())
        self.seq2 = "".join(seq2.upper().split())
        self.match = self.MATCH_SCORE if match is None else match
        self.mismatch = self.MISMATCH_SCORE if mismatch is None else mismatch
        self.gap = self.GAP_PENALTY if gap is None else gap

    @staticmethod
    def valid_sequence(seq):
        return bool(seq) and (set(seq) <= set("ACGT") or set(seq) <= set("ACGU"))

    def align(self) -> dict:
        s1, s2 = self.seq1, self.seq2
        if not self.valid_sequence(s1) or not self.valid_sequence(s2):
            raise ValueError("Enter valid DNA or RNA sequences (A,C,G,T or A,C,G,U).")
        n, m = len(s1), len(s2)
        if (n + 1) * (m + 1) > self.MAX_CELLS:
            raise ValueError("Sequences are too long for this desktop alignment. Shorten them; no approximate score was calculated.")
        # Each traceback cell uses one byte. Scores need only two rows.
        trace = [bytearray(m + 1) for _ in range(n + 1)]
        trace[0][1:] = bytes([2]) * m
        previous = [j * self.gap for j in range(m + 1)]
        for i in range(1, n + 1):
            current = [i * self.gap] + [0] * m
            row = trace[i]
            row[0] = 1
            for j in range(1, m + 1):
                diag = previous[j-1] + (self.match if s1[i-1] == s2[j-1] else self.mismatch)
                up = previous[j] + self.gap
                left = current[j-1] + self.gap
                best = max(diag, up, left)
                current[j] = best
                row[j] = 0 if best == diag else (1 if best == up else 2)
            previous = current
        score = previous[m]
        i, j = n, m
        a, b = [], []
        while i or j:
            direction = trace[i][j]
            if i and j and direction == 0:
                a.append(s1[i-1]); b.append(s2[j-1]); i -= 1; j -= 1
            elif i and (j == 0 or direction == 1):
                a.append(s1[i-1]); b.append("-"); i -= 1
            else:
                a.append("-"); b.append(s2[j-1]); j -= 1
        a, b = "".join(reversed(a)), "".join(reversed(b))
        matches = sum(x == y and x != "-" for x,y in zip(a,b))
        gaps = sum("-" in (x,y) for x,y in zip(a,b))
        return {"aligned_seq1":a,"aligned_seq2":b,"score":score,"matches":matches,
                "gaps":gaps,"mismatches":len(a)-matches-gaps,
                "similarity_percent":round(100*matches/len(a),2)}
