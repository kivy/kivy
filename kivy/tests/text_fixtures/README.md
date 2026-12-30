# Data for the text tests

- `corpus.json`: texts, font sizes, and widths to wrap the texts at. The widths are multiples of
  the font size. A `font` is a file in `fonts` or in `kivy/data/fonts`.
- `fonts`: small subsets of the Noto fonts, for scripts that Kivy's own fonts don't have. They
  only contain the characters that the tests need. Their license is in `fonts/OFL.txt`.
- `make_fonts.py`: makes the subsets from the original fonts.

| Original font | Version | From |
|---|---|---|
| `NotoSansDevanagari-Regular.ttf` | 2.007 | https://github.com/notofonts/notofonts.github.io, `fonts/NotoSansDevanagari/hinted/ttf` |
| `NotoSansThai-Regular.ttf` | 2.002 | the same, `fonts/NotoSansThai/hinted/ttf` |
| `NotoSansKhmer-Regular.ttf` | 2.004 | the same, `fonts/NotoSansKhmer/hinted/ttf` |
| `NotoSansMyanmar-Regular.ttf` | 2.107 | the same, `fonts/NotoSansMyanmar/hinted/ttf` |
| `NotoSansCJKjp-Regular.otf` | 2.004 | https://github.com/notofonts/noto-cjk, `Sans/OTF/Japanese` |
| `NotoColorEmoji.ttf` | 2.047 | https://github.com/googlefonts/noto-emoji, tag `v2.047`, `fonts` |
