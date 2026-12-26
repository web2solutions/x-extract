package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"math"
	"net/http"
	"sort"
	"strings"
	"time"
	"unicode"
)

type vector map[string]float64

func terms(s string) vector {
	v := vector{}
	for _, word := range strings.FieldsFunc(strings.ToLower(s), func(r rune) bool { return !unicode.IsLetter(r) && !unicode.IsDigit(r) }) {
		v[word]++
	}
	return v
}
func (v vector) normalize(df vector, n int) {
	norm := 0.
	for w, x := range v {
		v[w] = (1 + math.Log(x)) * (1 + math.Log(float64(n+1)/(1+df[w])))
		norm += v[w] * v[w]
	}
	for w := range v {
		v[w] /= math.Sqrt(norm)
	}
}

// Rank whole fields so a high-scoring citation never hides a conflicting one.
func rank(rows []Fact, query string) [][]Fact {
	q := terms(query)
	if len(q) == 0 {
		return nil
	}
	groups := map[key][]Fact{}
	names := map[string]string{}
	for _, f := range rows {
		if f.State == "gap" {
			continue
		}
		k := key{f.ID, f.Field, f.Kind}
		groups[k] = append(groups[k], f)
		if f.Field == "name" {
			names[f.ID] += " " + f.Value
		}
	}
	type doc struct {
		k     key
		v     vector
		score float64
	}
	docs := []doc{}
	df := vector{}
	for k, g := range groups {
		text := k.kind + " " + k.field + " " + names[k.id]
		for _, f := range g {
			text += " " + f.Value
		}
		v := terms(text)
		for w := range v {
			df[w]++
		}
		docs = append(docs, doc{k: k, v: v})
	}
	q.normalize(df, len(docs))
	var matches []doc
	for _, d := range docs {
		d.v.normalize(df, len(docs))
		for w, x := range q {
			if d.v[w] == 0 {
				d.score = 0
				break
			}
			d.score += x * d.v[w]
		}
		if d.score > 0 {
			matches = append(matches, d)
		}
	}
	sort.Slice(matches, func(i, j int) bool {
		a, b := matches[i], matches[j]
		if a.score != b.score {
			return a.score > b.score
		}
		if a.k.id != b.k.id {
			return a.k.id < b.k.id
		}
		if a.k.field == b.k.field {
			return a.k.kind < b.k.kind
		}
		return a.k.field < b.k.field
	})
	var result [][]Fact
	for _, d := range matches[:min(5, len(matches))] {
		result = append(result, groups[d.k])
	}
	return result
}

func grounded(group []Fact, label string) bool {
	if len(group) == 0 {
		return false
	}
	expected := "APOIO"
	for _, f := range group {
		if f.Field != "name" || f.ID != group[0].ID || f.Source == "" || f.Value == "" || !strings.Contains(f.Span, f.Value) {
			return false
		}
		if f.Value != group[0].Value {
			expected = "CONFLITO"
		}
	}
	return expected == label
}

type Answer struct {
	Evidence []Fact
	Review   string
}

const instruction = "Classifique o nome do catálogo. Responda apenas APOIO se as fontes citam o nome exato, CONFLITO se divergem e LACUNA se não há citação."

func review(g []Fact, model string) (string, error) {
	lock, err := reserve()
	if err != nil {
		return "", err
	}
	defer lock.Close()
	sources := []string{}
	for _, f := range g {
		if f.Field != "name" || len(f.Value) > 180 || f.Locator == "" {
			return "", invalid
		}
		sources = append(sources, f.Value)
	}
	prompt, err := json.Marshal(struct {
		Name    string   `json:"nome"`
		Sources []string `json:"fontes"`
	}{g[0].Value, sources})
	if err != nil {
		return "", err
	}
	body, err := json.Marshal(map[string]any{"model": model, "stream": false, "keep_alive": 0, "options": map[string]int{"temperature": 0, "num_ctx": 512, "num_predict": 12, "num_thread": 2}, "messages": []map[string]string{{"role": "system", "content": instruction}, {"role": "user", "content": string(prompt)}}})
	if err != nil {
		return "", err
	}
	client := http.Client{Timeout: 90 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	before, err := evaluated(&client, model)
	if err != nil {
		return "", err
	}
	res, err := client.Post("http://127.0.0.1:11434/api/chat", "application/json", bytes.NewReader(body))
	if err != nil {
		return "", err
	}
	defer res.Body.Close()
	var result struct{ Message struct{ Content string } }
	if res.StatusCode != 200 || json.NewDecoder(io.LimitReader(res.Body, 8192)).Decode(&result) != nil {
		return "", errors.New("model unavailable")
	}
	after, err := evaluated(&client, model)
	if err != nil || before != after {
		return "", invalid
	}
	label := strings.TrimSpace(result.Message.Content)
	if !grounded(g, label) {
		return "", errors.New("unsupported classification")
	}
	return label, nil
}
func ask(dir, query, model string) ([]Answer, error) {
	facts, err := scan(dir, func(f Fact) bool { return !strings.HasPrefix(f.Field, "nutrient.") })
	if err != nil {
		return nil, err
	}
	answers := []Answer{}
	for _, g := range rank(facts, query) {
		a := Answer{Evidence: g}
		if model != "" && g[0].Field == "name" && len(answers) == 0 {
			a.Review, err = review(g, model)
			if err != nil {
				a.Review = "abstained"
			}
		}
		answers = append(answers, a)
	}
	return answers, nil
}
