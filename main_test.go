package main

import (
	"image"
	"image/color"
	"testing"
)

func TestComparison(t *testing.T) {
	a := image.NewRGBA(image.Rect(0, 0, 3, 2))
	b := image.NewNRGBA(a.Bounds())
	if _, n, err := compare(a, b); n != 0 || err != nil {
		t.Fatal(n, err)
	}
	b.Set(2, 1, color.White)
	out, n, err := compare(a, b)
	if err != nil || n != 1 || out.NRGBAAt(2, 1).R != 255 {
		t.Fatal(n, err)
	}
	if _, _, err := compare(a, image.NewRGBA(image.Rect(0, 0, 2, 3))); err == nil {
		t.Fatal("size mismatch accepted")
	}
}
