// Prints how BuildKit reads Dockerfiles, as JSON: {path: answer}. Paths come from stdin, one a line.
package main

import (
	"bufio"
	"bytes"
	"encoding/json"
	"os"
	"strings"

	"github.com/moby/buildkit/frontend/dockerfile/instructions"
	"github.com/moby/buildkit/frontend/dockerfile/linter"
	"github.com/moby/buildkit/frontend/dockerfile/parser"
	"github.com/moby/buildkit/frontend/dockerfile/shell"
)

type answer struct {
	Error        string   `json:"error,omitempty"`
	Instructions [][]any  `json:"instructions,omitempty"` // keyword, first line, last line, heredocs
	Stages       []string `json:"stages,omitempty"`       // their names, in lower case
}

type noEnv struct{}

func (noEnv) Get(string) (string, bool) { return "", false }
func (noEnv) Keys() []string            { return nil }

func read(path string) (out answer) {
	source, err := os.ReadFile(path)
	if err != nil {
		panic(err)
	}
	result, err := parser.Parse(bytes.NewReader(source))
	if err != nil {
		return answer{Error: err.Error()}
	}
	for _, node := range result.AST.Children {
		names := []string{}
		for _, heredoc := range node.Heredocs {
			names = append(names, heredoc.Name)
		}
		out.Instructions = append(out.Instructions, []any{strings.ToUpper(node.Value), node.StartLine, node.EndLine, names})
	}
	stages, args, err := instructions.Parse(result.AST, linter.New(&linter.Config{}))
	if err != nil {
		return answer{Error: err.Error()}
	}
	if len(stages) == 0 {
		return answer{Error: "no stage"}
	}
	// Quotes in values are only checked when it builds.
	lex := shell.NewLex(result.EscapeToken)
	lex.SkipUnsetEnv = true
	check := func(text string) {
		if _, err := lex.ProcessWords(text, noEnv{}); err != nil && out.Error == "" {
			out = answer{Error: err.Error()}
		}
	}
	pairs := func(all instructions.KeyValuePairs) {
		for _, pair := range all {
			check(pair.Key)
			check(pair.Value)
		}
	}
	arg := func(command *instructions.ArgCommand) {
		for _, one := range command.Args {
			check(one.Key)
			if one.Value != nil {
				check(*one.Value)
			}
		}
	}
	for i := range args {
		arg(&args[i])
	}
	for _, stage := range stages {
		out.Stages = append(out.Stages, stage.Name)
		for _, command := range stage.Commands {
			switch c := command.(type) {
			case *instructions.EnvCommand:
				pairs(c.Env)
			case *instructions.LabelCommand:
				pairs(c.Labels)
			case *instructions.ArgCommand:
				arg(c)
			}
		}
	}
	if out.Error != "" {
		return answer{Error: out.Error}
	}
	return out
}

func main() {
	answers := map[string]answer{}
	for lines := bufio.NewScanner(os.Stdin); lines.Scan(); {
		answers[lines.Text()] = read(lines.Text())
	}
	json.NewEncoder(os.Stdout).Encode(answers)
}
