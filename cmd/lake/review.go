package main

import (
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
)

type claim struct {
	Locator, Field, Kind, Value string
	Identity                    chem
}
type bundle struct {
	Registry  map[string]chem
	Evidence  []evidence
	Claims    []claim
	Decisions []Decision
}

func (b bundle) apply(s *snapshot) {
	present := map[string]bool{}
	for _, f := range s.facts {
		if f.Field == "name" {
			present[f.ID] = true
		}
	}
	for _, c := range b.Claims {
		var ids []string
		for id, chemistry := range b.Registry {
			if present[id] && chemistry.same(c.Identity) {
				ids = append(ids, id)
			}
		}
		if len(ids) != 1 {
			_ = s.gap(c.Locator, c.Field, "uncertain")
			continue
		}
		found := false
		for _, e := range b.Evidence {
			if c.Locator == "" || e.Locator != c.Locator || !opaque.MatchString(e.Source) || !opaque.MatchString(e.Class) || !span(e.Span, c.Value) {
				continue
			}
			s.facts = append(s.facts, Fact{ID: ids[0], Field: c.Field, Kind: c.Kind, Class: e.Class, Value: c.Value, Span: e.Span, Source: e.Source, Locator: e.Locator})
			found = true
		}
		if !found {
			_ = s.gap(ids[0], c.Field, "unsubstantiated")
		}
	}
}

func (s *snapshot) review(input string) ([]Decision, error) {
	if _, err := os.Lstat(filepath.Join(input, "review.json")); errors.Is(err, os.ErrNotExist) {
		return nil, nil
	}
	data, err := read(input, "review.json")
	var b bundle
	if err != nil || json.Unmarshal(data, &b) != nil {
		return nil, invalid
	}
	data, err = json.Marshal(b)
	if err != nil {
		return nil, err
	}
	if err = s.put("review.json", data); err != nil {
		return nil, err
	}
	b.apply(s)
	return b.Decisions, nil
}
