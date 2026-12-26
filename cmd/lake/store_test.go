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
	counts["product_field_values"] = 5
	counts["food_nutrients"] = 1
	counts["food_confirmations"] = 1
	put("complete.json", "{}")
	for _, k := range tables {
		put(k+".jsonl", "")
	}
	put("product_field_values.jsonl", `{"product_id":"a","field":"name","source_key":"one","value":"X"}
{"product_id":"a","field":"name","source_key":"two","value":"Y"}
{"product_id":"b","field":"name","source_key":"three","value":"Z"}
{"product_id":"z","field":"halfLife","fact_kind":"plasma","source_key":"one","class":"pubchem","citation_cid":"42","value":"1"}
{"product_id":"z","field":"halfLife","fact_kind":"tissue","source_key":"two","class":"publication","citation_public_id":"p2","value":"2"}`)
	put("food_nutrients.jsonl", `{"food_id":"f","nutrient":"a","working":0,"snapshot":5}`)
	put("food_confirmations.jsonl", `{"food_id":"f","field":"a"}`)
	patterns := []string{"forbidden"}
	seeds := []seedInput{}
	for _, name := range requiredSeeds {
		seeds = append(seeds, seedInput{name, "{}"})
	}
	write := func(files []seedInput) {
		h := inventory{Version: 1, Tables: tables, Counts: counts, JSONL: map[string]string{}, Seeds: map[string]string{}}
		for _, name := range tables {
			b, err := read(input, name+".jsonl")
			if err != nil {
				t.Fatal(err)
			}
			h.JSONL[name] = digest(b)
		}
		for _, f := range files {
			h.Seeds[f.Name] = digest([]byte(f.Raw))
		}
		meta, _ := json.Marshal(h)
		put("complete.json", string(meta))
		encoded, _ := json.Marshal(files)
		put("seeds.json", string(encoded))
	}
	reject := func() {
		t.Helper()
		if _, err := build(input, root, patterns); err == nil {
			t.Fatal("invalid contract accepted")
		}
	}
	write(seeds[1:])
	reject()
	write(append(seeds, seeds[0]))
	reject()
	write(seeds)
	put("foods.jsonl", "{}")
	reject()
	counts["foods"] = 2
	put("foods.jsonl", "{}\n")
	write(seeds)
	reject()
	counts["foods"] = 0
	put("foods.jsonl", "")
	write(seeds)
	dir, err := build(input, root, patterns)
	if err != nil {
		t.Fatal(err)
	}
	zero, err := lookup(dir, "f", "nutrient.a")
	if err != nil || len(zero) != 2 || zero[0].Value != "5" || zero[0].State != "alternative" || len(gold(zero)) != 1 || gold(zero)[0].Value != "0" || !gold(zero)[0].Confirmed {
		t.Fatal(zero, err)
	}
	if _, err := promote(dir, t.TempDir()); err != nil {
		t.Fatal(err)
	}
	measures, err := lookup(dir, "z", "halfLife")
	if err != nil || len(measures) != 2 || measures[0].Kind != "plasma" || measures[0].CID != "42" || measures[1].Class != "publication" || measures[1].CitationID != "p2" || len(gold(measures)) != 2 {
		t.Fatal(measures, err)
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
	put("food_nutrients.jsonl", `{"food_id":"f","nutrient":"a","working":0,"snapshot":5}`)
	counts["products"] = 1

	put("products.jsonl", `{"name":"Forbidden"}`)
	write(seeds)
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
