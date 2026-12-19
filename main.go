// Command visual-diff compares two PNGs, highlighting changed pixels in red.
package main

import (
	"fmt"
	"image"
	"image/color"
	"image/png"
	"os"
)

func readPNG(path string) (image.Image, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	return png.Decode(f)
}

func compare(a, b image.Image) (*image.NRGBA, int, error) {
	if a.Bounds() != b.Bounds() {
		return nil, 0, fmt.Errorf("sizes differ: %v vs %v", a.Bounds(), b.Bounds())
	}
	out := image.NewNRGBA(a.Bounds())
	count := 0
	for y := a.Bounds().Min.Y; y < a.Bounds().Max.Y; y++ {
		for x := a.Bounds().Min.X; x < a.Bounds().Max.X; x++ {
			r, g, bl, alpha := a.At(x, y).RGBA()
			r2, g2, bl2, alpha2 := b.At(x, y).RGBA()
			if r != r2 || g != g2 || bl != bl2 || alpha != alpha2 {
				count++
				out.SetNRGBA(x, y, color.NRGBA{255, 45, 65, 255})
			} else {
				gray := uint8((r + g + bl) / (3 * 512))
				out.SetNRGBA(x, y, color.NRGBA{gray, gray, gray, 255})
			}
		}
	}
	return out, count, nil
}

func run(args []string) (int, error) {
	if len(args) != 3 {
		return 2, fmt.Errorf("usage: visual-diff before.png after.png changes.png")
	}
	a, err := readPNG(args[0])
	if err != nil {
		return 2, err
	}
	b, err := readPNG(args[1])
	if err != nil {
		return 2, err
	}
	out, n, err := compare(a, b)
	if err != nil {
		return 2, err
	}
	f, err := os.OpenFile(args[2], os.O_CREATE|os.O_WRONLY|os.O_EXCL, 0644)
	if err != nil {
		return 2, err
	}
	err = png.Encode(f, out)
	closeErr := f.Close()
	if err != nil {
		return 2, err
	}
	if closeErr != nil {
		return 2, closeErr
	}
	fmt.Printf("%d pixels changed\n", n)
	if n > 0 {
		return 1, nil
	}
	return 0, nil
}

func main() {
	code, err := run(os.Args[1:])
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
	}
	os.Exit(code)
}
