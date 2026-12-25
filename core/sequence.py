from abc import ABC, abstractmethod


class BiologicalSequence(ABC):
    def __init__(self, sequence: str):
        self._sequence = "".join(sequence.upper().split())

    @property
    def sequence(self) -> str:
        return self._sequence

    def get_length(self) -> int:
        return len(self._sequence)

    def get_base_counts(self) -> dict:
        counts = {}
        for base in self._sequence:
            counts[base] = counts.get(base, 0) + 1
        return counts

    def calculate_gc_content(self) -> float:
        if len(self._sequence) == 0:
            return 0.0
        g_count = self._sequence.count("G")
        c_count = self._sequence.count("C")
        return round(((g_count + c_count) / len(self._sequence)) * 100, 2)

    @abstractmethod
    def validate(self) -> bool:
        pass

    @abstractmethod
    def calculate_at_or_au_content(self) -> float:
        pass


class DNASequence(BiologicalSequence):
    VALID_BASES = {"A", "T", "C", "G"}

    def validate(self) -> bool:
        if len(self._sequence) == 0:
            return False
        return all(base in self.VALID_BASES for base in self._sequence)

    def calculate_at_or_au_content(self) -> float:
        if len(self._sequence) == 0:
            return 0.0
        a_count = self._sequence.count("A")
        t_count = self._sequence.count("T")
        return round(((a_count + t_count) / len(self._sequence)) * 100, 2)

    def reverse_complement(self) -> str:
        pairs = {"A": "T", "T": "A", "C": "G", "G": "C"}
        return "".join(pairs.get(base, base) for base in reversed(self._sequence))

    def transcribe(self) -> str:
        return self._sequence.replace("T", "U")


class RNASequence(BiologicalSequence):
    VALID_BASES = {"A", "U", "C", "G"}

    CODON_TABLE = {
        "AUG": "M", "UUU": "F", "UUC": "F", "UUA": "L", "UUG": "L",
        "UCU": "S", "UCC": "S", "UCA": "S", "UCG": "S",
        "UAU": "Y", "UAC": "Y", "UAA": "*", "UAG": "*",
        "UGU": "C", "UGC": "C", "UGA": "*", "UGG": "W",
        "CUU": "L", "CUC": "L", "CUA": "L", "CUG": "L",
        "CCU": "P", "CCC": "P", "CCA": "P", "CCG": "P",
        "CAU": "H", "CAC": "H", "CAA": "Q", "CAG": "Q",
        "CGU": "R", "CGC": "R", "CGA": "R", "CGG": "R",
        "AUU": "I", "AUC": "I", "AUA": "I",
        "ACU": "T", "ACC": "T", "ACA": "T", "ACG": "T",
        "AAU": "N", "AAC": "N", "AAA": "K", "AAG": "K",
        "AGU": "S", "AGC": "S", "AGA": "R", "AGG": "R",
        "GUU": "V", "GUC": "V", "GUA": "V", "GUG": "V",
        "GCU": "A", "GCC": "A", "GCA": "A", "GCG": "A",
        "GAU": "D", "GAC": "D", "GAA": "E", "GAG": "E",
        "GGU": "G", "GGC": "G", "GGA": "G", "GGG": "G"
    }

    def validate(self) -> bool:
        if len(self._sequence) == 0:
            return False
        return all(base in self.VALID_BASES for base in self._sequence)

    def calculate_at_or_au_content(self) -> float:
        if len(self._sequence) == 0:
            return 0.0
        a_count = self._sequence.count("A")
        u_count = self._sequence.count("U")
        return round(((a_count + u_count) / len(self._sequence)) * 100, 2)

    def translate(self) -> str:
        protein = []
        for i in range(0, len(self._sequence) - 2, 3):
            codon = self._sequence[i:i+3]
            amino_acid = self.CODON_TABLE.get(codon, "X")
            if amino_acid == "*":
                break
            protein.append(amino_acid)
        return "".join(protein)


if __name__ == "__main__":
    dna = DNASequence("ATGGCCATTGTAATGGGCCGCTGAAAGGGTGCCCGATAG")
    print("Valid DNA:", dna.validate())
    print("Length:", dna.get_length())
    print("GC%:", dna.calculate_gc_content())
    print("AT%:", dna.calculate_at_or_au_content())
    rna_str = dna.transcribe()
    print("RNA:", rna_str)
    rna = RNASequence(rna_str)
    print("Protein:", rna.translate())