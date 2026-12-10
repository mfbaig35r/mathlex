# The text reader

Status: specified 2026-12-09 (M1 PR 1.3). Budget: 150 lines (ADR 0001).
Reference implementation: `mathlex_kernel.readers.text`. Vectors:
`conformance/vectors/readers/text/vectors.json`.

Reads UTF-8 plain text and Markdown into the document model (`model.md`). It
is the simplest reader, and the one the M1 corpus and the demonstration
document type use.

## 1. Accepted input

- At most 16 MiB (16,777,216 bytes). More is refused: `too_large`.
- Valid UTF-8. Anything else is refused: `encoding`. A leading byte-order
  mark (U+FEFF) is removed.
- Line endings `\r\n` and `\r` become `\n` before anything else.
- After that, any code point below U+0020 other than `\t` and `\n`, U+007F,
  or U+FFFC is refused: `control_character`.

## 2. Paragraphs

The text is split into lines on `\n`. A **blank line** is one that is empty or
holds only spaces and tabs. Consecutive non-blank, non-heading lines form one
paragraph, whose canonical text is the lines joined with `\n`. Blank lines
separate paragraphs and are never part of one. Leading and trailing spaces and
tabs on a line are kept. A document with no non-blank lines has a body with no
blocks.

Each paragraph has one run holding the whole text and no properties.

## 3. Headings

A line matching `^(#{1,6})(?:[ \t]+(.*?))?[ \t]*$` is a heading. It ends the
paragraph before it and is a paragraph of its own, even with no blank line
around it. Its canonical text is the title: the text after the hashes and
whitespace, with any closing run of hashes preceded by whitespace removed, and
a title that is only hashes is empty. Its `style` is `h1` to `h6` by the number
of opening hashes.

Every heading is an **anchor** named `h:<title>` on the heading paragraph's
path. Two headings with the same title are refused: `duplicate_anchor`.

Nothing else in Markdown is interpreted. Emphasis markers, list markers,
links, fenced code and pipe tables are plain text; blank lines inside a fenced
block split paragraphs like any other.

## 4. Output

One part, `body`, with the paragraphs in order. Anchors in document order.
No sheets. The reader name is `text`.

## 5. Vectors

`conformance/vectors/readers/text/vectors.json` has cases with a `name`, an `input`
(a string, encoded as UTF-8 to make the bytes) or `input_hex` (raw bytes), and
either `document` in the model's JSON form or `error` naming a code from §1
or §3.
