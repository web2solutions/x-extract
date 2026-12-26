package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"

	"github.com/parquet-go/parquet-go"
)

var originalTables = strings.Fields("catalog_import_runs catalog_recipe_diets catalog_recipe_items catalog_recipes diet_menus diet_pages food_aliases food_confirmations food_ingredient_scientific_names food_nutrients food_source_ids foods glossary_terms guide_articles guide_categories guide_recommendations guide_recommendation_publications guide_recommendation_sets library_exercises product_categories product_citations product_field_values product_formula_components product_import_profiles product_launch product_texts products program_days program_exercises programs published_measures published_nutrients stack_members stack_phases stacks")
var tables = append(originalTables[:len(originalTables):len(originalTables)], "nutrient_estimates", "food_index_sources")
var invalid = errors.New("incomplete or damaged catalog")

func digest(b []byte) string { return fmt.Sprintf("%x", sha256.Sum256(b)) }
func read(dir, name string) ([]byte, error) {
	p := filepath.Join(dir, name)
	fi, err := os.Lstat(p)
	if err != nil || !fi.Mode().IsRegular() {
		return nil, invalid
	}
	return os.ReadFile(p)
}

func verify(dir string) error {
	m, err := read(dir, "manifest.json")
	if err != nil || filepath.Base(dir) != digest(m) {
		return invalid
	}
	var sums map[string]string
	if json.Unmarshal(m, &sums) != nil {
		return invalid
	}
	required := []string{"silver.parquet", "quality.jsonl", "seeds.json", "complete.json"}
	inventory := tables
	// Existing, content-addressed 35-family runs remain readable.
	if _, ok := sums["food_index_sources.jsonl"]; !ok {
		inventory = originalTables
	}
	for _, name := range inventory {
		required = append(required, name+".jsonl")
	}
	if _, ok := sums["review.json"]; ok {
		required = append(required, "review.json")
	}
	if len(sums) != len(required) {
		return invalid
	}
	for _, name := range required {
		b, err := read(dir, name)
		if err != nil || digest(b) != sums[name] {
			return invalid
		}
	}
	return nil
}

type snapshot struct {
	confirmed map[[2]string]bool
	dir       string
	patterns  []string
	sums      map[string]string
	facts     []Fact
	gaps      bytes.Buffer
}

func (s *snapshot) put(name string, b []byte) error {
	if name != "silver.parquet" {
		if err := guard(b, s.patterns); err != nil {
			return fmt.Errorf("%s: %w", name, err)
		}
	}
	s.sums[name] = digest(b)
	return os.WriteFile(filepath.Join(s.dir, name), b, 0400)
}
func (s *snapshot) gap(id, field, state string) error {
	return json.NewEncoder(&s.gaps).Encode(map[string]string{"id": id, "field": field, "state": state})
}
func (s *snapshot) ingest(table string, b []byte) error {
	for line := range bytes.SplitSeq(b, []byte("\n")) {
		if len(line) == 0 {
			continue
		}
		var row map[string]json.RawMessage
		if json.Unmarshal(line, &row) != nil || row == nil {
			return invalid
		}
		str := func(k string) string { var v string; _ = json.Unmarshal(row[k], &v); return v }
		id := str("id")
		switch table {
		case "food_confirmations":
			if s.confirmed == nil {
				s.confirmed = map[[2]string]bool{}
			}
			s.confirmed[[2]string{str("food_id"), str("field")}] = true
		case "product_field_values":
			value := str("value")
			if value == "" && len(row["value"]) > 0 && row["value"][0] != '"' && string(row["value"]) != "null" {
				value = string(row["value"])
			}
			s.facts = append(s.facts, Fact{ID: str("product_id"), Field: str("field"), Kind: str("fact_kind"), Class: str("class"), CitationID: str("citation_public_id"), CID: str("citation_cid"), Source: str("source_key"), Value: value, Span: value, Locator: table + "/" + id, Confirmed: string(row["confirmed"]) == "true"})
		case "food_nutrients":
			v := string(row["snapshot"])
			if v == "null" {
				v = ""
			}
			s.facts = append(s.facts, Fact{ID: str("food_id"), Field: "nutrient." + str("nutrient"), Source: "catalog-snapshot", Locator: table + "/" + str("food_id") + "/" + str("nutrient"), Value: v, Span: v})
			if s.confirmed[[2]string{str("food_id"), str("nutrient")}] {
				value := string(row["working"])
				if value == "" || value == "null" {
					return invalid
				}
				s.facts = append(s.facts, Fact{ID: str("food_id"), Field: "nutrient." + str("nutrient"), Source: "operator", Locator: "food_confirmations/" + str("food_id") + "/" + str("nutrient"), Value: value, Span: value, Confirmed: true})
			}
		case "foods", "products":
			if id != "" && str("name") != "" && table == "products" {
				s.facts = append(s.facts, Fact{ID: id, Field: "name", Source: "catalog-snapshot", Locator: table + "/" + id, Span: str("name"), Value: str("name")})
			}
			fields := []string{"scientific_name"}
			if table == "foods" {
				fields = append(fields, "glycemic_index")
			}
			for _, k := range fields {
				v := str(k)
				if k == "glycemic_index" && string(row[k]) != "null" {
					v = string(row[k])
				}
				if v == "" {
					if err := s.gap(id, k, "empty"); err != nil {
						return err
					}
				}
			}
		}
	}
	return s.put(table+".jsonl", b)
}
func (s *snapshot) load(input string) error {
	header, files, err := validateInputs(input)
	if err != nil {
		return invalid
	}
	if err = s.put("complete.json", header.meta); err != nil {
		return err
	}
	for _, table := range tables {
		b, err := read(input, table+".jsonl")
		if err != nil {
			return err
		}
		if digest(b) != header.JSONL[table] {
			return invalid
		}
		if err = s.ingest(table, b); err != nil {
			return err
		}
	}
	seeds := header.rawSeeds
	found := false
	for _, f := range files {
		if !json.Valid([]byte(f.Raw)) {
			return invalid
		}
		if f.Name == "seed/peptide-guide.json" {
			found = true
			var guide struct{ Gaps []string }
			if json.Unmarshal([]byte(f.Raw), &guide) != nil {
				return invalid
			}
			for _, gap := range guide.Gaps {
				id, field, _ := strings.Cut(gap, ":")
				if err = s.gap(id, field, "guide"); err != nil {
					return err
				}
			}
		}
	}
	if !found || len(s.facts) == 0 {
		return invalid
	}
	return s.put("seeds.json", seeds)
}
func build(input, root string, patterns []string) (string, error) {
	if err := os.MkdirAll(root, 0700); err != nil {
		return "", err
	}
	stage, err := os.MkdirTemp(root, ".quarantine-")
	if err != nil {
		return "", err
	}
	s := snapshot{dir: stage, patterns: patterns, sums: map[string]string{}}
	if err = s.load(input); err != nil {
		return "", err
	}
	decisions, err := s.review(input)
	if err != nil {
		return "", err
	}
	rows := resolve(s.facts, decisions)
	for _, f := range rows {
		if f.State == "gap" || f.State == "conflict" {
			if err = s.gap(f.ID, f.Field, f.State); err != nil {
				return "", err
			}
		}
	}
	if err = s.put("quality.jsonl", s.gaps.Bytes()); err != nil {
		return "", err
	}
	var silver bytes.Buffer
	if err = parquet.Write(&silver, rows); err != nil {
		return "", err
	}
	if err = s.put("silver.parquet", silver.Bytes()); err != nil {
		return "", err
	}
	m, err := json.Marshal(s.sums)
	if err != nil {
		return "", err
	}
	if err = os.WriteFile(filepath.Join(stage, "manifest.json"), m, 0400); err != nil {
		return "", err
	}
	dest := filepath.Join(root, digest(m))
	if err = os.Rename(stage, dest); err != nil {
		if verify(dest) != nil {
			return "", err
		}
		if err = os.RemoveAll(stage); err != nil {
			return "", err
		}
	}
	return dest, verify(dest)
}
func lookup(dir, id, field string) ([]Fact, error) {
	return scan(dir, func(r Fact) bool { return (id == "" && field == "") || (r.ID == id && r.Field == field) })
}
func scan(dir string, accept func(Fact) bool) ([]Fact, error) {
	if err := verify(dir); err != nil {
		return nil, err
	}
	b, err := read(dir, "silver.parquet")
	if err != nil {
		return nil, err
	}
	manifest, err := read(dir, "manifest.json")
	var sums map[string]string
	if err != nil || digest(manifest) != filepath.Base(dir) || json.Unmarshal(manifest, &sums) != nil || digest(b) != sums["silver.parquet"] {
		return nil, invalid
	}
	file, err := parquet.OpenFile(bytes.NewReader(b), int64(len(b)))
	if err != nil {
		return nil, err
	}
	reader := parquet.NewGenericReader[Fact](file)
	defer reader.Close()
	batch := make([]Fact, 256)
	out := []Fact{}
	for {
		n, err := reader.Read(batch)
		for _, r := range batch[:n] {
			if accept(r) {
				out = append(out, r)
			}
		}
		if err == io.EOF {
			break
		}
		if err != nil {
			return nil, err
		}
	}
	return out, nil
}

// Delete only the ephemeral demo envelope after matching every public input.
func purge(input, dir string) error {
	if err := verify(dir); err != nil {
		return err
	}
	files := []string{"complete.json", "seeds.json"}
	for _, table := range tables {
		files = append(files, table+".jsonl")
	}
	for _, name := range files {
		a, err := read(input, name)
		if err != nil {
			return err
		}
		b, err := read(dir, name)
		if err != nil || !bytes.Equal(a, b) {
			return invalid
		}
	}
	p := filepath.Join(input, "demo.sealed")
	fi, err := os.Lstat(p)
	if os.IsNotExist(err) {
		return nil
	}
	if err != nil || !fi.Mode().IsRegular() {
		return invalid
	}
	return os.Remove(p)
}
