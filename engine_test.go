package main

import (
	"bytes"
	"context"
	"errors"
	"os"
	"strings"
	"testing"
	"time"
)

const startLine = "SYNTH_START|0|waffle:custom:声-2|こんにちは"

type messages chan string

func (m messages) Write(p []byte) (int, error) {
	m <- strings.TrimSuffix(string(p), "\n")
	return len(p), nil
}

func (m messages) want(t *testing.T, prefix string) string {
	t.Helper()
	select {
	case line := <-m:
		if line != prefix && !(strings.HasSuffix(prefix, "|") && strings.HasPrefix(line, prefix)) {
			t.Fatalf("expected %q, got %q", prefix, line)
		}
		return strings.TrimPrefix(line, prefix)
	case <-time.After(10 * time.Second):
		t.Fatalf("timed out awaiting %q", prefix)
		return ""
	}
}

func startEngine(t *testing.T, e engine) (chan<- string, messages) {
	t.Helper()
	in, out := make(chan string), make(messages, 16)
	done := make(chan error, 1)
	var trace strings.Builder
	e.out, e.trace = out, &trace
	go func() { done <- e.run(in) }()
	t.Cleanup(func() {
		close(in)
		if err := <-done; err != nil || len(out) != 0 {
			t.Errorf("engine left %d unexpected messages, error %v", len(out), err)
		}
		if strings.Contains(trace.String(), "private") || strings.Contains(trace.String(), "こんにちは") {
			t.Error("sensitive data in trace")
		}
	})
	return in, out
}

func TestPlayback(t *testing.T) {
	for _, mode := range []string{"complete", "cancel"} {
		t.Run(mode, func(t *testing.T) {
			clip := waveFile(monoFormat(16000), wavChunk("data", []byte{1, 0}))
			in, out := startEngine(t, engine{key: "private", speech: func(_ context.Context, key, voice, text string) ([]byte, error) {
				if key != "private" || voice != "custom:声-2" || text != "こんにちは" {
					t.Error("incorrect mapping from SYNTH_START")
				}
				return clip, nil
			}})
			in <- "SYNTH_STOP|0"
			in <- "SYNTH_START|0|another:engine|ignored"
			in <- startLine
			path := out.want(t, "SPEAK_START|0|")
			in <- "SPEAK_EVENT_STOP|0"
			in <- "SOUND_EVENT_START|__speak__1"
			in <- "SYNTH_STOP|1"
			in <- "SPEAK_EVENT_START|0"
			in <- "SOUND_EVENT_START|__speak__0"
			out.want(t, "SYNTH_EVENT_START|0")
			in <- "SOUND_EVENT_START|__speak__0"
			first, last := "SPEAK_EVENT_STOP|0", "SOUND_EVENT_STOP|__speak__0"
			if mode == "cancel" {
				in <- "SYNTH_STOP|0"
				out.want(t, "SPEAK_STOP|0")
				in <- "SYNTH_STOP|0"
				first, last = last, first
			}
			in <- first
			in <- "SYNTH_START|0|waffle:|invalid"
			out.want(t, "WAFFLE_ERROR|0|invalid_input")
			in <- "SYNTH_START|1|waffle:another|busy"
			out.want(t, "WAFFLE_ERROR|1|busy")

			if b, err := os.ReadFile(path); err != nil || !bytes.Equal(b, clip) {
				t.Fatal("the original WAV must survive until both stop events")
			}
			in <- last
			out.want(t, "SYNTH_EVENT_STOP|0")
			in <- "BARRIER" // An unbuffered send resumes only after turn cleanup.
			if _, err := os.Stat(path); !errors.Is(err, os.ErrNotExist) {
				t.Fatal("clip was not removed")
			}
		})
	}
}

func TestStopDuringRequest(t *testing.T) {
	ready := make(chan context.Context, 1)
	in, out := startEngine(t, engine{key: "private", speech: func(ctx context.Context, _, _, _ string) ([]byte, error) {
		ready <- ctx
		<-ctx.Done()
		return nil, ctx.Err()
	}})
	for _, stop := range []string{"SYNTH_STOP|0", "MODEL_EVENT_DELETE|0"} {
		in <- startLine
		ctx := <-ready
		in <- stop
		out.want(t, "SYNTH_EVENT_STOP|0")
		if ctx.Err() != context.Canceled {
			t.Fatal("speech request not canceled")
		}
	}
}

func TestPlaybackTimeout(t *testing.T) {
	in, out := startEngine(t, engine{key: "private", speech: func(_ context.Context, _, voice, _ string) ([]byte, error) {
		if voice == "next" {
			return nil, errors.New("HTTP 429")
		}
		return waveFile(monoFormat(16000), wavChunk("data", []byte{1, 0})), nil
	}})
	in <- startLine
	path := out.want(t, "SPEAK_START|0|")
	in <- "SYNTH_START|0|waffle:next|次の台詞"
	out.want(t, "SPEAK_STOP|0")
	// The host never acknowledges this stop.
	out.want(t, "SPEAK_STOP|0")
	out.want(t, "WAFFLE_ERROR|0|timeout")
	out.want(t, "SYNTH_EVENT_STOP|0")
	out.want(t, "WAFFLE_ERROR|0|http_429") // The pending request was retained.
	if _, err := os.Stat(path); !errors.Is(err, os.ErrNotExist) {
		t.Fatal("clip leaked on timeout")
	}
}

func TestInputAndSpeechErrors(t *testing.T) {
	for _, tc := range []struct {
		key, line, reason string
		err               error
	}{
		{"", startLine, "missing_api_key", nil},
		{"private", "SYNTH_START|0|waffle:|text", "invalid_input", nil},
		{"private", startLine + "|extra", "invalid_input", nil},
		{"private", startLine, "http_429", errors.New("HTTP 429")},
		{"private", startLine, "synthesis_failed", errors.New("private speech error")},
		{"private", startLine, "invalid_audio", nil},
	} {
		in, out := startEngine(t, engine{key: tc.key, speech: func(context.Context, string, string, string) ([]byte, error) {
			if tc.reason == "missing_api_key" || tc.reason == "invalid_input" {
				t.Error("unexpected synthesis")
			}
			return nil, tc.err
		}})
		in <- tc.line
		out.want(t, "WAFFLE_ERROR|0|"+tc.reason)
	}
}
