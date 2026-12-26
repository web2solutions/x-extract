package main

import (
	"errors"
	"strings"
)

type Fact struct {
	Kind, Class, CitationID, CID                          string
	ID, Field, Value, Source, Span, Locator, State, Agent string
	Confirmed                                             bool
}
type Decision struct{ ID, Field, Kind, Class, Value, Source, Span, Agent string }
type key struct{ id, field, kind string }

func guard(data []byte, patterns []string) error {
	folded := strings.ToLower(string(data))
	valid := false
	for _, p := range patterns {
		p = strings.TrimSpace(p)
		if p == "" || strings.HasPrefix(p, "#") {
			continue
		}
		valid = true
		if strings.Contains(folded, strings.ToLower(p)) {
			return errors.New("name guard rejected artifact")
		}
	}
	if !valid {
		return errors.New("name guard required")
	}
	return nil
}

func resolve(input []Fact, decisions []Decision) []Fact {
	rows := append([]Fact(nil), input...)
	groups := map[key][]int{}
	for i, f := range rows {
		rows[i].State = "gap"
		rows[i].Agent = ""
		if f.ID == "" || f.Source == "" || f.Field == "" || strings.TrimSpace(f.Value) == "" || !strings.Contains(f.Span, f.Value) {
			continue
		}
		k := key{f.ID, f.Field, f.Kind}
		groups[k] = append(groups[k], i)
	}
	for _, indices := range groups {
		values := map[string]bool{}
		confirmed := map[string]bool{}
		picks := map[string]Decision{}
		for _, i := range indices {
			f := rows[i]
			values[f.Value] = true
			if f.Confirmed {
				confirmed[f.Value] = true
			}
			for _, d := range decisions {
				if d.Agent != "" && d.ID == f.ID && d.Kind == f.Kind && d.Class == f.Class && d.Field == f.Field && d.Value == f.Value && d.Source == f.Source && d.Span == f.Span {
					picks[d.Value] = d
				}
			}
		}
		for _, i := range indices {
			f := &rows[i]
			switch {
			case len(confirmed) > 1:
				f.State = "conflict"
			case f.Confirmed:
				f.State = "confirmed"
			case len(confirmed) == 1:
				f.State = "alternative"
			case len(values) == 1:
				f.State = "working"
			case len(picks) != 1:
				f.State = "conflict"
			case picks[f.Value].Class == f.Class && picks[f.Value].Source == f.Source && picks[f.Value].Span == f.Span:
				f.State = "agent-resolved"
				f.Agent = picks[f.Value].Agent
			default:
				f.State = "alternative"
			}
		}
	}
	return rows
}
