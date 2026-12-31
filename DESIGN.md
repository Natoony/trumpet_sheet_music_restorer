---
name: Sheet Music Restorer
description: Clean parts for any instrument, from worn pages and recordings
colors:
  paper: "#F6F3EC"
  sheet: "#FFFDF8"
  ink: "#1B2A24"
  ink-soft: "#4E5D55"
  line: "#D8D3C5"
  brass: "#9A6418"
  brass-deep: "#7C4E0F"
  brass-pale: "#F5E9D3"
  caution: "#F6E7CB"
  caution-ink: "#6B4512"
  danger: "#FDE8E8"
  danger-ink: "#8B2E2E"
typography:
  display:
    fontFamily: "Fraunces Variable, Georgia, serif"
    fontSize: "2.75rem"
    fontWeight: 600
    lineHeight: 1.08
    letterSpacing: "-0.02em"
  title:
    fontFamily: "Fraunces Variable, Georgia, serif"
    fontSize: "1.75rem"
    fontWeight: 600
    lineHeight: 1.2
  body:
    fontFamily: "Karla Variable, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.6
  label:
    fontFamily: "Karla Variable, system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 600
    lineHeight: 1.4
rounded:
  sm: "6px"
  md: "10px"
spacing:
  sm: "8px"
  md: "16px"
  lg: "32px"
  xl: "64px"
components:
  button-primary:
    backgroundColor: "{colors.brass}"
    textColor: "{colors.sheet}"
    rounded: "{rounded.md}"
    padding: "12px 20px"
  button-primary-hover:
    backgroundColor: "{colors.brass-deep}"
  button-secondary:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "12px 20px"
  field:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "12px 14px"
---

# Design System: Sheet Music Restorer

## Overview

**Creative North Star: "The part on the stand"**

The app is used beside a music stand: by daylight or a stand lamp, with an instrument in one hand and a phone in the other. The page is warm paper, the writing is dark ink, and the one accent is the brass of the instrument. Engraved music is the most detailed thing on any screen, and everything around it stays quiet.

The staff is the only ornament, and it always means something: it separates sections, and it carries the progress of a job from left to right.

**Key Characteristics:**
- Paper, ink, one brass accent
- Rules and space group things, not boxes
- Real engraved music instead of illustration
- Large, plain controls that work one-handed

## Colors

Warm paper and green-black ink, with brass kept for action.

### Primary
- **Brass** (#9A6418): the main action on a screen, links, the current tab, the progress note.
- **Deep brass** (#7C4E0F): hover and pressed.
- **Pale brass** (#F5E9D3): the ground of a selected or dragged-over control.

### Neutral
- **Paper** (#F6F3EC): the page.
- **Sheet** (#FFFDF8): fields, and the paper that music is printed on.
- **Ink** (#1B2A24): text and noteheads.
- **Soft ink** (#4E5D55): secondary text. It is the lightest text allowed, at 6:1 on paper.
- **Line** (#D8D3C5): rules and staves.

### Named Rules
**The One Brass Rule.** A screen has one filled brass button. Everything else is a secondary button or a link.

## Typography

**Display Font:** Fraunces, with Georgia. **Body Font:** Karla, with system-ui. Both ship with the app, so it reads the same offline.

### Hierarchy
- **Display** (600, 2.75rem, 1.08): the signed-out headline only.
- **Title** (600, 1.75rem, 1.2): one per screen, and the names of parts.
- **Body** (400, 1rem, 1.6): up to 65 characters a line.
- **Label** (600, 0.9375rem): buttons, fields, tabs.

## Layout

One column up to 720px for tasks and up to 960px for music. Phones get a tab bar at the bottom, wider screens get links in the header. Section gaps are 32 to 64px, and gaps inside a group are 8 to 16px. The page keeps clear of the notch and the home indicator with the safe-area insets.

## Elevation & Depth

Flat. The one shadow belongs to a printed page: `0 1px 2px rgb(27 42 36 / .08), 0 8px 24px rgb(27 42 36 / .08)`.

## Shapes

Controls have gently rounded corners (10px), small ones 6px. Sheets of music have square corners, like paper.

## Components

- **Buttons:** at least 44px tall. Primary is filled brass, secondary is outlined, quiet is text only. Disabled drops to half strength. A switched-on button, such as Slur, is pale brass with a brass border.
- **Fields:** visible label above, sheet ground, a line border that turns brass on focus. Errors sit under the field in words.
- **Instrument field:** a normal field that searches as you type. Its list sits on sheet ground, grouped by family under soft-ink headings, with 44px rows. The active row is pale brass.
- **Part rows:** name in Fraunces, one line of facts below, a rule between rows.
- **Staff rule:** five lines, 6px apart, used between sections.
- **Staff progress:** the same five lines with a brass note that moves right as a job advances. The step is written in words below it.

## Do's and Don'ts

### Do:
- **Do** show real engraved music where a picture is needed.
- **Do** write times as they are: reading a page takes minutes.
- **Do** say what went wrong and what to do next.
- **Do** say which pitch is shown: concert pitch, or the instrument by name.

### Don't:
- **Don't** use a second accent colour, gradients or glass.
- **Don't** wrap text in a card. Use a rule or space.
- **Don't** put a label or badge above a headline.
- **Don't** claim ratings, user counts or speeds that nobody measured.
