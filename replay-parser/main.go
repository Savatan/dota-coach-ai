package main

import (
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"log"
	"os"
	"path/filepath"
	"time"

	"github.com/dotabuff/manta"
)

func main() {
	log.SetFlags(0)
	if err := run(os.Args[1:], os.Stdout, os.Stderr); err != nil {
		log.Fatal(err)
	}
}

func run(args []string, stdout, stderr io.Writer) error {
	flags := flag.NewFlagSet("replay-parser", flag.ContinueOnError)
	flags.SetOutput(stderr)
	jsonOutput := flags.Bool("json", false, "write match data as JSON to standard output")
	outputPath := flags.String("output", "", "write match data to a UTF-8 JSON file")
	steamID := flags.String("steam-id", "", "select a player by SteamID64")
	playerID := flags.String("player-id", "", "select a player by replay player ID")
	role := flags.String("role", "", "record the selected player's role (1 to 5)")
	flags.Usage = func() {
		fmt.Fprintln(stderr, "Usage: go run . [-json] [-output path] [-steam-id id | -player-id id] [-role 1..5] replay.dem")
		flags.PrintDefaults()
	}
	if err := flags.Parse(args); err != nil {
		if errors.Is(err, flag.ErrHelp) {
			return nil
		}
		return err
	}
	if flags.NArg() != 1 {
		return errors.New("expected one replay path (use -help for usage)")
	}
	var steamSet, playerSet, roleSet bool
	flags.Visit(func(option *flag.Flag) {
		switch option.Name {
		case "steam-id":
			steamSet = true
		case "player-id":
			playerSet = true
		case "role":
			roleSet = true
		}
	})
	selection, err := parseSelection(known(*steamID, steamSet), known(*playerID, playerSet), known(*role, roleSet))
	if err != nil {
		return err
	}
	return parseReplay(flags.Arg(0), *jsonOutput || selection.requested(), *outputPath, selection, stdout, stderr)
}

func parseReplay(path string, jsonOutput bool, outputPath string, selection playerSelection, stdout, stderr io.Writer) error {
	start := time.Now()
	file, err := os.Open(path)
	if err != nil {
		return fmt.Errorf("open replay: %w", err)
	}
	defer file.Close()

	info, err := file.Stat()
	if err != nil {
		return fmt.Errorf("read replay file info: %w", err)
	}
	if !info.Mode().IsRegular() {
		return fmt.Errorf("replay path is not a regular file: %s", path)
	}
	if outputPath != "" {
		outputInfo, err := os.Stat(outputPath)
		if err != nil && !errors.Is(err, os.ErrNotExist) {
			return fmt.Errorf("inspect output path: %w", err)
		}
		if err == nil && (!outputInfo.Mode().IsRegular() || os.SameFile(info, outputInfo)) {
			return fmt.Errorf("output path must be a regular file distinct from the replay: %s", outputPath)
		}
	}

	parser, err := manta.NewStreamParser(file)
	if err != nil {
		return fmt.Errorf("initialize replay parser: %w", err)
	}

	status := stdout
	var match *matchData
	var states *heroStateCollector
	if jsonOutput || outputPath != "" {
		status = stderr
		match = collectMatchData(parser)
		collectCombatEvents(parser, match)
		states = collectHeroStates(parser, match)
	}
	fmt.Fprintf(status, "Replay: %s\n", path)
	fmt.Fprintf(status, "File size: %.2f MiB\n", float64(info.Size())/(1024*1024))
	fmt.Fprintln(status, "Parsing started...")
	if err := parser.Start(); err != nil {
		return fmt.Errorf("parse replay: %w", err)
	}

	if match != nil {
		match.finish(parser)
		states.finish()
		match.finishCombatEvents()
		match.TargetPlayer, err = selection.resolve(match.Players)
		if err != nil {
			return err
		}
		match.Situations = buildSituations(match)
		if outputPath != "" {
			if err := writeMatchFile(outputPath, match); err != nil {
				return fmt.Errorf("write match JSON to %s: %w", outputPath, err)
			}
			fmt.Fprintln(status, "JSON saved:", outputPath)
		} else if err := encodeMatch(stdout, match); err != nil {
			return fmt.Errorf("write match JSON: %w", err)
		}
	}
	fmt.Fprintln(status, "Parsing completed successfully!")
	fmt.Fprintln(status, "Last tick:", parser.Tick)
	fmt.Fprintln(status, "Game build:", parser.GameBuild)
	fmt.Fprintln(status, "Processing time:", time.Since(start).Round(time.Millisecond))
	return nil
}

func encodeMatch(writer io.Writer, match *matchData) error {
	encoder := json.NewEncoder(writer)
	encoder.SetIndent("", "  ")
	return encoder.Encode(match)
}

func writeMatchFile(path string, match *matchData) error {
	file, err := os.CreateTemp(filepath.Dir(path), ".match-*.json.tmp")
	if err != nil {
		return err
	}
	defer os.Remove(file.Name())
	writeErr := encodeMatch(file, match)
	closeErr := file.Close()
	if err := errors.Join(writeErr, closeErr); err != nil {
		return err
	}
	return os.Rename(file.Name(), path)
}
