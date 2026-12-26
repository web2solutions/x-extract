package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
)

func TestCatalogRead(t *testing.T) {
	// 034/T-003, AC-007.1, AC-015.1, AC-017.1, AC-020.1
	input, root := t.TempDir(), t.TempDir()
	put := func(k, v string) {
		t.Helper()
		if err := os.WriteFile(filepath.Join(input, k), []byte(v), 0600); err != nil {
			t.Fatal(err)
		}
	}
	counts := map[string]int{}
	for _, k := range tables {
		counts[k] = 0
	}
	counts["product_field_values"] = 3
	counts["food_nutrients"] = 1
	meta, _ := json.Marshal(map[string]any{"tables": tables, "counts": counts})
	put("complete.json", string(meta))
	for _, k := range tables {
		put(k+".jsonl", "")
	}
	put("product_field_values.jsonl", `{"product_id":"a","field":"name","source_key":"one","value":"X"}
{"product_id":"a","field":"name","source_key":"two","value":"Y"}
{"product_id":"b","field":"name","source_key":"three","value":"Z"}`)
	put("food_nutrients.jsonl", `{"food_id":"f","nutrient":"a","working":5,"snapshot":0}`)
	put("seeds.json", `[{"name":"seed/peptide-guide.json","raw":"{}"}]`)
	patterns := []string{"forbidden"}
	dir, err := build(input, root, patterns)
	if err != nil {
		t.Fatal(err)
	}
	zero, err := lookup(dir, "f", "nutrient.a")
	if err != nil || len(zero) != 1 || zero[0].Value != "0" {
		t.Fatal(zero, err)
	}
	answers, err := ask(dir, "X", "")
	if err != nil || len(answers) != 1 || answers[0].Review != "" || len(answers[0].Evidence) != 2 {
		t.Fatal(answers, err)
	}
	again, err := build(input, root, patterns)
	if err != nil || dir != again {
		t.Fatal(again, err)
	}
	// 034/T-002: the same file set with a truncated family must fail.
	put("food_nutrients.jsonl", "")
	if _, err = build(input, root, patterns); err == nil {
		t.Fatal("missing nutrient row")
	}
	put("food_nutrients.jsonl", `{"food_id":"f","nutrient":"a","working":5,"snapshot":0}`)
	counts["products"] = 1
	meta, _ = json.Marshal(map[string]any{"tables": tables, "counts": counts})
	put("complete.json", string(meta))
	put("products.jsonl", `{"name":"Forbidden"}`)
	if _, err = build(input, root, patterns); err == nil {
		t.Fatal("guard")
	}
	rows, err := lookup(dir, "a", "name")
	if err != nil || len(rows) != 2 || rows[0].State != "conflict" || rows[1].Source != "two" {
		t.Fatal(rows, err)
	}
	file := filepath.Join(dir, "silver.parquet")
	if err = os.Chmod(file, 0600); err != nil {
		t.Fatal(err)
	}
	if err = os.WriteFile(file, []byte("corrupt"), 0600); err != nil {
		t.Fatal(err)
	}
	if _, err = lookup(dir, "a", "name"); err == nil {
		t.Fatal("tamper")
	}
}

func TestDemoRequiresProof(t *testing.T) {
	// 034/T-002 AC-003.1
	input := t.TempDir()
	file := filepath.Join(input, "demo.sealed")
	if err := os.WriteFile(file, []byte("sealed"), 0600); err != nil {
		t.Fatal(err)
	}
	if purge(input, t.TempDir()) == nil {
		t.Fatal("unverified cleanup")
	}
	if _, err := os.Stat(file); err != nil {
		t.Fatal(err)
	}
}
