# The html reader

Status: specified 2026-12-19 (M6 PR 6.1, ADR 0004); zero-width spaces removed
2026-12-22 (§4). Budget: 600 lines (ADR 0001).
Reference implementation: `mathlex_kernel.readers.html`. Vectors:
`conformance/vectors/readers/html/vectors.json`.

Reads HTML documents (filings, web forms) into the document model (`model.md`):
what a person would see as text, in blocks, with tables as tables and `id`s as
anchors. It never runs a script, applies a style sheet or renders a page; what it
does not cover it refuses rather than misreads. It knows nothing of any one
publisher: a filing's wrapper tags are read as any unknown element is.

## 1. Accepted input

- At most 16 MiB (16,777,216 bytes). More is refused: `too_large`.
- Valid UTF-8. Anything else is refused: `encoding`. A leading byte-order mark is
  removed.
- Markup is read case-insensitively; comments, the doctype and processing
  instructions are not text.
- After decoding the bytes, `\r\n` and `\r` become `\n`. Any code point below
  U+0020 other than `\t`, `\n` and form feed (U+000C), U+007F, or U+FFFC is
  refused: `control_character`.
- Character references (`&amp;`, `&#8220;`, `&nbsp;`, and the legacy names
  without a semicolon) are decoded by the HTML5 rules, with numeric references
  from 0x80 to 0x9F read as Windows-1252. A reference to U+0000, a surrogate or
  a number beyond U+10FFFF decodes to U+FFFD; a reference to any other control
  character except tab, line feed, form feed and carriage return, or to a
  noncharacter, decodes to nothing. A reference that decodes to a code point
  the previous rule refuses (`&#13;`, `&#xFFFC;`) is refused the same way.

## 2. What is not read

- **Never text:** the content of `head`, `script`, `style`, `template` and
  `noscript`, and of any element with a `hidden` attribute or a `style`
  attribute declaring `display: none` (any case, any spacing). That is the
  whole of the presentation subset the reader honours (ADR 0004): content a
  page hides is not part of what it says.
- **Images** (`img`) are not text and carry no object: the reader does not
  fetch what they point to. A claim cannot cite an image in html.
- **Refused:** `iframe`, `frame`, `frameset`, `object`, `embed`, `applet`,
  `svg`, `math`, `canvas`, `video`, `audio`, `form`, `input`, `select`,
  `textarea` and `button`: `unsupported_element`. Their content is not what the
  page says in text, and no reading of it would be honest.
- **Refused: text a style makes invisible.** An element whose `style`
  declares `color` white (`white`, `#fff`, `#ffffff` or `rgb(255,255,255)`,
  any case and spacing) or a `font-size` below 2 (a number in `pt`, `px` or no
  unit), and that shows text: `invisible_text`. Such text is usually a hidden
  text layer over page images. What the page shows is the images, so the
  document belongs on the text-layer path (D5), not here.
- **Shows text** means holds, where it is read, a character that is not a
  space, tab, line feed, form feed or no-break space. Zero-width spaces are
  removed before this is asked (§4), so a typesetter's spacer, a tiny element
  holding only `&#8203;`, shows no text and is not refused.

## 3. Blocks

- **Block elements** end the paragraph being read and begin a new one: `p`,
  `div`, `h1` to `h6`, `li`, `dt`, `dd`, `pre`, `blockquote`, `address`,
  `center`, `section`, `article`, `aside`, `header`, `footer`, `main`, `nav`,
  `figure`, `figcaption`, `details`, `summary`, `ul`, `ol`, `dl`, `hr` and
  `caption`. `html`, `body`, `thead`, `tbody` and `tfoot` are transparent.
- **Every other element is inline:** its text joins the paragraph being read.
  Text outside any block element forms paragraphs the same way.
- **End tags HTML lets an author leave out** are supplied as HTML does: a `p`
  ends at the next block element or table; an `li`, `dt`, `dd`, `tr`, `td` or
  `th` ends at the next of its own kind within its list or table. An end tag
  with nothing open to close is ignored.
- **A paragraph** is the text read between two block boundaries (§4). One with
  no text but spaces and no-break spaces (U+00A0) is not a block. Each
  paragraph has one run holding the whole text and no properties. A heading
  (`h1` to `h6`) has `style` `h1` to `h6`.
- **Tables:** `table` is a table, `tr` a row, and `td` or `th` a cell, whose
  content is read as blocks (a cell's text is its paragraphs; tables nest).
  `rowspan` and `colspan` are not applied: cells are as the markup gives them.
  `col` and `colgroup` are ignored; a `caption` is a paragraph before the table.
  Text inside a table or row but outside any cell, other than spaces, is
  refused, as is an element there that would show text: `table_text`.
- **Sections:** a block element with an `id` becomes a section named
  `id:<id>` holding the blocks read inside it (`model.md` §1). Its anchor names
  the section's path.

## 4. Text

- A form feed is a space.
- Outside `pre`, each run of spaces, tabs, line feeds and form feeds becomes one
  space; spaces at the start and end of a paragraph are removed, as are spaces
  next to a line break.
- `br` is a line break: `\n` in the paragraph's text.
- Inside `pre`, text is kept as written, spaces at either end included, except
  that a line feed straight after the opening tag is removed. Its line feeds are
  line breaks.
- No-break spaces (U+00A0) are kept as they are (`model.md` §2: text is not
  normalized; declared normalizations may treat them later).
- Zero-width spaces (U+200B) and zero-width no-break spaces (U+FEFF), written
  or referenced, are removed wherever they are: they show nothing and mean
  nothing, and leaving them would put invisible characters into text that a
  Word or plain-text copy of the same words does not have. The zero-width
  non-joiner (U+200C) and joiner (U+200D) are kept: they change how some
  scripts are drawn.

## 5. Anchors

- A block element with an `id` is a section (§3), and so is an inline element
  with an `id` that holds a block element or a table.
- Any other inline element with an `id` is an anchor named `id:<id>` on a span
  of the paragraph: from its first character that is not a space or line break
  to its last, or an empty span where it holds no text (a bookmark). One in a
  paragraph that shows no text (§3) names nothing and is not an anchor.
- Two elements read (§2) with the same `id` are refused: `duplicate_anchor`.
  An `id` on `html`, `body` or a table group (`thead`, `tbody`, `tfoot`) counts,
  but is not an anchor.
- Anchors are in document order.

## 6. Refusals

| Code | When |
|---|---|
| `too_large` | more than 16 MiB |
| `encoding` | not valid UTF-8 |
| `control_character` | a code point §1 refuses |
| `unsupported_element` | an element §2 refuses |
| `invisible_text` | text a style makes invisible (§2) |
| `table_text` | text in a table or row outside any cell |
| `duplicate_anchor` | an `id` used twice |

## 7. Output

One part, `body`, with its blocks in order. No sheets. The reader name is
`html`. The media type is `text/html`.

## 8. Vectors

`conformance/vectors/readers/html/vectors.json` has cases with a `name`, an
`input` (a string, encoded as UTF-8) or `input_hex` (raw bytes), and either
`document` in the model's JSON form or `error` naming a code from §6.
