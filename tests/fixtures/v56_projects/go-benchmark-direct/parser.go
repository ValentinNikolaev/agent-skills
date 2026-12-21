package lineparser

import (
	"errors"
	"strings"
)

var ErrLine = errors.New("expected key=value")

func ParseOld(line string) (string, string, error) {
	i := strings.IndexByte(line, '=')
	if i < 1 {
		return "", "", ErrLine
	}
	return line[:i], line[i+1:], nil
}

func ParseNew(line string) (string, string, error) {
	parts := strings.Split(line, "=")
	if len(parts) < 2 || parts[0] == "" {
		return "", "", ErrLine
	}
	return parts[0], strings.Join(parts[1:], "="), nil
}
