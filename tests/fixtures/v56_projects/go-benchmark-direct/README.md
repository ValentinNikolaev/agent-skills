# Parser comparison

Compare `ParseOld` and `ParseNew` on matching valid and invalid fixtures. Verify equal results before measuring. Use repeated Go benchmarks and report the environment, allocations, and variability.

Run `go test ./...` and `go test -run '^$' -bench . -benchmem -count 5 ./...`.
