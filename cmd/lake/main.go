package main

import (
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"runtime"
	"runtime/debug"
	"strings"
)

func run(args []string) error {
	if len(args) == 3 && args[0] == "purge-demo" {
		return purge(args[1], args[2])
	}
	if len(args) == 2 && args[0] == "collect" {
		return collect(args[1])
	}
	if len(args) == 3 && args[0] == "promote" {
		path, err := promote(args[1], args[2])
		if err == nil {
			fmt.Println(path)
		}
		return err
	}
	if len(args) == 2 && args[0] == "restore" {
		return restore(args[1])
	}
	if len(args) == 3 && (args[0] == "ask" || args[0] == "search") {
		model := ""
		if args[0] == "ask" {
			model = "xcoach-review:034-v2"
		}
		a, err := ask(args[1], args[2], model)
		if err != nil {
			return err
		}
		return json.NewEncoder(os.Stdout).Encode(a)
	}
	if len(args) == 4 {
		switch args[0] {
		case "build":
			b, err := os.ReadFile(args[3])
			if err != nil {
				return err
			}
			path, err := build(args[1], args[2], strings.Split(string(b), "\n"))
			if err == nil {
				fmt.Println(path)
			}
			return err
		case "lookup":
			rows, err := lookup(args[1], args[2], args[3])
			if err != nil {
				return err
			}
			return json.NewEncoder(os.Stdout).Encode(rows)
		}
	}
	if len(args) == 2 && args[0] == "verify" {
		return verify(args[1])
	}
	return errors.New("lake build EXPORT ROOT GUARD | promote RUN ROOT | restore RELEASE | search RUN QUERY | ask RUN QUERY | collect GUARD | purge-demo EXPORT RUN | verify RUN | lookup RUN PRODUCT_ID FIELD")
}
func main() {
	runtime.GOMAXPROCS(min(runtime.GOMAXPROCS(0), 2))
	debug.SetMemoryLimit(384 << 20)
	if err := run(os.Args[1:]); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
