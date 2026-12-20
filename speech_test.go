package main

import (
	"bytes"
	"context"
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"reflect"
	"strings"
	"testing"
	"testing/iotest"
	"time"
)

// No network, credentials or recordings are required by these tests.
type speechTransport func(*http.Request) (*http.Response, error)

func (f speechTransport) RoundTrip(r *http.Request) (*http.Response, error) {
	defer r.Body.Close()
	return f(r)
}

func wavChunk(tag string, data []byte) []byte {
	b := make([]byte, 8+len(data)+len(data)%2)
	copy(b, tag)
	binary.LittleEndian.PutUint32(b[4:], uint32(len(data)))
	copy(b[8:], data)
	return b
}

func waveFile(chunks ...[]byte) []byte {
	b := []byte("RIFF....WAVE")
	for _, chunk := range chunks {
		b = append(b, chunk...)
	}
	binary.LittleEndian.PutUint32(b[4:], uint32(len(b)-8))
	return b
}

func monoFormat(rate uint32) []byte {
	b := []byte{1, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 0, 16, 0}
	binary.LittleEndian.PutUint32(b[4:], rate)
	binary.LittleEndian.PutUint32(b[8:], rate*2)
	return wavChunk("fmt ", b)
}

func TestSpeechRequest(t *testing.T) {
	input := "こんにちは、聞こえますか？"
	audio := waveFile(monoFormat(48000), wavChunk("JUNK", []byte("abc")),
		wavChunk("data", []byte{10, 0, 1, 0}), wavChunk("LIST", []byte("INFO")))
	for _, voice := range []string{"builtin_voice_051", "custom-voice-1", "アカウントの声"} {
		calls := 0
		transport := speechTransport(func(r *http.Request) (*http.Response, error) {
			calls++
			if r.Method != "POST" || r.URL.String() != "https://aniwaffle.com/v1/audio/speech" ||
				r.Header.Get("Authorization") != "Bearer dummy" ||
				r.Header.Get("Content-Type") != "application/json" || r.Header.Get("Accept") != "audio/wav" ||
				r.Header.Get("Proxy-Authorization") != "" || r.GetBody != nil {
				t.Fatal("invalid request contract")
			}
			if deadline, ok := r.Context().Deadline(); !ok || time.Until(deadline) > time.Minute {
				t.Fatal("missing request deadline")
			}
			want := map[string]string{
				"model": "waffle:0.1-preview", "voice": voice, "input": input, "response_format": "wav",
			}
			var got map[string]string
			if err := json.NewDecoder(r.Body).Decode(&got); err != nil || !reflect.DeepEqual(got, want) {
				t.Fatal("incorrect JSON payload")
			}
			return &http.Response{StatusCode: 200, Body: io.NopCloser(bytes.NewReader(audio))}, nil
		})
		got, err := requestSpeech(context.Background(), transport, "dummy", voice, input)
		if err != nil || calls != 1 || !bytes.Equal(got, audio) {
			t.Fatalf("expected one request returning the original WAV, got %d calls and %v", calls, err)
		}
	}
}

func TestSpeechRejectsInvalidInputsBeforeRequest(t *testing.T) {
	transport := speechTransport(func(*http.Request) (*http.Response, error) {
		t.Fatal("unexpected request")
		return nil, nil
	})
	for _, args := range [][3]string{
		{"", "id", "text"}, {"bad\r\nkey", "id", "text"}, {"key", "  ", "text"},
		{"key", "a|b", "text"}, {"key", "a\tb", "text"}, {"key", "bad\xff", "text"},
		{"key", "id", "　"}, {"key", "id", "bad\xff"},
	} {
		if _, err := requestSpeech(context.Background(), transport, args[0], args[1], args[2]); err == nil {
			t.Fatal("accepted invalid input")
		}
	}
}

func TestSpeechDoesNotRetryRedirectOrDiscloseDetails(t *testing.T) {
	for _, code := range []int{0, 200, 301, 302, 307, 308, 401, 429, 500} {
		calls := 0
		transport := speechTransport(func(*http.Request) (*http.Response, error) {
			calls++
			if code == 0 {
				return nil, errors.New("private transport error")
			}
			return &http.Response{
				StatusCode: code,
				Header:     http.Header{"Location": {"https://example.invalid/private"}},
				Body:       io.NopCloser(strings.NewReader("private response")),
			}, nil
		})
		data, err := requestSpeech(context.Background(), transport, "private-key", "private-voice", "private input")
		if data != nil || calls != 1 || err == nil || strings.Contains(err.Error(), "private") {
			t.Fatalf("unsafe or repeated request for case %d", code)
		}
		if code >= 300 && err.Error() != fmt.Sprintf("HTTP %d", code) {
			t.Fatalf("expected status only for HTTP %d", code)
		}
	}
}

func TestSpeechResponseLimits(t *testing.T) {
	for _, size := range []int64{maxWAVBytes + 1, -1} {
		transport := speechTransport(func(*http.Request) (*http.Response, error) {
			return &http.Response{
				StatusCode:    200,
				ContentLength: size,
				Body:          io.NopCloser(iotest.ErrReader(errors.New("private read failure"))),
			}, nil
		})
		data, err := requestSpeech(context.Background(), transport, "dummy", "id", "test")
		if err == nil || data != nil || strings.Contains(err.Error(), "private") {
			t.Fatal("invalid response must fail without disclosing read errors")
		}
		if size > maxWAVBytes && !strings.Contains(err.Error(), "64 MiB") {
			t.Fatal("oversized response should fail before reading")
		}
	}
}

func TestSpeechCancellation(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	transport := speechTransport(func(r *http.Request) (*http.Response, error) {
		cancel()
		return nil, r.Context().Err()
	})
	if _, err := requestSpeech(ctx, transport, "dummy", "id", "test"); !errors.Is(err, context.Canceled) {
		t.Fatal("caller cancellation not propagated")
	}
}

func TestWAVDuration(t *testing.T) {
	for _, rate := range []uint32{8000, 16000, 24000, 44100, 48000, 192000} {
		b := waveFile(monoFormat(rate), wavChunk("data", make([]byte, rate)))
		if d, err := validateWAV(b); err != nil || d != time.Second/2 {
			t.Errorf("%d Hz: duration %v, error %v", rate, d, err)
		}
	}
	const limit = 60 * 8000
	for _, frames := range []int{limit - 1, limit, limit + 1} {
		b := waveFile(monoFormat(8000), wavChunk("data", make([]byte, frames*2)))
		if _, err := validateWAV(b); (err == nil) != (frames < limit) {
			t.Errorf("wrong result for %d frames", frames)
		}
	}
}

func TestWAVMalformed(t *testing.T) {
	format := monoFormat(16000)
	audio := wavChunk("data", []byte{1, 0})
	valid := waveFile(format, audio)
	for name, b := range map[string][]byte{
		"missing":         nil,
		"truncated":       valid[:len(valid)-1],
		"trailing header": waveFile(format, audio, []byte("LIST")),
		"missing padding": waveFile(format, audio, wavChunk("JUNK", []byte{1})[:9]),
		"size overflow":   waveFile(format, []byte("data\xff\xff\xff\xff")),
		"no format":       waveFile(audio), "no data": waveFile(format),
		"short format":     waveFile(wavChunk("fmt ", []byte{1}), audio),
		"duplicate format": waveFile(format, format, audio),
		"duplicate data":   waveFile(format, audio, audio),
		"partial frame":    waveFile(format, wavChunk("data", []byte{1})),
		"empty":            waveFile(format, wavChunk("data", nil)),
		"zero rate":        waveFile(monoFormat(0), audio),
		"rate too high":    waveFile(monoFormat(192001), audio),
	} {
		if _, err := validateWAV(b); err == nil {
			t.Errorf("accepted %s", name)
		}
	}
	for _, offset := range []int{0, 4, 8, 20, 22, 28, 32, 34} {
		b := bytes.Clone(valid)
		b[offset] ^= 1
		if _, err := validateWAV(b); err == nil {
			t.Errorf("accepted altered header at %d", offset)
		}
	}
}
