package main

import (
	"bytes"
	"encoding/json"
	"slices"
	"strings"
)

// 034/AC-002.1. An export cannot redefine its own required families.
var requiredSeeds = strings.Fields(`packages/adapters/data/exercises.json
packages/adapters/data/food-corrections.json
packages/adapters/data/keto-food-sources.json
packages/adapters/data/sourced-nutrient-fills-2.json
packages/adapters/data/sourced-nutrient-fills-3.json
packages/adapters/data/sourced-nutrient-fills.json
packages/adapters/data/sr-legacy-empty-fills.json
seed/glossary-import.json
seed/lake-derivations.json
seed/offered-vial-mg.json
seed/peptide-guide-insights.json
seed/peptide-guide.json
seed/sarms-supplies.json
seed/stacks.json
tools/seed/data/change-set.json
tools/seed/data/compounds.json
tools/seed/data/demo-programs.json
tools/seed/data/diet-menus.json
tools/seed/data/diet-recipes.json
tools/seed/data/diets.json
tools/seed/data/foods.json
tools/seed/data/glycemic-indices.json
tools/seed/data/ingredient-names.json
tools/seed/data/keto-foods.json
tools/seed/data/pharmacopoeia-items.json
tools/seed/data/scientific-names.json
tools/seed/data/supplement-names.json`)

type seedInput struct{ Name, Raw string }
type inventory struct {
	meta, rawSeeds []byte
	Version        int
	Tables         []string
	Counts         map[string]int
	JSONL, Seeds   map[string]string
}

func validateInputs(dir string) (inventory, []seedInput, error) {
	var h inventory
	var files []seedInput
	fail := func() (inventory, []seedInput, error) { return inventory{}, nil, invalid }
	data, err := read(dir, "complete.json")
	if err != nil || json.Unmarshal(data, &h) != nil || h.Version != 1 || !slices.Equal(h.Tables, tables) || len(h.Counts) != len(tables) || len(h.JSONL) != len(tables) || len(h.Seeds) != len(requiredSeeds) {
		return fail()
	}
	seeds, err := read(dir, "seeds.json")
	if err != nil || json.Unmarshal(seeds, &files) != nil || len(files) != len(requiredSeeds) {
		return fail()
	}
	seen := map[string]bool{}
	for _, f := range files {
		if seen[f.Name] || !slices.Contains(requiredSeeds, f.Name) || h.Seeds[f.Name] != digest([]byte(f.Raw)) || !json.Valid([]byte(f.Raw)) {
			return fail()
		}
		seen[f.Name] = true
	}
	for _, table := range tables {
		b, err := read(dir, table+".jsonl")
		count, ok := h.Counts[table]
		if err != nil || !ok || digest(b) != h.JSONL[table] {
			return fail()
		}
		if len(b) > 0 {
			for line := range bytes.SplitSeq(b, []byte("\n")) {
				if len(line) == 0 || line[0] != '{' || !json.Valid(line) {
					return fail()
				}
				count--
			}
		}
		if count != 0 {
			return fail()
		}
	}
	h.meta, h.rawSeeds = data, seeds
	return h, files, nil
}
