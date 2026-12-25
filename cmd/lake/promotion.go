package main

import (
	"bytes"
	"encoding/json"
	"github.com/parquet-go/parquet-go"
	"os"
	"path/filepath"
	"regexp"
)

func gold(rows []Fact) []Fact {
	out := []Fact{}
	for _, r := range rows {
		switch r.State {
		case "confirmed", "working", "agent-resolved":
			out = append(out, r)
		}
	}
	return out
}

type release struct {
	Snapshot string
	Gold     string
	Files    map[string]string
}

var seedName = regexp.MustCompile("^(seed|tools/seed/data|packages/adapters/data)/[a-zA-Z0-9_-]+[.]json$")

func promote(dir, root string) (string, error) {
	rows, err := lookup(dir, "", "")
	if err != nil {
		return "", err
	}
	seeds, err := read(dir, "seeds.json")
	if err != nil || verify(dir) != nil {
		return "", invalid
	}
	var files []struct{ Name, Raw string }
	if json.Unmarshal(seeds, &files) != nil || len(files) == 0 {
		return "", invalid
	}
	if err = os.MkdirAll(root, 0700); err != nil {
		return "", err
	}
	tmp, err := os.MkdirTemp(root, ".quarantine-")
	if err != nil {
		return "", err
	}
	var b bytes.Buffer
	if err = parquet.Write(&b, gold(rows)); err != nil {
		return "", err
	}
	if err = os.WriteFile(filepath.Join(tmp, "gold.parquet"), b.Bytes(), 0400); err != nil {
		return "", err
	}
	r := release{filepath.Base(dir), digest(b.Bytes()), map[string]string{}}
	for _, file := range files {
		if !seedName.MatchString(file.Name) || r.Files[file.Name] != "" || !json.Valid([]byte(file.Raw)) {
			return "", invalid
		}
		p := filepath.Join(tmp, file.Name)
		if err = os.MkdirAll(filepath.Dir(p), 0700); err != nil {
			return "", err
		}
		if err = os.WriteFile(p, []byte(file.Raw), 0400); err != nil {
			return "", err
		}
		r.Files[file.Name] = digest([]byte(file.Raw))
	}
	m, err := json.MarshalIndent(r, "", "  ")
	if err != nil {
		return "", err
	}
	m = append(m, '\n')
	if err = os.WriteFile(filepath.Join(tmp, "promotion.json"), m, 0400); err != nil {
		return "", err
	}
	dest := filepath.Join(root, digest(m))
	if err = os.Rename(tmp, dest); err != nil {
		if restore(dest) != nil {
			return "", err
		}
		if err = os.RemoveAll(tmp); err != nil {
			return "", err
		}
	}
	return dest, restore(dest)
}

func restore(dir string) error {
	m, err := read(dir, "promotion.json")
	var r release
	if err != nil || digest(m) != filepath.Base(dir) || json.Unmarshal(m, &r) != nil || len(r.Files) == 0 {
		return invalid
	}
	g, err := read(dir, "gold.parquet")
	if err != nil || digest(g) != r.Gold {
		return invalid
	}
	if _, err = parquet.Read[Fact](bytes.NewReader(g), int64(len(g))); err != nil {
		return err
	}
	for name, sum := range r.Files {
		if !seedName.MatchString(name) {
			return invalid
		}
		data, err := read(dir, name)
		if err != nil || digest(data) != sum {
			return invalid
		}
	}
	return nil
}
