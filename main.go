// Command waffle-tts runs as a child of MMDAgent-EX's Plugin_AnyScript.
package main

import (
	"bufio"
	"context"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"net/http"
	"os"
	"strings"
	"time"
	"unicode"
)

func main() {
	list := flag.Bool("list-voices", false, "Print the voices accessible to this API key and their SYNTH_START fields")
	trace := flag.String("trace", "", "Create a new diagnostic log without dialogue, paths or credentials")
	flag.Usage = func() {
		fmt.Fprintln(flag.CommandLine.Output(), "Usage: waffle-tts [options]\nRun from Plugin_AnyScript with ANIWAFFLE_API_KEY set.\nExample: SYNTH_START|0|waffle:builtin_voice_051|こんにちは。")
		flag.PrintDefaults()
	}
	flag.Parse()
	if flag.NArg() != 0 {
		flag.Usage()
		os.Exit(2)
	}
	key := os.Getenv("ANIWAFFLE_API_KEY")
	if *list {
		if err := listVoices(http.DefaultTransport, key, os.Stdout); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		return
	}
	var log io.Writer = io.Discard
	if *trace != "" {
		f, err := os.OpenFile(*trace, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
		if err != nil {
			fmt.Fprintln(os.Stderr, "Cannot create trace file. Choose a new file.")
			os.Exit(1)
		}
		defer f.Close()
		log = f
	}
	// stdout is reserved for host messages. No banners, raw replies or diagnostics.
	app := engine{out: os.Stdout, trace: log, key: key, speech: synthesize}
	if err := app.run(readMessages(os.Stdin)); err != nil {
		fmt.Fprintln(os.Stderr, "MMDAgent-EX message stream closed unexpectedly.")
	}
}

func readMessages(in io.Reader) <-chan string {
	ch := make(chan string)
	go func() {
		defer close(ch)
		s := bufio.NewScanner(in)
		for s.Scan() {
			ch <- s.Text()
		}
	}()
	return ch
}

func listVoices(transport http.RoundTripper, key string, w io.Writer) error {
	if key == "" || strings.IndexFunc(key, func(r rune) bool { return r < '!' || r > '~' }) >= 0 {
		return errors.New("Set ANIWAFFLE_API_KEY first.")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, "https://aniwaffle.com/v1/voices", nil)
	if err != nil {
		return errors.New("Could not create the voices request.")
	}
	req.Header.Set("Authorization", "Bearer "+key)
	res, err := transport.RoundTrip(req)
	if err != nil {
		return errors.New("Could not reach Aniwaffle.")
	}
	defer res.Body.Close()
	if res.StatusCode != 200 {
		return fmt.Errorf("List voices failed (HTTP %d). Check the key and workspace.", res.StatusCode)
	}
	var result struct{ Voices []struct{ ID, Name string } }
	const maximum = 16 << 20
	body, err := io.ReadAll(io.LimitReader(res.Body, maximum+1))
	if err != nil || len(body) > maximum || json.Unmarshal(body, &result) != nil || result.Voices == nil {
		return errors.New("Invalid voice list.")
	}
	for _, v := range result.Voices {
		if !validID(v.ID) {
			return errors.New("A voice ID cannot be represented in an MMDAgent-EX message.")
		}
	}
	for _, v := range result.Voices {
		name := strings.Map(func(r rune) rune {
			if unicode.IsControl(r) {
				return ' '
			}
			return r
		}, v.Name)
		if _, err := fmt.Fprintf(w, "waffle:%s\t%s\n", v.ID, name); err != nil {
			return err
		}
	}
	return nil
}
