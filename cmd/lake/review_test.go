package main

import "testing"

func TestReview(t *testing.T) {
	// 034/T-004 AC-006.1, AC-008.1, AC-022.1
	b := bundle{Registry: map[string]chem{"a": {CID: "5"}}, Evidence: []evidence{{"public", "catalog", "p1", "value 10 mg"}}}
	b.Claims = []claim{{Locator: "p1", Identity: chem{CID: "5"}, Field: "amount", Value: "10 mg"}}
	s := snapshot{facts: []Fact{{ID: "a", Field: "name", Value: "Known"}}}
	b.apply(&s)
	if len(s.facts) != 2 || s.facts[1].Span != "value 10 mg" {
		t.Fatal(s.facts)
	}
	b.Claims[0].Value = "15 mg"
	b.apply(&s)
	b.Claims[0].Value = "10 mg"
	b.Registry["b"] = chem{CID: "5"}
	s.facts = append(s.facts, Fact{ID: "b", Field: "name", Value: "Second"})
	b.apply(&s)
	if len(s.facts) != 3 || s.gaps.Len() == 0 {
		t.Fatal(s.facts)
	}
}
