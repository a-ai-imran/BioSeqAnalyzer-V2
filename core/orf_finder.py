from core.sequence import DNASequence


class ORFFinder:
    START_CODON = "ATG"
    STOP_CODONS = {"TAA", "TAG", "TGA"}

    def __init__(self, dna_sequence: str):
        self.dna = DNASequence(dna_sequence)

    def _find_in_strand(self, seq: str, strand_label: str) -> list:
        orfs = []
        size = len(seq)
        # One pass per frame. Report first-start-to-stop non-overlapping complete ORFs.
        for frame in range(3):
            start = None
            for i in range(frame, size - 2, 3):
                codon = seq[i:i+3]
                if start is None:
                    if codon == self.START_CODON:
                        start = i
                elif codon in self.STOP_CODONS:
                    end = i + 3
                    left, right = (start+1,end) if strand_label == "+" else (size-end+1,size-start)
                    orfs.append({"frame":f"{strand_label}{frame+1}","start":left,"end":right,
                                 "length":end-start,"sequence":seq[start:end]})
                    start = None
        return orfs

    def find_all_orfs(self):
        if not self.dna.validate():
            raise ValueError("ORF analysis requires a valid DNA sequence.")
        return self._find_in_strand(self.dna.sequence,"+") + self._find_in_strand(self.dna.reverse_complement(),"-")
