import atexit
import threading

_active_workers = set()
_worker_lock = threading.Lock()


def _stop_workers_at_exit():
    """Reap active local child processes on normal application shutdown."""
    with _worker_lock:
        workers = tuple(_active_workers)
    for worker in workers:
        try:
            if worker.poll() is None:
                worker.terminate()
        except OSError:
            pass
    for worker in workers:
        try:
            worker.wait(timeout=0.5)
        except Exception:
            try:
                worker.kill()
                worker.wait(timeout=0.5)
            except Exception:
                pass


atexit.register(_stop_workers_at_exit)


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
        compare1,compare2=s1.replace("U","T"),s2.replace("U","T")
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
            base = compare1[i-1]
            match, mismatch, gap = self.match, self.mismatch, self.gap
            for j in range(1, m + 1):
                diag = previous[j-1] + (match if base == compare2[j-1] else mismatch)
                up = previous[j] + gap
                left = current[j-1] + gap
                if diag >= up and diag >= left:
                    current[j], row[j] = diag, 0
                elif up >= left:
                    current[j], row[j] = up, 1
                else:
                    current[j], row[j] = left, 2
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
        matches = sum(x!="-" and y!="-" and x.replace("U","T")==y.replace("U","T") for x,y in zip(a,b))
        gaps = sum("-" in (x,y) for x,y in zip(a,b))
        return {"aligned_seq1":a,"aligned_seq2":b,"score":score,"matches":matches,
                "gaps":gaps,"mismatches":len(a)-matches-gaps,
                "similarity_percent":round(100*matches/len(a),2)}


def align_off_ui(seq1, seq2, match=2, mismatch=-1, gap=-2, cancel=None):
    """Run large exact alignments in a local child process.

    Call from a background thread, never the Tk event thread. Pure Python
    computation otherwise competes with Tk for the interpreter lock.
    Small jobs remain inline; no process-start overhead for short inputs.
    """
    import json
    import os
    from pathlib import Path
    import subprocess
    import sys
    import time

    def cancelled():
        return cancel is not None and cancel.is_set()

    if cancelled():
        raise RuntimeError("Alignment cancelled.")
    aligner = SequenceAligner(seq1, seq2, match, mismatch, gap)
    cells = (len(aligner.seq1) + 1) * (len(aligner.seq2) + 1)
    if cells > SequenceAligner.MAX_CELLS:
        raise ValueError("Alignment is too large (maximum 4 million matrix cells).")
    if cells <= 200_000:
        return aligner.align()

    payload = json.dumps({"seq1": aligner.seq1, "seq2": aligner.seq2, "match": match,
                          "mismatch": mismatch, "gap": gap})
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    project = Path(__file__).resolve().parents[1]
    try:
        process = subprocess.Popen(
            [sys.executable, "-m", "core.aligner"],
            cwd=str(project), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, encoding="utf-8", text=True,
            creationflags=flags,
        )
    except OSError:
        # An unusual local interpreter may prohibit subprocesses. Preserve
        # the same exact calculation rather than silently approximate.
        if cancelled():
            raise RuntimeError("Alignment cancelled.")
        return aligner.align()

    with _worker_lock:
        _active_workers.add(process)
    try:
        deadline = time.monotonic() + 60
        pending = payload
        while True:
            if cancelled():
                raise RuntimeError("Alignment cancelled.")
            if time.monotonic() >= deadline:
                raise RuntimeError("Alignment worker timed out. Use shorter sequences.")
            try:
                output, _stderr = process.communicate(input=pending, timeout=0.1)
                break
            except subprocess.TimeoutExpired:
                pending = None
        if process.returncode != 0:
            raise RuntimeError("Local alignment worker could not finish. Please retry.")
        response = json.loads(output)
        if "error" in response:
            raise ValueError(response["error"])
        return response["result"]
    finally:
        try:
            if process.poll() is None:
                process.terminate()
                try:
                    process.communicate(timeout=1)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.communicate()
        finally:
            with _worker_lock:
                _active_workers.discard(process)


def _worker_main():
    """Private stdin/stdout worker protocol; no UI, database, or network."""
    import json
    import sys

    try:
        request = json.load(sys.stdin)
        result = SequenceAligner(request["seq1"], request["seq2"],
                                 request["match"], request["mismatch"], request["gap"]).align()
        json.dump({"result": result}, sys.stdout)
    except Exception as error:
        json.dump({"error": str(error)}, sys.stdout)


if __name__ == "__main__":
    _worker_main()
