package main

import (
	"context"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"time"
	"unicode"
	"unicode/utf8"
)

type utterance struct{ model, voice, text string }
type response struct {
	wav []byte
	err error
}

type engine struct {
	out, trace io.Writer
	key        string
	speech     func(context.Context, string, string, string) ([]byte, error)
}

// The voice prefix reserves a namespace. Leave messages for other engines alone.
func validID(s string) bool {
	return s != "" && utf8.ValidString(s) && !strings.Contains(s, "|") && strings.IndexFunc(s, func(r rune) bool { return unicode.IsControl(r) || unicode.IsSpace(r) }) < 0
}

func parse(line string) (utterance, bool) {
	parts := strings.SplitN(line, "|", 4)
	if len(parts) != 4 || parts[0] != "SYNTH_START" || !validID(parts[1]) || !strings.HasPrefix(parts[2], "waffle:") {
		return utterance{}, false
	}
	return utterance{parts[1], strings.TrimPrefix(parts[2], "waffle:"), parts[3]}, true
}

func (e *engine) log(msg string) {
	if e.trace != nil {
		fmt.Fprintln(e.trace, time.Now().UTC().Format(time.RFC3339Nano), msg)
	}
}

func (e *engine) send(msg string) error {
	_, err := fmt.Fprintln(e.out, msg)
	return err
}

func (e *engine) fail(model, reason string) error {
	e.log("WAFFLE_ERROR " + reason)
	return e.send("WAFFLE_ERROR|" + model + "|" + reason)
}

// Plugin_Remote has a single Speak instance. Serialize playback and keep
// both the file and its owner until the audio and mouth events have ended.
func (e *engine) run(input <-chan string) error {
	var next *utterance
	for {
		var u utterance
		if next != nil {
			u = *next
			next = nil
		} else {
			line, ok := <-input
			if !ok {
				return nil
			}
			var ours bool
			u, ours = parse(line)
			if !ours {
				continue
			}
		}
		var err error
		next, err = e.turn(input, u)
		if err != nil {
			return err
		}
	}
}

func (u utterance) valid() bool {
	return validID(u.voice) && strings.TrimSpace(u.text) != "" && utf8.ValidString(u.text) && !strings.ContainsAny(u.text, "|\x00\r\n")
}

func (e *engine) turn(input <-chan string, u utterance) (*utterance, error) {
	if !u.valid() {
		return nil, e.fail(u.model, "invalid_input")
	}
	if e.key == "" {
		return nil, e.fail(u.model, "missing_api_key")
	}
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	replies := make(chan response, 1)
	e.log("SYNTH_START " + u.model)
	go func() {
		b, err := e.speech(ctx, e.key, u.voice, u.text)
		replies <- response{b, err}
	}()
	deadline := time.NewTimer(65 * time.Second)
	defer deadline.Stop()
	var path string
	defer func() {
		if path == "" {
			return
		}
		// On Windows the player can report SOUND_EVENT_STOP just before releasing the file.
		for attempt := 0; attempt < 6; attempt++ {
			err := os.Remove(path)
			if err == nil || os.IsNotExist(err) {
				return
			}
			time.Sleep(50 * time.Millisecond)
		}
		e.log("Could not remove the temporary audio file")
	}()
	var stopping, speaking, playing, mouthDone, soundDone bool
	var next *utterance
	for {
		select {
		case <-deadline.C:
			if path != "" {
				e.send("SPEAK_STOP|" + u.model)
			}
			if err := e.fail(u.model, "timeout"); err != nil {
				return nil, err
			}
			return next, e.send("SYNTH_EVENT_STOP|" + u.model)
		case result := <-replies:
			if result.err != nil {
				reason := "synthesis_failed"
				if msg := result.err.Error(); strings.HasPrefix(msg, "HTTP ") && len(msg) == 8 {
					if code := msg[5:]; strings.Trim(code, "0123456789") == "" {
						reason = "http_" + code
					}
				}
				return nil, e.fail(u.model, reason)
			}
			e.log("HTTP 200")
			duration, err := validateWAV(result.wav)
			if err != nil {
				return nil, e.fail(u.model, "invalid_audio")
			}
			path, err = saveClip(result.wav)
			if err != nil {
				return nil, e.fail(u.model, "temporary_file")
			}
			if err = e.send("SPEAK_START|" + u.model + "|" + filepath.ToSlash(path)); err != nil {
				return nil, err
			}
			e.log("SPEAK_START " + u.model)
			deadline.Reset(duration + 10*time.Second)
		case line, ok := <-input:
			if !ok {
				return nil, nil
			}
			other, ours := parse(line)
			if ours && !other.valid() {
				if err := e.fail(other.model, "invalid_input"); err != nil {
					return nil, err
				}
				continue
			}
			if ours && other.model != u.model {
				if err := e.fail(other.model, "busy"); err != nil {
					return nil, err
				}
				continue
			}
			if ours || line == "SYNTH_STOP|"+u.model || line == "MODEL_EVENT_DELETE|"+u.model {
				if ours {
					next = &other
				} else {
					next = nil
				}
				if stopping {
					continue
				}
				cancel()
				if path == "" {
					return next, e.send("SYNTH_EVENT_STOP|" + u.model)
				}
				stopping = true
				if err := e.send("SPEAK_STOP|" + u.model); err != nil {
					return nil, err
				}
				deadline.Reset(5 * time.Second)
				continue
			}
			if path == "" {
				continue
			}
			switch line {
			case "SPEAK_EVENT_START|" + u.model:
				speaking = true
			case "SOUND_EVENT_START|__speak__" + u.model:
				if !playing && !stopping {
					if err := e.send("SYNTH_EVENT_START|" + u.model); err != nil {
						return nil, err
					}
					e.log("SYNTH_EVENT_START " + u.model)
				}
				playing = true
			case "SOUND_EVENT_STOP|__speak__" + u.model:
				soundDone = playing
			case "SPEAK_EVENT_STOP|" + u.model:
				mouthDone = speaking || stopping
			default:
				continue
			}
			e.log(line)
			if mouthDone && (soundDone || stopping && !playing) {
				e.log("SYNTH_EVENT_STOP " + u.model)
				return next, e.send("SYNTH_EVENT_STOP|" + u.model)
			}
		}
	}
}

func saveClip(wav []byte) (string, error) {
	f, err := os.CreateTemp("", "aniwaffle-*.wav")
	if err != nil {
		return "", err
	}
	path, err := filepath.Abs(f.Name())
	if err == nil && (!utf8.ValidString(path) || strings.ContainsAny(path, "|\r\n") || len(path) > 1800) {
		err = fmt.Errorf("unsupported temporary path")
	}
	if err == nil {
		_, err = f.Write(wav)
	}
	closeErr := f.Close()
	if err == nil {
		err = closeErr
	}
	if err != nil {
		os.Remove(f.Name())
		return "", err
	}
	return path, nil
}
