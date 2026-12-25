package main

import "testing"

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
