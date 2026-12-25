package main

import (
	"os"
	"path/filepath"
	"testing"
)

func TestResolution(t *testing.T) {
	// 034/T-004 AC-009.1 AC-011.1 AC-022.1 AC-022.2
	a := Fact{ID: "cid:1", Field: "name", Value: "A", Source: "s1", Span: "quoted A"}
	b := Fact{ID: a.ID, Field: a.Field, Value: "B", Source: "s2", Span: "quoted B"}
	rows := resolve([]Fact{a, b}, nil)
	if len(rows) != 2 || rows[0].State != "conflict" || rows[1].State != "conflict" {
		t.Fatal(rows)
	}
	for _, span := range []string{"invented", "quoted B"} {
		rows = resolve([]Fact{a, b}, []Decision{{ID: b.ID, Field: b.Field, Value: b.Value, Span: span, Source: b.Source, Agent: "qa"}})
		if (rows[1].State == "agent-resolved") != (span == b.Span) || len(rows) != 2 {
			t.Fatal(rows)
		}
	}
	a.Confirmed = true
	rows = resolve([]Fact{b, a}, nil)
	if rows[1].State != "confirmed" || rows[0].State == "working" {
		t.Fatal(rows)
	}
}

func TestIntegrity(t *testing.T) {
	// 034/T-003 AC-015.1 AC-017.1 AC-020.1
	root := t.TempDir()
	if verify(root) == nil {
		t.Fatal("incomplete run")
	}
	if guard([]byte("Blocked"), []string{"blocked"}) == nil {
		t.Fatal("guard bypass")
	}
	if err := os.WriteFile(filepath.Join(root, "manifest.json"), []byte("{}"), 0600); err != nil {
		t.Fatal(err)
	}
	if verify(root) == nil {
		t.Fatal("empty manifest")
	}
}
