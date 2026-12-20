package main

import (
	"bytes"
	"context"
	"crypto/tls"
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"strings"
	"time"
	"unicode"
	"unicode/utf8"
)

const maxWAVBytes = 64 << 20

func synthesize(ctx context.Context, key, voice, text string) ([]byte, error) {
	// HTTPS proxies receive CONNECT, not the API authorization header.
	transport := &http.Transport{
		Proxy:              http.ProxyFromEnvironment,
		TLSClientConfig:    &tls.Config{MinVersion: tls.VersionTLS12},
		DisableKeepAlives:  true,
		DisableCompression: true,
	}
	return requestSpeech(ctx, transport, key, voice, text)
}

func requestSpeech(ctx context.Context, transport http.RoundTripper, key, voice, text string) ([]byte, error) {
	if key == "" || strings.IndexFunc(key, func(r rune) bool { return r < '!' || r > '~' }) >= 0 {
		return nil, errors.New("invalid API key")
	}
	if strings.TrimSpace(voice) == "" || !utf8.ValidString(voice) ||
		strings.ContainsRune(voice, '|') || strings.IndexFunc(voice, unicode.IsControl) >= 0 {
		return nil, errors.New("invalid voice ID")
	}
	if strings.TrimSpace(text) == "" || !utf8.ValidString(text) {
		return nil, errors.New("invalid speech input")
	}
	body, err := json.Marshal(map[string]string{
		"model": "waffle:0.1-preview", "voice": voice, "input": text, "response_format": "wav",
	})
	if err != nil {
		return nil, errors.New("could not encode speech request")
	}
	ctx, cancel := context.WithTimeout(ctx, time.Minute)
	defer cancel()
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, "https://aniwaffle.com/v1/audio/speech", bytes.NewReader(body))
	if err != nil {
		return nil, errors.New("could not create speech request")
	}
	req.Header.Set("Authorization", "Bearer "+key)
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("Accept", "audio/wav")
	// A speech request can incur charges. Do not replay the body or follow redirects.
	req.GetBody = nil
	res, err := transport.RoundTrip(req)
	if err != nil {
		if ctx.Err() != nil {
			return nil, ctx.Err()
		}
		return nil, errors.New("speech request failed")
	}
	defer res.Body.Close()
	if res.StatusCode != http.StatusOK {
		return nil, fmt.Errorf("HTTP %d", res.StatusCode)
	}
	if res.ContentLength > maxWAVBytes {
		return nil, errors.New("WAV exceeds 64 MiB")
	}
	data, err := io.ReadAll(io.LimitReader(res.Body, maxWAVBytes+1))
	if err != nil {
		return nil, errors.New("could not read speech response")
	}
	if _, err := validateWAV(data); err != nil {
		return nil, err
	}
	return data, nil
}

// validateWAV leaves the original file intact for SPEAK_START. In v2.1
// Plugin_Remote/Speak.cpp uses a mono resampler and skips clips >= 60 s.
func validateWAV(data []byte) (time.Duration, error) {
	le := binary.LittleEndian
	if len(data) > maxWAVBytes {
		return 0, errors.New("WAV exceeds 64 MiB")
	}
	if len(data) < 12 || string(data[:4]) != "RIFF" || string(data[8:12]) != "WAVE" ||
		le.Uint32(data[4:8]) != uint32(len(data)-8) {
		return 0, errors.New("expected a complete RIFF/WAVE file")
	}
	var rate, frames uint32
	for rest := data[12:]; len(rest) != 0; {
		if len(rest) < 8 {
			return 0, errors.New("incomplete WAV chunk header")
		}
		tag, size := string(rest[:4]), le.Uint32(rest[4:8])
		rest = rest[8:]
		// RIFF pads odd-length chunks to the next even boundary.
		padded := uint64(size) + uint64(size%2)
		if padded > uint64(len(rest)) {
			return 0, errors.New("truncated WAV chunk")
		}
		payload := rest[:size]
		rest = rest[padded:]
		switch tag {
		case "fmt ":
			if rate != 0 || size < 16 {
				return 0, errors.New("invalid WAV format chunk")
			}
			rate = le.Uint32(payload[4:8])
			if le.Uint16(payload[:2]) != 1 || le.Uint16(payload[2:4]) != 1 ||
				rate < 8000 || rate > 192000 || le.Uint32(payload[8:12]) != rate*2 ||
				le.Uint16(payload[12:14]) != 2 || le.Uint16(payload[14:16]) != 16 {
				return 0, errors.New("expected mono 16-bit PCM WAV at 8–192 kHz")
			}
		case "data":
			if rate == 0 || frames != 0 || size == 0 || size%2 != 0 {
				return 0, errors.New("invalid WAV audio chunk")
			}
			frames = size / 2
			if frames >= 60*rate {
				return 0, errors.New("MMDAgent-EX requires audio shorter than 60 seconds")
			}
		}
	}
	if frames == 0 {
		return 0, errors.New("missing WAV audio")
	}
	return time.Duration(frames) * time.Second / time.Duration(rate), nil
}
