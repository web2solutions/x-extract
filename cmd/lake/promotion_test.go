package main

import "testing"

func TestPromotion(t *testing.T) {
	// 034/T-006 AC-018.1
	if _, err := promote(t.TempDir(), t.TempDir()); err == nil {
		t.Fatal("unverified promotion")
	}
	rows := gold([]Fact{{State: "conflict"}, {State: "gap"}, {State: "confirmed"}, {State: "working"}, {State: "alternative"}})
	if len(rows) != 2 {
		t.Fatal(rows)
	}
}
