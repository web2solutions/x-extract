package main

import "testing"

// 034 T-007 AC-023.1–2
func TestGrounding(t *testing.T) {
	facts := resolve([]Fact{
		{ID: "1", Field: "name", Value: "Boron", Span: "Boron", Source: "one"},
		{ID: "1", Field: "name", Value: "Boron XR", Span: "Boron XR", Source: "two"},
		{ID: "2", Field: "name", Value: "Boronate", Span: "Boronate", Source: "three"},
	}, nil)
	if len(rank(facts, "missing")) != 0 {
		t.Fatal("fabrication")
	}
	groups := rank(facts, "boron")
	if len(groups) != 1 || len(groups[0]) != 2 {
		t.Fatal(groups)
	}
	if grounded(groups[0], "APOIO") || !grounded(groups[0], "CONFLITO") {
		t.Fatal("unsafe classification")
	}
	if grounded(nil, "APOIO") {
		t.Fatal("missing evidence")
	}
}
