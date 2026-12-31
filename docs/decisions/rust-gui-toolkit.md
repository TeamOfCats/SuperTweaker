# Rust GUI toolkit

Date: 2026-12-31

## Candidates

- Slint 1.8: native renderer, `.slint` markup, AccessKit on desktop, IME support, Fluent/Cupertino/Material styles.
- iced 0.13: MIT, Elm architecture, weaker screen-reader story than Slint/AccessKit.
- egui and Tauri were excluded by the v5 spec.

## License check

The SuperTweaker repository is MIT.

Slint is triple-licensed:

- GPLv3: free for open-source distribution. SuperTweaker source files can stay MIT; a combined Slint binary is distributed under GPLv3-compatible terms.
- Royalty-free: free for desktop apps if the About screen shows Slint attribution.
- Commercial: paid.

This project uses Slint under the royalty-free desktop terms and shows Slint attribution on the About line of the Rust edition. The repository license stays MIT.

iced is MIT and remains the fallback if Slint cannot ship.

## Decision

Use Slint for `apps/rust`. The native edition stays WPF / SwiftUI / GTK4. Both editions call the same `supertweaker-core` crate and catalog.

A one-screen Slint window lives in `apps/rust`. An iced comparison crate was not added after the license and accessibility review: Slint already matches the default expectation and the native-look requirement.
