package main

import (
	"os"
	"os/exec"
	"strings"
	"testing"
)

func TestLease(t *testing.T) {
	// 034 T-007 one inference or training process at a time.
	dir := t.TempDir()
	lock, err := lease(dir)
	if err != nil {
		t.Fatal(err)
	}
	if second, err := lease(dir); err == nil {
		second.Close()
		t.Fatal("second concurrent caller")
	}
	lock.Close()
	next, err := lease(dir)
	if err != nil {
		t.Fatal(err)
	}
	next.Close()
}

func TestEvaluation(t *testing.T) {
	d := strings.Repeat("a", 64)
	e := evaluation{Model: "test", Digest: d, Policy: policy, Hits: 42, Total: 42}
	if !e.valid("test", d) || e.valid("test", strings.Repeat("b", 64)) || e.valid("other", d) {
		t.Fatal("model binding")
	}
	e.Hits = 39
	if e.valid("test", d) {
		t.Fatal("failed holdout")
	}
	e.Hits = 42
	e.Policy = ""
	if e.valid("test", d) {
		t.Fatal("policy mismatch")
	}
}
func TestPythonContention(t *testing.T) {
	dir := t.TempDir()
	lock, err := lease(dir)
	if err != nil {
		t.Fatal(err)
	}
	defer lock.Close()
	cmd := exec.Command("python3", "-c", `import sys
sys.path.insert(0,"../../training")
from reservation import reserve
from pathlib import Path
try:
    with reserve(Path(sys.argv[1])):
        raise RuntimeError("lease bypass")
except BlockingIOError:
    pass`, dir)
	cmd.Env = append(os.Environ(), "PYTHONDONTWRITEBYTECODE=1")
	if b, err := cmd.CombinedOutput(); err != nil {
		t.Fatal(err, string(b))
	}
}
