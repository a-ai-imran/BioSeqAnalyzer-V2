import csv
from pathlib import Path


def clean_sequence(raw_text: str) -> str:
    lines = raw_text.splitlines()
    headers = sum(line.lstrip().startswith(">") for line in lines)
    if headers > 1:
        raise ValueError("Multiple FASTA records detected; import one sequence at a time.")
    seq = "".join("".join(line.split()) for line in lines if not line.lstrip().startswith(">")).upper()
    if detect_sequence_type(seq) == "INVALID":
        raise ValueError("File does not contain one valid DNA/RNA sequence.")
    return seq


def read_sequence_file(file_path: str) -> tuple:
    path = Path(file_path)
    try:
        if path.suffix.lower() in (".txt", ".fasta", ".fa"):
            seq = clean_sequence(path.read_text(encoding="utf-8-sig"))
        elif path.suffix.lower() == ".csv":
            with path.open(encoding="utf-8-sig", newline="") as f:
                rows = [row for row in csv.reader(f) if any(cell.strip() for cell in row)]
            if not rows:
                raise ValueError("CSV file is empty.")
            headers = [cell.strip().lower() for cell in rows[0]]
            indices = [i for i, name in enumerate(headers) if name in {"sequence","seq","dna","rna","raw sequence","raw_sequence"}]
            if indices:
                if len(indices) != 1:
                    raise ValueError("CSV must contain exactly one sequence column.")
                values = [row[indices[0]].strip() for row in rows[1:] if len(row)>indices[0] and row[indices[0]].strip()]
            else:
                values = [cell.strip() for row in rows for cell in row if cell.strip()]
            if len(values) != 1:
                raise ValueError("CSV must contain exactly one sequence record.")
            seq = clean_sequence(values[0])
        else:
            return False, "Unsupported file format! Use .fasta, .fa, .txt, or .csv.", ""
        return True, "File loaded successfully.", seq
    except (OSError, UnicodeError, ValueError, csv.Error) as error:
        return False, str(error), ""


def detect_sequence_type(sequence: str) -> str:
    seq = "".join(sequence.upper().split())
    if not seq:
        return "INVALID"
    bases = set(seq)
    if bases <= set("ACG"):
        return "AMBIGUOUS"
    if bases <= set("ACGT"):
        return "DNA"
    if bases <= set("ACGU"):
        return "RNA"
    return "INVALID"
