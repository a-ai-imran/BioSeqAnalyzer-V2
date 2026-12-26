import csv


def _csv_safe_text(value):
    """Keep arbitrary text from being interpreted as a spreadsheet formula."""
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    if isinstance(value, str) and value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


def _length_unit(data):
    return "nt" if str(data.get("seq_type", "")).upper() == "RNA" else "bp"


METHOD_ORF = "Complete 6-frame ORFs: ATG/AUG start; standard stop; 1-based inclusive original-sequence coordinates."
METHOD_PROTEIN = "Standard genetic code, frame +1; stops at first stop codon; incomplete trailing codon omitted."
METHOD_ALIGNMENT = "Global alignment: +2 match, -1 mismatch, -2 gap; percent identity = matches / aligned columns (including gaps). T/U equivalent."


def export_analysis_txt(file_path: str, data: dict, orfs: list):
    with open(file_path, "w", encoding="utf-8") as f:
        f.write("=== BioSeqAnalyzer Report ===\n")
        f.write(f"Title: {data['title']}\n")
        f.write(f"Type: {data['seq_type']}\n")
        f.write(f"Length: {data['length']} {_length_unit(data)}\n")
        f.write(f"GC Content: {data['gc_content']}%\n")
        f.write(f"AT/AU Content: {data['at_content']}%\n")
        f.write(f"Raw Sequence:\n{data['raw_sequence']}\n\n")
        if data.get("reverse_complement"):
            f.write(f"Reverse Complement:\n{data['reverse_complement']}\n\n")
        if data.get("transcribed_rna"):
            f.write(f"Transcribed RNA:\n{data['transcribed_rna']}\n\n")
        if data.get("protein_seq"):
            f.write(f"Translated Protein:\n{data['protein_seq']}\n\n")
        f.write(METHOD_PROTEIN + "\n" + METHOD_ORF + "\n\n")
        f.write(f"ORFs Found: {len(orfs)}\n")
        for orf in orfs:
            f.write(f"  Frame {orf['frame']} | Start: {orf['start']} | End: {orf['end']} | Length: {orf['length']} {_length_unit(data)}\n")
            f.write(f"  {orf['sequence']}\n")


def export_analysis_csv(file_path: str, data: dict, orfs: list):
    with open(file_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Field", "Value"])
        writer.writerow(["Title", _csv_safe_text(data["title"])])
        writer.writerow(["Type", data["seq_type"]])
        writer.writerow(["Length", data["length"]])
        writer.writerow(["Length unit", _length_unit(data)])
        writer.writerow(["GC Content (%)", data["gc_content"]])
        writer.writerow(["AT/AU Content (%)", data["at_content"]])
        writer.writerow(["Raw Sequence", data["raw_sequence"]])
        writer.writerow(["Reverse Complement", data.get("reverse_complement", "")])
        writer.writerow(["Transcribed RNA", data.get("transcribed_rna", "")])
        writer.writerow(["Protein Sequence", data.get("protein_seq", "")])
        writer.writerow(["Translation method", METHOD_PROTEIN])
        writer.writerow(["ORF method", METHOD_ORF])
        writer.writerow([])
        writer.writerow(["Frame", "Start", "End", "Length", "ORF Sequence"])
        for orf in orfs:
            writer.writerow([_csv_safe_text(orf["frame"]), orf["start"], orf["end"], orf["length"], orf["sequence"]])


def export_analysis_fasta(file_path: str, title: str, sequence: str):
    with open(file_path, "w", encoding="utf-8") as f:
        safe_title = "_".join(title.split()) or "Sequence"
        f.write(f">{safe_title}\n")
        for i in range(0, len(sequence), 60):
            f.write(sequence[i:i + 60] + "\n")


def export_analysis_pdf(file_path: str, data: dict, orfs: list):
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    from textwrap import wrap

    c = canvas.Canvas(str(file_path), pagesize=letter)
    _, height = letter
    y = height - 50

    def line(text, bold=False):
        nonlocal y
        for segment in wrap(str(text), width=88, replace_whitespace=False) or [""]:
            if y < 52:
                c.showPage()
                y = height - 50
            c.setFont("Helvetica-Bold" if bold else "Courier", 10 if bold else 9)
            c.drawString(45, y, segment)
            y -= 14

    line("BioSeqAnalyzer - Sequence Analysis Report", True)
    for key, value in (("Title",data["title"]),("Sequence Type",data["seq_type"]),("Length",f"{data['length']} {_length_unit(data)}"),
                       ("GC Content (%)",data["gc_content"]),("AT/AU Content (%)",data["at_content"]),
                       ("ORFs Found",len(orfs))):
        line(f"{key}: {value}")
    for name, key in (("Raw Sequence","raw_sequence"),("Reverse Complement","reverse_complement"),
                      ("Transcribed RNA","transcribed_rna"),("Translated Protein","protein_seq")):
        if data.get(key):
            line(name,True)
            line(data[key])
    line(METHOD_PROTEIN)
    line(METHOD_ORF)
    if orfs:
        line("Complete ORFs (positions on original sequence)",True)
        for item in orfs:
            line(f"Frame {item['frame']} | {item['start']} - {item['end']} | Length {item['length']}")
            line(item["sequence"])
    c.save()


def export_alignment_txt(file_path: str, data: dict):
    with open(file_path, "w", encoding="utf-8") as f:
        f.write("=== BioSeqAnalyzer Alignment Report ===\n")
        f.write(f"Sequence 1: {data['seq1_name']}\n")
        f.write(f"Sequence 2: {data['seq2_name']}\n")
        f.write(f"Score: {data['score']}\n")
        f.write(f"Matches: {data['matches']}\n")
        f.write(f"Mismatches: {data['mismatches']}\n")
        f.write(f"Gaps: {data['gaps']}\n")
        f.write(f"Similarity / percent identity: {data['similarity_percent']}%\n")
        f.write(METHOD_ALIGNMENT + "\n\n")
        f.write(f"Aligned Seq 1:\n{data['aligned_seq1']}\n")
        f.write(f"Aligned Seq 2:\n{data['aligned_seq2']}\n")


def export_alignment_csv(file_path: str, data: dict):
    with open(file_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Field", "Value"])
        for key in ["seq1_name", "seq2_name", "score", "matches", "mismatches", "gaps", "similarity_percent", "aligned_seq1", "aligned_seq2"]:
            writer.writerow([key, _csv_safe_text(data[key]) if key in ("seq1_name","seq2_name") else data[key]])
        writer.writerow(["Alignment method", METHOD_ALIGNMENT])