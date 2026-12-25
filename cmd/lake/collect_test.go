package main

import "testing"

func TestEvidence(t *testing.T) {
	// 034 T-004 AC-005.1–3 AC-006.1 AC-008.1
	hosts := map[string]bool{"example.org": true}
	for _, u := range []string{"https://bad.org", "https://example.org/account", "https://u@example.org", "https://example.org/%6cogin", "https://example.org/?password=a"} {
		if allowed(u, hosts) {
			t.Fatal(u)
		}
	}
	if !allowed("https://example.org/article", hosts) {
		t.Fatal("public")
	}
	a := chem{CID: "42", CAS: "1"}
	if a.same(chem{}) || a.same(chem{CID: "42", CAS: "2"}) || !a.same(chem{CID: "42"}) {
		t.Fatal("identity")
	}
	if span("120 mg", "20 mg") || span("absent", "10") || !span("Value: 10 mg.", "10 mg") {
		t.Fatal("span")
	}
}
