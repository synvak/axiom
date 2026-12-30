// gomutate emits deterministic source-level mutation candidates for Go files.
// It is a development-only benchmark helper, outside the Blood product core.
package main

import (
	"encoding/json"
	"fmt"
	"go/ast"
	"go/parser"
	"go/token"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
)

type Candidate struct {
	Index int    `json:"index"`
	File  string `json:"file"`
	Start int    `json:"start"`
	End   int    `json:"end"`
	Old   string `json:"old"`
	New   string `json:"new"`
	Kind  string `json:"kind"`
	Line  int    `json:"line"`
}

func main() {
	if len(os.Args) != 2 {
		fmt.Fprintln(os.Stderr, "usage: gomutate <repo-root>")
		os.Exit(2)
	}
	root := os.Args[1]
	var files []string
	err := filepath.Walk(root, func(path string, info os.FileInfo, err error) error {
		if err != nil {
			return err
		}
		if info.IsDir() {
			name := info.Name()
			if name == ".git" || name == "vendor" || name == "target" || name == "testdata" || name == "_benchmarks" {
				return filepath.SkipDir
			}
			if path != root {
				if _, err := os.Stat(filepath.Join(path, "go.mod")); err == nil {
					return filepath.SkipDir
				}
			}
			return nil
		}
		if strings.HasSuffix(path, ".go") && !strings.HasSuffix(path, "_test.go") {
			files = append(files, path)
		}
		return nil
	})
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	sort.Strings(files)
	var out []Candidate
	idx := 0
	seen := map[string]bool{}
	add := func(fname string, fset *token.FileSet, pos token.Pos, start, end int, old, new, kind string) {
		if old == new || start < 0 || end <= start {
			return
		}
		line := fset.Position(pos).Line
		rel, _ := filepath.Rel(root, fname)
		key := fmt.Sprintf("%s:%d:%d:%s", rel, start, end, new)
		if seen[key] {
			return
		}
		seen[key] = true
		out = append(out, Candidate{Index: idx, File: rel, Start: start, End: end, Old: old, New: new, Kind: kind, Line: line})
		idx++
	}
	reps := map[token.Token]token.Token{
		token.EQL: token.NEQ, token.NEQ: token.EQL,
		token.LSS: token.LEQ, token.LEQ: token.LSS,
		token.GTR: token.GEQ, token.GEQ: token.GTR,
		token.LAND: token.LOR, token.LOR: token.LAND,
		token.ADD: token.SUB, token.SUB: token.ADD,
		token.REM: token.QUO, token.MUL: token.QUO,
	}
	for _, fname := range files {
		srcBytes, err := os.ReadFile(fname)
		if err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		fset := token.NewFileSet()
		file, err := parser.ParseFile(fset, fname, srcBytes, 0)
		if err != nil {
			fmt.Fprintln(os.Stderr, "parse", fname, err)
			os.Exit(1)
		}
		ast.Inspect(file, func(n ast.Node) bool {
			switch x := n.(type) {
			case *ast.BinaryExpr:
				start := fset.Position(x.OpPos).Offset
				old := x.Op.String()
				if r, ok := reps[x.Op]; ok && r.String() != old {
					add(fname, fset, x.OpPos, start, start+len(old), old, r.String(), "binop:"+old+"->"+r.String())
				}
			case *ast.UnaryExpr:
				if x.Op == token.NOT {
					start := fset.Position(x.OpPos).Offset
					add(fname, fset, x.OpPos, start, start+1, "!", "", "unary:drop-not")
				}
			case *ast.BasicLit:
				start := fset.Position(x.Pos()).Offset
				end := fset.Position(x.End()).Offset
				old := string(srcBytes[start:end])
				switch x.Kind {
				case token.INT:
					if v, err := strconv.ParseInt(old, 0, 64); err == nil {
						for _, rep := range []string{strconv.FormatInt(v+1, 10), strconv.FormatInt(v-1, 10), "0", "1"} {
							if rep != old {
								add(fname, fset, x.Pos(), start, end, old, rep, "int")
							}
						}
					}
				case token.STRING:
					if len(old) >= 2 && strings.HasPrefix(old, "`") {
						inner := old[1 : len(old)-1]
						add(fname, fset, x.Pos(), start, end, old, "`"+inner+"x`", "string-add")
					} else if strings.HasPrefix(old, "\"") && len(old) >= 2 {
						inner := strings.TrimSuffix(strings.TrimPrefix(old, "\""), "\"")
						add(fname, fset, x.Pos(), start, end, old, "\""+inner+"x\"", "string-add")
					}
				}
			case *ast.Ident:
				start := fset.Position(x.Pos()).Offset
				end := fset.Position(x.End()).Offset
				if x.Name == "true" {
					add(fname, fset, x.Pos(), start, end, "true", "false", "bool")
				}
				if x.Name == "false" {
					add(fname, fset, x.Pos(), start, end, "false", "true", "bool")
				}
			case *ast.IncDecStmt:
				start := fset.Position(x.TokPos).Offset
				old := x.Tok.String()
				rep := "++"
				if old == "++" {
					rep = "--"
				}
				add(fname, fset, x.TokPos, start, start+len(old), old, rep, "incdec")
			case *ast.AssignStmt:
				start := fset.Position(x.TokPos).Offset
				old := x.Tok.String()
				assignReps := map[string]string{"+=": "-=", "-=": "+=", "*=": "/="}
				if r, ok := assignReps[old]; ok {
					add(fname, fset, x.TokPos, start, start+len(old), old, r, "assign:"+old)
				}
			}
			return true
		})
	}
	enc := json.NewEncoder(os.Stdout)
	enc.SetIndent("", " ")
	if err := enc.Encode(out); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
