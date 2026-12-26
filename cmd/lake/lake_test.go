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

// 034/FR-007, FR-009, AC-006.1
func TestMeasurements(t *testing.T) {
	a := Fact{ID: "a", Field: "halfLife", Kind: "plasma-half-life", Class: "publication", Value: "5", Span: "5", Source: "a", Confirmed: true}
	b := a
	b.Kind = "tissue-duration"
	b.Value = "2"
	b.Span = "2"
	b.Confirmed = false
	b.Class = "pubchem"
	rows := resolve([]Fact{a, b}, nil)
	if rows[1].State != "working" || len(rank(rows, "halfLife")) != 2 {
		t.Fatal(rows)
	}
	c := b
	c.Value = "4"
	c.Span = "4"
	if resolve([]Fact{b, c}, nil)[0].State != "conflict" {
		t.Fatal("disagreement lost")
	}
	for _, v := range []string{"0.5 mg", "0,5 mg", "-5 mg", "- 5 mg", "+5 mg", "−5 mg", "25 mg", "5 mg/mL", "5 mg2"} {
		if span(v, "5 mg") {
			t.Fatal(v)
		}
	}
	if !span("Dose: 5 mg.", "5 mg") || !span("Dose: 0,5 mg.", "0,5 mg") {
		t.Fatal("complete evidence")
	}
}
