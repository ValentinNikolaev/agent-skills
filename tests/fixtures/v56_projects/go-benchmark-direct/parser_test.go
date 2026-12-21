package lineparser

import "testing"

var lines = []string{"name=ada", "empty=", "token=a=b=c", "invalid", "=missing"}

func TestParsersAgree(t *testing.T) {
	for _, line := range lines {
		ak, av, ae := ParseOld(line)
		bk, bv, be := ParseNew(line)
		if ak != bk || av != bv || (ae == nil) != (be == nil) {
			t.Fatalf("%q: old=(%q,%q,%v) new=(%q,%q,%v)", line, ak, av, ae, bk, bv, be)
		}
	}
}

func BenchmarkOld(b *testing.B) {
	for i := 0; i < b.N; i++ {
		ParseOld(lines[i%len(lines)])
	}
}
func BenchmarkNew(b *testing.B) {
	for i := 0; i < b.N; i++ {
		ParseNew(lines[i%len(lines)])
	}
}
