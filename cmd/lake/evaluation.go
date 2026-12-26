package main

import (
	"encoding/hex"
	"encoding/json"
	"io"
	"net/http"
	"os"
	"path/filepath"
)

const policy = "catalog-name-v1-exact-42"

type evaluation struct {
	Model, Digest, Policy string
	Hits, Total           int
}

func (e evaluation) valid(model, d string) bool {
	raw, err := hex.DecodeString(d)
	return err == nil && len(raw) == 32 && e.Model == model && e.Digest == d && e.Policy == policy && e.Total == 42 && e.Hits == e.Total
}
func evaluated(client *http.Client, model string) (string, error) {
	home, err := os.UserHomeDir()
	if err != nil {
		return "", err
	}
	b, err := read(filepath.Join(home, ".cache", "xcoach-lake"), "evaluation.json")
	var e evaluation
	if err != nil || json.Unmarshal(b, &e) != nil || !e.valid(model, e.Digest) {
		return "", invalid
	}
	res, err := client.Get("http://127.0.0.1:11434/api/tags")
	if err != nil {
		return "", err
	}
	defer res.Body.Close()
	var list struct {
		Models []struct{ Name, Digest string }
	}
	if res.StatusCode != 200 || json.NewDecoder(io.LimitReader(res.Body, 1<<20)).Decode(&list) != nil {
		return "", invalid
	}
	for _, m := range list.Models {
		if m.Name == model && e.valid(model, m.Digest) {
			return m.Digest, nil
		}
	}
	return "", invalid
}
