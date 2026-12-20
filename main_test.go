package main

import (
	"errors"
	"io"
	"net/http"
	"strings"
	"testing"
)

type voicesTransport func(*http.Request) (*http.Response, error)

func (f voicesTransport) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

func TestListVoicesRoundTrip(t *testing.T) {
	const body = `{"voices":[{"id":"builtin_voice_051","name":"Maki"},{"id":"custom:音声-2","name":"A\tB\r\nC"}]}`
	requests := 0
	transport := voicesTransport(func(r *http.Request) (*http.Response, error) {
		requests++
		if r.Method != "GET" || r.URL.String() != "https://aniwaffle.com/v1/voices" ||
			r.Header.Get("Authorization") != "Bearer dummy" || r.Body != nil {
			t.Fatal("unexpected voice request")
		}
		return &http.Response{StatusCode: 200, Body: io.NopCloser(strings.NewReader(body))}, nil
	})
	var out strings.Builder
	if err := listVoices(transport, "dummy", &out); err != nil || requests != 1 {
		t.Fatalf("voice request count %d, error %v", requests, err)
	}
	if out.String() != "waffle:builtin_voice_051\tMaki\nwaffle:custom:音声-2\tA B  C\n" {
		t.Fatal("expected two safe TSV rows")
	}
	for _, row := range strings.Split(strings.TrimSpace(out.String()), "\n") {
		field, _, _ := strings.Cut(row, "\t")
		u, ok := parse("SYNTH_START|0|" + field + "|こんにちは")
		if !ok || u.voice != strings.TrimPrefix(field, "waffle:") {
			t.Fatal("listed voice cannot be used in SYNTH_START")
		}
	}
}

func TestListVoicesFailsClosed(t *testing.T) {
	for _, tc := range []struct {
		key    string
		status int
		body   string
	}{
		{"", -1, ""}, {"bad\nkey", -1, ""}, {"dummy", 0, ""},
		{"dummy", 307, "private"}, {"dummy", 401, "private"},
		{"dummy", 200, `{"other":[]}`},
		{"dummy", 200, `{"voices":[{"id":"private"},{"id":"a|b"}]}`},
		{"dummy", 200, `{"voices":[{"id":"a\nb"}]}`},
		{"dummy", 200, `{"voices":[]} private`},
	} {
		var out strings.Builder
		calls := 0
		err := listVoices(voicesTransport(func(*http.Request) (*http.Response, error) {
			calls++
			if tc.status <= 0 {
				return nil, errors.New("private transport details")
			}
			return &http.Response{
				StatusCode: tc.status, Header: http.Header{"Location": {"https://example.invalid/private"}},
				Body: io.NopCloser(strings.NewReader(tc.body)),
			}, nil
		}), tc.key, &out)
		if err == nil || out.Len() != 0 || strings.Contains(err.Error(), "private") ||
			calls > 1 || (tc.status == -1) != (calls == 0) {
			t.Errorf("unexpected output or request count for status %d", tc.status)
		}
	}
}
