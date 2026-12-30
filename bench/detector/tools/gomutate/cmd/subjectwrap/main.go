// subjectwrap adapts the AXIOM JSON subject protocol to a CLI program for the
// detector measurement bench. It is a development-only helper outside Blood.
//
// Usage: subjectwrap [--timeout SECONDS] <subject-binary>
// Reads one strict JSON object {"args": "...", "stdin": "..."} or
// {"payload": "<JSON string of the previous object>"} from stdin.
// Writes one JSON object with exit code, stdout/stderr (bounded), their full
// SHA-256 hashes and truncation flag.
//
// Timeouts and spawn failures deliberately emit no JSON payload and exit
// non-zero (124/127): an unusable attempt must never look like a comparable
// value (invariant I02). Protocol errors exit 2.
package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"hash"
	"io"
	"math"
	"os"
	"os/exec"
	"strconv"
	"strings"
	"syscall"
	"time"
)

const maxOutputBytes = 200000

type wrapperOutput struct {
	Exit         int    `json:"exit"`
	Stdout       string `json:"stdout"`
	Stderr       string `json:"stderr"`
	StdoutSHA256 string `json:"stdout_sha256"`
	StderrSHA256 string `json:"stderr_sha256"`
	Truncated    bool   `json:"truncated"`
}

func fail(code int, format string, args ...any) {
	fmt.Fprintf(os.Stderr, format+"\n", args...)
	os.Exit(code)
}

func splitArgs(s string) ([]string, error) {
	var out []string
	var cur strings.Builder
	inToken := false
	var quote byte
	for i := 0; i < len(s); i++ {
		c := s[i]
		if quote == '\'' {
			if c == '\'' {
				quote = 0
			} else {
				cur.WriteByte(c)
			}
			continue
		}
		if quote == '"' {
			if c == '"' {
				quote = 0
			} else if c == '\\' && i+1 < len(s) {
				next := s[i+1]
				if next == '"' || next == '\\' || next == '$' || next == '`' || next == '\n' {
					i++
					if s[i] != '\n' {
						cur.WriteByte(s[i])
					}
				} else {
					cur.WriteByte(c)
				}
			} else {
				cur.WriteByte(c)
			}
			continue
		}
		switch c {
		case ' ', '\t', '\r', '\n':
			if inToken {
				out = append(out, cur.String())
				cur.Reset()
				inToken = false
			}
		case '\'':
			quote = '\''
			inToken = true
		case '"':
			quote = '"'
			inToken = true
		case '\\':
			if i+1 >= len(s) {
				return nil, errors.New("dangling backslash")
			}
			i++
			cur.WriteByte(s[i])
			inToken = true
		default:
			cur.WriteByte(c)
			inToken = true
		}
	}
	if quote != 0 {
		return nil, errors.New("unterminated quote")
	}
	if inToken {
		out = append(out, cur.String())
	}
	return out, nil
}

type capture struct {
	head  bytes.Buffer
	hash  hash.Hash
	total int64
}

func newCapture() *capture {
	return &capture{hash: sha256.New()}
}

func (c *capture) Write(p []byte) (int, error) {
	c.hash.Write(p)
	c.total += int64(len(p))
	if room := maxOutputBytes - c.head.Len(); room > 0 {
		if len(p) <= room {
			c.head.Write(p)
		} else {
			c.head.Write(p[:room])
		}
	}
	return len(p), nil
}

func (c *capture) result() (string, string, bool) {
	text := strings.ToValidUTF8(c.head.String(), "\uFFFD")
	return text, hex.EncodeToString(c.hash.Sum(nil)), c.total > int64(maxOutputBytes)
}

func main() {
	parseTimeout := func(raw string) (float64, bool) {
		parsed, err := strconv.ParseFloat(raw, 64)
		if err != nil || math.IsNaN(parsed) || math.IsInf(parsed, 0) || parsed <= 0 {
			return 0, false
		}
		return parsed, true
	}
	argv := os.Args[1:]
	timeoutSec := 2.0
	if v := os.Getenv("AXIOM_BENCH_TIMEOUT"); v != "" {
		parsed, ok := parseTimeout(v)
		if !ok {
			fail(2, "wrapper: invalid timeout")
		}
		timeoutSec = parsed
	}
	if len(argv) >= 1 && argv[0] == "--timeout" {
		if len(argv) < 2 {
			fail(2, "wrapper: invalid timeout")
		}
		parsed, ok := parseTimeout(argv[1])
		if !ok {
			fail(2, "wrapper: invalid timeout")
		}
		timeoutSec = parsed
		argv = argv[2:]
	}
	if len(argv) < 1 {
		fail(2, "wrapper: missing subject binary")
	}
	binary := argv[0]

	rawIn, err := io.ReadAll(os.Stdin)
	if err != nil {
		fail(2, "wrapper: bad input: %v", err)
	}
	var top map[string]json.RawMessage
	if err := json.Unmarshal(rawIn, &top); err != nil || top == nil {
		fail(2, "wrapper: bad input: input must be a JSON object")
	}
	if payloadRaw, ok := top["payload"]; ok {
		var payload string
		if err := json.Unmarshal(payloadRaw, &payload); err != nil {
			fail(2, "wrapper: bad input: payload must decode to a JSON object")
		}
		var inner map[string]json.RawMessage
		if err := json.Unmarshal([]byte(payload), &inner); err != nil || inner == nil {
			fail(2, "wrapper: bad input: payload must decode to a JSON object")
		}
		top = inner
	}
	rawArgs := ""
	if v, ok := top["args"]; ok {
		var parsed *string
		if err := json.Unmarshal(v, &parsed); err != nil || parsed == nil {
			fail(2, "wrapper: bad input: args/stdin must be strings")
		}
		rawArgs = *parsed
	}
	rawStdin := ""
	if v, ok := top["stdin"]; ok {
		var parsed *string
		if err := json.Unmarshal(v, &parsed); err != nil || parsed == nil {
			fail(2, "wrapper: bad input: args/stdin must be strings")
		}
		rawStdin = *parsed
	}
	args, err := splitArgs(rawArgs)
	if err != nil {
		fail(2, "wrapper: bad input: invalid args: %v", err)
	}

	sandboxRoot := os.Getenv("AXIOM_BENCH_SANDBOX")
	if sandboxRoot == "" {
		sandboxRoot = "."
	}
	callDir, err := os.MkdirTemp(sandboxRoot, "axiom-call-")
	if err != nil {
		fail(127, "wrapper: cannot create attempt directory: %v", err)
	}
	defer os.RemoveAll(callDir)

	cmd := exec.Command(binary, args...)
	cmd.Dir = callDir
	cmd.Env = []string{"NO_COLOR=1", "LC_ALL=C.UTF-8", "TZ=UTC"}
	cmd.Stdin = bytes.NewReader([]byte(rawStdin))
	outCap := newCapture()
	errCap := newCapture()
	cmd.Stdout = outCap
	cmd.Stderr = errCap
	cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}

	if err := cmd.Start(); err != nil {
		_ = os.RemoveAll(callDir)
		fail(127, "wrapper: spawn failed: %v", err)
	}
	done := make(chan error, 1)
	go func() { done <- cmd.Wait() }()
	timer := time.NewTimer(time.Duration(timeoutSec * float64(time.Second)))
	defer timer.Stop()
	select {
	case waitErr := <-done:
		_ = waitErr // exit code is read from ProcessState below
	case <-timer.C:
		if cmd.Process != nil {
			_ = syscall.Kill(-cmd.Process.Pid, syscall.SIGKILL)
		}
		select {
		case <-done:
		case <-time.After(5 * time.Second):
		}
		_ = os.RemoveAll(callDir)
		fail(124, "wrapper: timeout")
	}
	exitCode := 0
	if cmd.ProcessState != nil {
		if ws, ok := cmd.ProcessState.Sys().(syscall.WaitStatus); ok {
			if ws.Signaled() {
				exitCode = -int(ws.Signal())
			} else {
				exitCode = ws.ExitStatus()
			}
		} else {
			exitCode = cmd.ProcessState.ExitCode()
		}
	}
	stdout, outHash, outTrunc := outCap.result()
	stderr, errHash, errTrunc := errCap.result()
	result := wrapperOutput{
		Exit:         exitCode,
		Stdout:       stdout,
		Stderr:       stderr,
		StdoutSHA256: outHash,
		StderrSHA256: errHash,
		Truncated:    outTrunc || errTrunc,
	}
	enc := json.NewEncoder(os.Stdout)
	enc.SetEscapeHTML(false)
	if err := enc.Encode(result); err != nil {
		_ = os.RemoveAll(callDir)
		fail(127, "wrapper: output encoding failed: %v", err)
	}
}
